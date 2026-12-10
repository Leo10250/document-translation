"""Package, stage and publish an optional screenshot-backed fidelity review."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from source_files import digest, file_digest, identifier, read_json, save_atomic
from source_text import raw_outputs, reference_issue, source_document
from translation_batch import paragraphs, save_once
from validate import project_path, read_project


def raw_packet(files, *, first=None, last=None, context=None):
    """Use the native OCR stream without opening images or using corrected text."""
    columns = []
    inputs = []
    for path in files:
        mapping = read_json(path)
        page_id = identifier(mapping['page_id'])
        if any(item['page'] == page_id for item in inputs):
            raise ValueError(f'Duplicate raw page {page_id}')
        stem = path.parent / mapping['raw']
        page, _, hashes = raw_outputs(stem)
        inputs.append({'page': page_id, 'sha256': hashes})
        columns.extend({'id': f'{page_id}-l{i:04}', 'text': line.get('STRING', '')}
                       for i, line in enumerate(page.iter('LINE'), 1))
    ids = [line['id'] for line in columns]
    if not ids or any(anchor is not None and anchor not in ids for anchor in (first, last)):
        raise ValueError('The requested raw source anchor does not exist')
    start = ids.index(first) if first is not None else 0
    stop = ids.index(last) + 1 if last is not None else len(ids)
    if start >= stop:
        raise ValueError('The raw end anchor precedes the start anchor')
    return {'schema_version': 1, 'context': context or {}, 'inputs': inputs,
            'columns': columns[start:stop], 'next_anchor': ids[stop] if stop < len(ids) else None}


def batch_path(root, entry):
    return project_path(root, entry['path'])


def text_blocks(data):
    return {f'{unit["id"]}:{i}': block for unit in data['units']
            for i, block in enumerate(unit['blocks'], 1) if 'target' in block}


def skipped_groups(data):
    return {f'skip:{i}': group for i, group in enumerate(data.get('coverage', {}).get('groups', []), 1)
            if 'skip' in group}


def anchor(data):
    locations = data.get('coverage', {}).get('locations', [])
    if locations and 'source_ref' in locations[0]:
        return locations[0]['source_ref']
    refs = next((block['source_refs'] for block in text_blocks(data).values() if block.get('source_refs')), [])
    return refs[0] if refs else None


def prepare(manifest, batch, directory, *, context=None):
    root = manifest.parent
    entries = read_json(manifest)['batches']
    index = next((i for i, entry in enumerate(entries) if entry['id'] == batch), None)
    if index is None:
        raise ValueError(f'Unknown accepted batch {batch}')
    entry = entries[index]
    path = batch_path(root, entry)
    baseline = read_json(path)
    blocks, skips = text_blocks(baseline), skipped_groups(baseline)
    if not blocks:
        raise ValueError('Select a batch containing source-linked prose')
    pages, dependencies, cache = {}, {path: file_digest(path)}, {}
    sources = {}
    groups = {**blocks, **skips}
    order = {digest(row['source_ref']): i for i, row in enumerate(baseline.get('coverage', {}).get('locations', []))
             if 'source_ref' in row}
    ordered_groups = sorted(groups, key=lambda key: min(
        (order.get(digest(ref), len(order)) for ref in groups[key].get('source_refs', [])), default=len(order)))
    for key in ordered_groups:
        block = groups[key]
        refs = block.get('source_refs', [])
        if not refs or ('source' in block and len(refs) != len(block['source'])):
            raise ValueError(f'{key} needs complete stable source references')
        sources[key] = []
        for ref in refs:
            file = project_path(root, (path.parent / ref['file']).resolve().relative_to(root).as_posix())
            if file not in dependencies:
                dependencies[file] = file_digest(file)
            if 'passage' in ref:
                if file not in pages:
                    doc = source_document(file)
                    source = doc['source']
                    image = Path(source['image'])
                    image.relative_to(root)
                    if image not in dependencies:
                        dependencies[image] = file_digest(image)
                    cache['image', image] = dependencies[image]
                    cache['map', file] = doc
                    if dependencies[image] != source['image_sha256']:
                        raise ValueError(f'{doc["page_id"]}: original screenshot changed')
                    pages[file] = {'id': doc['page_id'], 'map': file.relative_to(root).as_posix(),
                                   'image': image.relative_to(root).as_posix(), 'crop_box': source['crop_box'],
                                   'sha256': source['image_sha256'],
                                   'raw': [{k: line[k] for k in ('id', 'raw_text', 'status')} for line in doc['lines']]}
                doc = cache['map', file]
                passage = next((p for p in doc['passages'] if p['id'] == ref['passage']), None)
                if passage is None:
                    raise ValueError(f'{ref["passage"]} disappeared. Reconcile with a new numbered ledger.')
                current, text = {**ref, 'revision': passage['revision']}, passage['text']
            else:
                if ('text', file) not in cache:
                    cache['text', file] = paragraphs(file.read_text(encoding='utf-8-sig'))
                texts = cache['text', file]
                if not 1 <= ref['block'] <= len(texts):
                    raise ValueError('Supplement changed shape. Reconcile with a new numbered ledger.')
                text = texts[ref['block'] - 1]
                current = {**ref, 'revision': digest(text)}
            issue = reference_issue(current, path.parent, cache)
            if issue:
                raise ValueError(f'{key}: {issue}')
            sources[key].append({'ref': current, 'text': text})
    if not pages:
        raise ValueError('The optional visual review requires original screenshot references')
    neighboring_source, neighboring_target = {}, {}
    for offset, label, neighbor in ((-1, 'before', -1), (1, 'after', 0)):
        i = index + offset
        if 0 <= i < len(entries) and entries[i]['section'] == entry['section']:
            file = batch_path(root, entries[i])
            adjacent = list(text_blocks(read_json(file)).values())
            if adjacent:
                dependencies[file] = file_digest(file)
                neighboring_source[label] = adjacent[neighbor]['source'][-2:] if offset < 0 else adjacent[neighbor]['source'][:2]
                neighboring_target[label] = adjacent[neighbor]['target'][-2:] if offset < 0 else adjacent[neighbor]['target'][:2]
    packet = {'schema_version': 1, 'batch': batch, 'section': entry['section'], 'title': entry['title'],
              'accepted': entry['path'], 'context': context or {}, 'neighbors': neighboring_source,
              'pages': list(pages.values()), 'sources': sources,
              'skip_reasons': {key: block['skip'] for key, block in skips.items()},
              'dependencies': {p.relative_to(root).as_posix(): sha for p, sha in dependencies.items()}}
    packet['id'] = digest(packet)
    save_once(directory / 'source.json', packet)
    save_once(directory / 'draft.json', {'id': packet['id'], 'neighbors': neighboring_target,
                                        'targets': {key: block['target'] for key, block in blocks.items()}})
    return packet['id']


def metrics(value):
    names = ('cached_input_tokens', 'uncached_input_tokens', 'output_tokens', 'reasoning_tokens',
             'model_calls', 'screenshot_reads', 'elapsed_seconds', 'model', 'reasoning_effort')
    if not isinstance(value, dict) or set(value) - set(names):
        raise ValueError('Invalid review telemetry fields')
    result = dict.fromkeys(names) | value
    for key in names[:6]:
        v = result[key]
        if v is not None and (type(v) is not int or v < 0):
            raise ValueError(f'{key} must be a nonnegative integer or null')
    elapsed = result['elapsed_seconds']
    if elapsed is not None and (type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0):
        raise ValueError('elapsed_seconds must be nonnegative and finite or null')
    for key in ('model', 'reasoning_effort'):
        if result[key] is not None and not isinstance(result[key], str):
            raise ValueError(f'{key} must be text or null')
    reasoning, output = result['reasoning_tokens'], result['output_tokens']
    if reasoning is not None and output is not None and reasoning > output:
        raise ValueError('Reasoning tokens are included in output tokens')
    return result


def stage(manifest, directory, decision):
    root = manifest.parent
    packet = read_json(directory / 'source.json')
    if packet['id'] != decision.get('packet') or packet['id'] != digest({k: v for k, v in packet.items() if k != 'id'}):
        raise ValueError('Review decision does not match the current source packet')
    entries = read_json(manifest)['batches']
    if not any(entry['id'] == packet['batch'] and entry['path'] == packet['accepted'] for entry in entries):
        raise ValueError('Accepted checkpoint changed. Prepare the current batch again.')
    for name, sha in packet['dependencies'].items():
        if file_digest(project_path(root, name)) != sha:
            raise ValueError(f'{name} changed. Prepare a fresh packet and review affected passages.')
    if (decision.get('checked') != list(packet['sources'])
            or decision.get('screenshots') != [page['id'] for page in packet['pages']]):
        raise ValueError('Confirm every packet group and screenshot in reading order')
    if decision.get('unresolved') != []:
        raise ValueError('Resolve the review issues before staging')
    path = project_path(root, packet['accepted'])
    updated = read_json(path)
    baseline_digest = digest(updated)
    blocks, skips = text_blocks(updated), skipped_groups(updated)
    records = []
    for edit in decision.get('edits', []):
        block = blocks[edit['block']]
        paragraph, before, after, reason = (edit[k] for k in ('paragraph', 'before', 'after', 'reason'))
        if (type(paragraph) is not int or not 1 <= paragraph <= len(block['target'])
                or not all(isinstance(s, str) for s in (before, after, reason)) or not reason.strip()
                or not before.strip() or before == after):
            raise ValueError('Each edit needs an exact substring, paragraph number and source-grounded reason')
        target = block['target'][paragraph - 1]
        if before not in target or target.find(before) != target.rfind(before):
            raise ValueError(f'{edit["block"]} paragraph {paragraph}: edit must match exactly once')
        refs = [row['ref'] for row in packet['sources'][edit['block']]]
        by_locator = {ref.get('passage') or f'{ref["file"]}#{ref["block"]}': ref for ref in refs}
        locators = edit.get('passages', list(by_locator) if len(refs) == 1 else [])
        if (not isinstance(locators, list) or not locators or len(locators) != len(set(locators))
                or not set(locators) <= set(by_locator)):
            raise ValueError(f'{edit["block"]}: cite the affected source passages within this block')
        block['target'][paragraph - 1] = target.replace(before, after, 1)
        records.append({**edit, 'source_refs': [by_locator[locator] for locator in locators]})
    for key in {edit['block'] for edit in records}:
        block = blocks[key]
        block['target'] = [p for p in block['target'] if p.strip()]
        if not block['target']:
            raise ValueError(f'{key}: to remove an entire block, reconcile the source grouping with the numbered ledger')
    revisions, source_updates = {}, []
    for key, block in {**blocks, **skips}.items():
        rows = packet['sources'][key]
        for index, (old, row) in enumerate(zip(block['source_refs'], rows)):
            revisions[digest(old)] = row['ref']
            if old != row['ref']:
                source_updates.append({'block': key, 'before_ref': old, 'after_ref': row['ref'],
                                       'before': block['source'][index] if key in blocks else None,
                                       'after': row['text']})
        block['source_refs'] = [row['ref'] for row in rows]
        if key in blocks:
            block['source'] = [row['text'] for row in rows]
    for location in updated.get('coverage', {}).get('locations', []):
        old = location['source_ref']
        location['source_ref'] = revisions.get(digest(old), old)
    result_digest = digest(updated)
    result = path.with_name(f'{path.stem}-fidelity-{result_digest[:16]}.json')
    receipt = {'packet': packet['id'], 'batch': packet['batch'], 'base': packet['accepted'],
               'base_hash': packet['dependencies'][packet['accepted']],
               'result': result.relative_to(root).as_posix(), 'result_digest': result_digest,
               'edits': records, 'source_updates': source_updates,
               'metrics': metrics(decision.get('metrics', {})),
               'checked': decision['checked'], 'screenshots': decision['screenshots']}
    if result_digest == baseline_digest:
        receipt['result'] = packet['accepted']
    else:
        save_once(result, updated)
    save_once(directory / 'review.json', receipt)
    return receipt


def status(manifest, section, *, start=None):
    data = read_json(manifest)
    entries = [entry for entry in data['batches'] if entry['section'] == section]
    if not entries or (start is not None and start not in [entry['id'] for entry in entries]):
        raise ValueError('Unknown review section or start batch')
    if start is not None:
        entries = entries[next(i for i, entry in enumerate(entries) if entry['id'] == start):]
    receipts = data.get('fidelity_review', {})
    for entry in entries:
        receipt = receipts.get(entry['id'])
        if not receipt:
            return {'section': section, 'next_batch': entry['id'],
                    'accepted': entry['path'],
                    'first_anchor': anchor(read_json(batch_path(manifest.parent, entry)))}
        path = project_path(manifest.parent, receipt['file'])
        record = read_json(path)
        accepted = read_json(batch_path(manifest.parent, entry))
        if (file_digest(path) != receipt['sha256'] or record['result'] != entry['path']
                or record['result_digest'] != digest(accepted)):
            raise ValueError(f'{entry["id"]}: published review checkpoint changed')
    return {'section': section, 'next_batch': None, 'first_anchor': None}


def publish(manifest, output, directories):
    root = manifest.parent
    if output.parent != root or output == manifest:
        raise ValueError('Publish to a distinct manifest in the same project directory')
    data = read_json(manifest)
    entries = data['batches']
    positions = {entry['id']: i for i, entry in enumerate(entries)}
    supplied = []
    for directory in directories:
        path = directory / 'review.json'
        receipt = read_json(path)
        position = positions[receipt['batch']]
        entry = entries[position]
        if (entry['path'] != receipt['base'] or file_digest(batch_path(root, entry)) != receipt['base_hash']
                or digest(read_json(project_path(root, receipt['result']))) != receipt['result_digest']):
            raise ValueError('Reviewed batch or staged result changed. Reopen the review checkpoint.')
        supplied.append((position, path, receipt))
    indexes = [position for position, _, _ in supplied]
    if (not indexes or indexes != list(range(indexes[0], indexes[-1] + 1))
            or len({entries[i]['section'] for i in indexes}) != 1):
        raise ValueError('Publish consecutive review packets from one section in reading order')
    history = data.setdefault('fidelity_review', {})
    for position, path, receipt in supplied:
        entry = entries[position]
        entry['path'] = receipt['result']
        history[entry['id']] = {'file': path.relative_to(root).as_posix(), 'sha256': file_digest(path)}

    def check(candidate):
        project = read_project(candidate)
        full_inventory = project.document['inventory_complete'] and project.reviewed == len(project.units)
        if (project.source_issues or any(i['blocking'] for i in project.scope_issues)
                or (full_inventory and not project.complete)):
            raise ValueError(f'Cannot publish review: {project.checkpoint()}')

    if output.exists():
        if read_json(output) != data:
            raise ValueError('Output manifest already exists. Choose a new snapshot name.')
        check(output)
    else:
        save_atomic(output, (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'), check=check)
    return status(output, entries[indexes[-1]]['section'], start=entries[indexes[0]]['id'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    raw = commands.add_parser('raw', help='Freeze native OCR only for an unaccepted draft')
    raw.add_argument('output', type=Path)
    raw.add_argument('maps', type=Path, nargs='+')
    raw.add_argument('--first')
    raw.add_argument('--last')
    raw.add_argument('--context', type=Path)
    for command in ('prepare', 'stage', 'publish', 'status'):
        sub = commands.add_parser(command)
        sub.add_argument('manifest', type=lambda value: Path(value).resolve())
        if command in ('prepare', 'stage'):
            if command == 'prepare':
                sub.add_argument('batch')
                sub.add_argument('--context', type=Path)
            sub.add_argument('packet', type=lambda value: Path(value).resolve())
            if command == 'stage':
                sub.add_argument('decision', type=Path)
        elif command == 'publish':
            sub.add_argument('output', type=lambda value: Path(value).resolve())
            sub.add_argument('packets', type=lambda value: Path(value).resolve(), nargs='+')
        else:
            sub.add_argument('section')
            sub.add_argument('--from-batch')
    args = parser.parse_args()
    try:
        if args.command == 'raw':
            context = read_json(args.context) if args.context else None
            save_once(args.output, raw_packet(args.maps, first=args.first, last=args.last, context=context))
            result = {'raw_packet': str(args.output)}
        elif args.command == 'prepare':
            args.packet.relative_to(args.manifest.parent)
            context = read_json(args.context) if args.context else None
            result = {'packet': prepare(args.manifest, args.batch, args.packet, context=context)}
        elif args.command == 'stage':
            args.packet.relative_to(args.manifest.parent)
            receipt = stage(args.manifest, args.packet, read_json(args.decision))
            result = {'staged': receipt['result'], 'edits': len(receipt['edits'])}
        elif args.command == 'publish':
            result = publish(args.manifest, args.output, args.packets)
        else:
            result = status(args.manifest, args.section, start=args.from_batch)
        print(json.dumps(result, ensure_ascii=True))
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(1, f'Fidelity review failed: {exc}\n')


if __name__ == '__main__':
    main()
