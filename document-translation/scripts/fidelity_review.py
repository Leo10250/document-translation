"""Package, stage and publish screenshot-backed fidelity review."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys

from editorial import hint_lines, inline_json, profile_hints
from review_checks import (PACKET_VERSION, payload, read_packet, review_groups, skipped_groups,
                           text_blocks, verify_coverage, verify_reviewed_sources)
from source_files import ID, digest, file_digest, read_json, save_atomic
from source_text import paragraphs, reference_issue, reference_path, source_document
from translation_batch import save_once
from validate import (batch_source_issues, project_path, read_project, review_image_issue,
                      verify_review_receipt)


def batch_path(root, entry):
    return project_path(root, entry['path'])


def anchor(data):
    locations = data.get('coverage', {}).get('locations', [])
    if locations and 'source_ref' in locations[0]:
        return locations[0]['source_ref']
    refs = next((block['source_refs'] for block in text_blocks(data).values() if block.get('source_refs')), [])
    return refs[0] if refs else None


def prepare(manifest, batch, directory, *, context=None, source_pages=()):
    root = manifest.parent
    manifest_data = read_json(manifest)
    entries = manifest_data['batches']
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

    def include_page(file):
        if file not in pages:
            doc = source_document(file)
            source = doc['source']
            image = Path(source['image'])
            image.relative_to(root)
            if image not in dependencies:
                dependencies[image] = file_digest(image)
            if dependencies[image] != source['image_sha256']:
                raise ValueError(f'{doc["page_id"]}: original screenshot changed')
            if file not in dependencies:
                dependencies[file] = file_digest(file)
            cache['image', image] = dependencies[image]
            cache['map', file] = doc
            pages[file] = {'id': doc['page_id'], 'map': file.relative_to(root).as_posix(),
                           'image': image.relative_to(root).as_posix(), 'crop_box': source['crop_box'],
                           'sha256': source['image_sha256'],
                           'raw': [{k: line[k] for k in ('id', 'raw_text', 'status')} for line in doc['lines']]}
        return cache['map', file]

    for file in source_pages:
        include_page(project_path(root, file.resolve().relative_to(root).as_posix()))
    linked_transcripts = {}
    binding = manifest_data.get('source_inventory', {})
    groups = review_groups(baseline)
    needs_transcripts = binding.get('supplements') and any(
        'passage' not in ref for group in groups.values() for ref in group.get('source_refs', []))
    for name in binding.get('maps', []) if needs_transcripts else ():
        map_path = project_path(root, name)
        review = read_json(map_path).get('page_review', {})
        if review.get('supplement'):
            transcript = (map_path.parent / review['supplement']).resolve()
            linked_transcripts.setdefault(transcript, []).append(map_path)
    sources, files = {}, {}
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
            resolved = reference_path(ref, path.parent, cache)
            if resolved not in files:
                files[resolved] = project_path(root, resolved.relative_to(root).as_posix())
            file = files[resolved]
            if file not in dependencies:
                dependencies[file] = file_digest(file)
            if 'passage' in ref:
                if source_pages and file not in pages:
                    raise ValueError('--source-page must include every linked screenshot in reading order')
                doc = include_page(file)
                passage = next((p for p in doc['passages'] if p['id'] == ref['passage']), None)
                if passage is None:
                    raise ValueError(f'{ref["passage"]} disappeared. Reconcile with a new numbered ledger.')
                current, text = {**ref, 'revision': passage['revision']}, passage['text']
            else:
                for map_path in linked_transcripts.get(file, []):
                    if not source_pages or map_path not in pages:
                        raise ValueError('Supply the complete ordered --source-page list including the full-page transcript image')
                    if any(issue.get('blocking') for issue in cache['map', map_path]['issues']):
                        raise ValueError('Full-page transcript needs visual revalidation')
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
        raise ValueError('Fidelity review requires original screenshot references')
    if len({page['id'] for page in pages.values()}) != len(pages):
        raise ValueError('Fidelity review requires unique screenshot page IDs')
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
    draft = {'neighbors': neighboring_target, 'targets': {key: block['target'] for key, block in blocks.items()}}
    breaks = [f'{unit["id"]}:{i}' for unit in baseline['units']
              for i, block in enumerate(unit['blocks'], 1)
              if 'target' in block and i > 1 and unit['blocks'][i - 2].get('break')]
    if breaks:
        draft['break_before'] = breaks
    # Keep Chinese examples on the draft side, covered by its digest.
    if 'editorial_profile' in manifest_data:
        profile = read_json(project_path(root, manifest_data['editorial_profile']))
        passages = (row['text'] for key in ordered_groups if key in blocks for row in sources[key])
        draft.update(profile_hints(profile, passages, include_glossary='glossary' not in (context or {})))
    packet = {'schema_version': PACKET_VERSION, 'draft_digest': digest(draft), 'group_order': ordered_groups, 'batch': batch, 'section': entry['section'], 'title': entry['title'],
              'accepted': entry['path'], 'context': context or {}, 'neighbors': neighboring_source,
              'pages': list(pages.values()), 'sources': sources,
              'skip_reasons': {key: block['skip'] for key, block in skips.items()},
              'dependencies': {p.relative_to(root).as_posix(): sha for p, sha in dependencies.items()}}
    packet['id'] = digest(packet)
    save_once(directory / 'source.json', packet)
    save_once(directory / 'draft.json', {'id': packet['id'], **draft})
    return packet['id']


def read_draft(directory, packet):
    try:
        draft = read_json(directory / 'draft.json')
    except (OSError, ValueError) as exc:
        raise ValueError(f'{packet["batch"]}: Cannot read the prepared draft. Prepare a fresh packet.') from exc
    if draft.get('id') != packet['id'] or digest(payload(draft)) != packet.get('draft_digest'):
        raise ValueError(f'{packet["batch"]}: Prepared draft changed. Prepare a fresh packet and review it again.')
    return draft


def locator(ref):
    return ref.get('passage') or f'{ref["file"]}#{ref["block"]}'


def preview(directory, *, draft=False, compact=False, paired=False):
    """Keep the first reading source-only. Optionally align the draft with the Japanese."""
    if paired and not draft:
        raise ValueError('--paired requires --draft after the source reading')
    packet = read_packet(directory / 'source.json')
    side = read_draft(directory, packet) if draft else packet
    lines = [f'{packet["batch"]} {packet["section"]} {packet["title"]}', f'packet {packet["id"]}']
    if draft:
        lines.extend(hint_lines(side))
    for key in ('context', 'neighbors'):
        if side.get(key):
            lines.append(f'{key} {inline_json(side[key])}')
    # Only abbreviate a shared unit. Skips keep their own complete identifiers.
    prefix = ''
    if compact:
        units = {key.partition(':')[0] for key in packet['group_order'] if key not in packet['skip_reasons']}
        if len(units) == 1 and 'skip' not in units:
            prefix = units.pop() + ':'
            lines.append(f'@ groups {prefix}')
    if draft:
        breaks = set(side.get('break_before', []))
        for group in packet['group_order']:
            if group in packet['skip_reasons']:
                continue
            if group in breaks:
                lines.append('!break')
            paragraphs = side['targets'][group]
            refs = packet['sources'][group]
            if paired:
                lines.append('原 ' + ''.join(row['text'] for row in refs))
            for number, text in enumerate(paragraphs, 1):
                label = group.removeprefix(prefix)
                if compact and len(refs) > 1:
                    label += f' ×{len(refs)}'
                if len(paragraphs) > 1:
                    label += f' ¶{number}'
                lines.append(f'[{label}] {text}')
        return '\n'.join(lines)

    current = {locator(row['ref']): row['text'] for rows in packet['sources'].values() for row in rows}
    for page in packet['pages']:
        lines.append(f'@ {page["id"]} {page["image"]} crop {page["crop_box"]} map {page["map"]}')
        for number, line in enumerate(page['raw'], 1):
            key = line['id']
            if line['status'] != 'included' or key not in current or current[key] != line['raw_text']:
                lines.append(f'OCR #{number} {key} {line["status"]} {line["raw_text"]}')
    lines.extend(source_rows(packet, prefix, compact))
    return '\n'.join(lines)


def source_rows(packet, prefix, compact):
    """Render each stable source once, including groups split by a page turn."""
    line_prefix = ''
    for group in packet['group_order']:
        reason = packet['skip_reasons'].get(group)
        heading = f'[{group.removeprefix(prefix)}]' + (f' skipped: {reason}' if reason else '')
        if not compact or reason:
            yield heading
            heading = ''
        for row in packet['sources'][group]:
            key = locator(row['ref'])
            if compact and 'passage' in row['ref']:
                match = re.fullmatch(rf'({ID.pattern}-)(l[0-9]+)', key)
                if match:
                    if line_prefix != match[1]:
                        line_prefix = match[1]
                        yield f'@ lines {line_prefix}'
                    key = match[2]
            label = f'{heading} {key}' if heading else key
            yield f'{label} {row["text"]}'
            heading = ''


def expand_checked(checked, limit):
    """Allow explicit consecutive IDs within one unit. Never infer work from the packet."""
    if not isinstance(checked, list) or not all(isinstance(key, str) for key in checked):
        raise ValueError('Confirm every packet group and screenshot in reading order')
    result = []
    for key in checked:
        match = re.fullmatch(rf'({ID.pattern}):([1-9][0-9]*)-([1-9][0-9]*)', key)
        if not match:
            result.append(key)
            continue
        unit, start, stop = match[1], int(match[2]), int(match[3])
        if unit == 'skip' or stop <= start or stop - start + 1 > limit - len(result):
            raise ValueError('Invalid checked range. List skips and nonconsecutive groups separately.')
        result.extend(f'{unit}:{i}' for i in range(start, stop + 1))
    return result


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


def edit_citations(edit, refs):
    """Resolve explicit one-based positions within this packet group to durable IDs."""
    keys = [locator(ref) for ref in refs]
    selected = edit.get('passages', keys if len(refs) == 1 else [])
    if isinstance(selected, list) and selected and len(set(keys)) == len(keys):
        if all(type(n) is int and 1 <= n <= len(keys) for n in selected):
            selected = [keys[n - 1] for n in selected]
        if (all(isinstance(s, str) and s in keys for s in selected)
                and len(set(selected)) == len(selected)):
            return selected
    raise ValueError(f'{edit["block"]}: cite the affected source passages within this block '
                     f'(1-{len(keys)} in order: {", ".join(keys)})')


def proof_text(updated):
    """Read the proposed Chinese continuously, without crossing a unit or a figure."""
    lines = []
    for unit in updated['units']:
        if lines:
            lines.append('')
        for block in unit['blocks']:
            if 'target' in block:
                lines.extend(block['target'])
            elif 'figure' in block:
                lines.append(f'[figure {block["figure"]}]')
            elif block.get('break'):
                lines.append('')
    return '\n'.join(lines)


def proof_changes(packet, edits):
    """Keep the Chinese reading uninterrupted. Repeat only the groups that changed."""
    by_group = {}
    for edit in edits:
        by_group.setdefault(edit['block'], []).append(edit)
    lines = []
    for key in packet['group_order']:
        if key not in by_group:
            continue
        original = ''.join(row['text'] for row in packet['sources'][key])
        lines.append(f'[{key}] {original}')
        for edit in by_group[key]:
            lines.append(f'¶{edit["paragraph"]} {inline_json(edit["before"])} → {inline_json(edit["after"])}')
    return '\n'.join(lines)


def stage(manifest, directory, decision, *, proof=False, paired=False):
    if paired and not proof:
        raise ValueError('--paired requires --proof when staging')
    root = manifest.parent
    packet = read_packet(directory / 'source.json')
    if packet['id'] != decision.get('packet'):
        raise ValueError('Review decision does not match the current source packet')
    entries = read_json(manifest)['batches']
    if not any(entry['id'] == packet['batch'] and entry['path'] == packet['accepted'] for entry in entries):
        raise ValueError('Accepted checkpoint changed. Prepare the current batch again.')
    for name, sha in packet['dependencies'].items():
        if file_digest(project_path(root, name)) != sha:
            raise ValueError(f'{name} changed. Prepare a fresh packet and review affected passages.')
    decision = {**decision, 'checked': expand_checked(decision.get('checked'), len(packet['group_order']))}
    verify_coverage(packet, decision)
    draft = read_draft(directory, packet)
    if decision.get('unresolved') != []:
        raise ValueError('Resolve the review issues before staging')
    path = project_path(root, packet['accepted'])
    updated = read_json(path)
    baseline_digest = digest(updated)
    blocks = text_blocks(updated)
    groups = review_groups(updated)
    if draft.get('targets') != {key: block['target'] for key, block in blocks.items()}:
        raise ValueError(f'{packet["batch"]}: Prepared targets differ from the accepted batch. Prepare a fresh packet.')
    records = []
    for edit in decision.get('edits', []):
        block = blocks[edit['block']]
        paragraph = edit.get('paragraph', 1 if len(block['target']) == 1 else None)
        before, after, reason = (edit[k] for k in ('before', 'after', 'reason'))
        if (type(paragraph) is not int or not 1 <= paragraph <= len(block['target'])
                or not all(isinstance(s, str) for s in (before, after, reason)) or not reason.strip()
                or not before.strip() or before == after):
            raise ValueError('Each edit needs an exact substring, paragraph number and source-grounded reason')
        target = block['target'][paragraph - 1]
        if before not in target or target.find(before) != target.rfind(before):
            raise ValueError(f'{edit["block"]} paragraph {paragraph}: edit must match exactly once')
        refs = [row['ref'] for row in packet['sources'][edit['block']]]
        by_locator = {locator(ref): ref for ref in refs}
        locators = edit_citations(edit, refs)
        block['target'][paragraph - 1] = target.replace(before, after, 1)
        record = {**edit, 'paragraph': paragraph, 'source_refs': [by_locator[key] for key in locators]}
        if 'passages' in edit:
            record['passages'] = locators
        records.append(record)
    for key in {edit['block'] for edit in records}:
        block = blocks[key]
        block['target'] = [p for p in block['target'] if p.strip()]
        if not block['target']:
            raise ValueError(f'{key}: to remove an entire block, reconcile the source grouping with the numbered ledger')
    revisions, source_updates = {}, []
    for key, block in groups.items():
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
        if 'source_ref' in location:
            old = location['source_ref']
            location['source_ref'] = revisions.get(digest(old), old)
    verify_reviewed_sources(packet, updated)
    result_digest = digest(updated)
    result = path.with_name(f'{path.stem}-fidelity-{result_digest[:16]}.json')
    receipt = {'packet': packet['id'], 'batch': packet['batch'], 'base': packet['accepted'],
               'base_hash': packet['dependencies'][packet['accepted']],
               'result': result.relative_to(root).as_posix(), 'result_digest': result_digest,
               'edits': records, 'source_updates': source_updates,
               'metrics': metrics(decision.get('metrics', {})),
               'checked': decision['checked'], 'screenshots': decision['screenshots']}
    if proof:
        text = proof_text(updated)
        if paired and records:
            text += '\n\n' + proof_changes(packet, records)
        return text
    if result_digest == baseline_digest:
        receipt['result'] = packet['accepted']
    else:
        save_once(result, updated)
    save_once(directory / 'review.json', receipt)
    return receipt


def status(manifest, section, *, start=None):
    data = read_json(manifest)
    if data['document'].get('fidelity_review_required') is False:
        project = read_project(manifest)
        if project.document['fidelity_review_required']:
            raise ValueError('Screenshot-backed projects require fidelity review. Set fidelity_review_required to true in the working manifest.')
    entries = [entry for entry in data['batches'] if entry['section'] == section]
    if not entries or (start is not None and start not in [entry['id'] for entry in entries]):
        raise ValueError('Unknown review section or start batch')
    if start is not None:
        entries = entries[next(i for i, entry in enumerate(entries) if entry['id'] == start):]
    receipts = data.get('fidelity_review', {})
    root = manifest.parent
    cache = {}
    for entry in entries:
        path = batch_path(root, entry)
        accepted = read_json(path)
        if not text_blocks(accepted):
            continue
        batch = entry['id']
        pending = {'section': section, 'next_batch': batch, 'accepted': entry['path'],
                   'first_anchor': anchor(accepted)}
        if batch not in receipts:
            return pending
        _, _, packet = verify_review_receipt(root, entry, accepted, receipts[batch])
        issues = batch_source_issues(entry, accepted, path, cache)
        if issues:
            order = {digest(row['source_ref']): i
                     for i, row in enumerate(accepted.get('coverage', {}).get('locations', []))
                     if 'source_ref' in row}
            first = min(issues, key=lambda issue: order.get(digest(issue['source']), len(order)))
            return pending | {'first_anchor': first['source'], 'reason': 'source_changed',
                              'detail': first['reason']}
        image_issue = review_image_issue(root, packet, cache)
        if image_issue:
            return pending | {'reason': 'source_changed', 'detail': image_issue}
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
    if (not indexes or indexes != sorted(set(indexes))
            or len({entry['section'] for entry in entries[indexes[0]:indexes[-1] + 1]}) != 1):
        raise ValueError('Publish consecutive text review packets from one section in reading order')
    eligible = [i for i in range(indexes[0], indexes[-1] + 1)
                if text_blocks(read_json(batch_path(root, entries[i])))]
    if indexes != eligible:
        raise ValueError('Publish consecutive text review packets from one section in reading order')
    data['document']['fidelity_review_required'] = True
    history = data.setdefault('fidelity_review', {})
    for position, path, receipt in supplied:
        entry = entries[position]
        entry['path'] = receipt['result']
        history[entry['id']] = {'file': path.relative_to(root).as_posix(), 'sha256': file_digest(path)}

    baseline = read_project(manifest)
    previous_editorial = {digest(issue) for issue in baseline.editorial_issues if issue["blocking"]}
    resume = None

    def check(candidate):
        nonlocal resume
        project = read_project(candidate, strict_receipts=True)
        full_inventory = project.document['inventory_complete'] and project.reviewed == len(project.units)
        if (project.source_issues or any(i['blocking'] for i in project.scope_issues)
                or (full_inventory and project.scope_issues)):
            raise ValueError(f'Cannot publish review: {project.checkpoint(summary=True)}')
        blockers = [issue for issue in project.editorial_issues if issue["blocking"]]
        introduced = [issue for issue in blockers if digest(issue) not in previous_editorial]
        if introduced:
            raise ValueError(f"Review introduces blocking editorial findings: {introduced}")
        resume = status(candidate, entries[indexes[-1]]['section'], start=entries[indexes[0]]['id'])
        if blockers:
            resume["editorial_issues"] = blockers

    if output.exists():
        if read_json(output) != data:
            raise ValueError('Output manifest already exists. Choose a new snapshot name.')
        check(output)
    else:
        save_atomic(output, (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'), check=check)
    return resume


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    show = commands.add_parser('show', help='Read the source first, then the draft in a separate call')
    show.add_argument('packet', type=Path)
    show.add_argument('--draft', action='store_true', help='Show numbered Chinese paragraphs only after source review')
    show.add_argument('--paired', action='store_true', help='Include each Japanese group above its Chinese draft')
    show.add_argument('--compact', action='store_true', help='Show shared group and line prefixes once')
    for command in ('prepare', 'stage', 'publish', 'status'):
        sub = commands.add_parser(command)
        sub.add_argument('manifest', type=lambda value: Path(value).resolve())
        if command in ('prepare', 'stage'):
            if command == 'prepare':
                sub.add_argument('batch')
                sub.add_argument('--context', type=Path)
                sub.add_argument('--show', action='store_true', help='Print the source view immediately')
                sub.add_argument('--compact', action='store_true', help='Show the source with shared prefixes once')
                sub.add_argument('--bundle', type=Path, metavar='PAGES',
                                 help='Return compact source and ordered full-page paths as JSON')
                sub.add_argument('--compact-margins', action='store_true',
                                 help='Shorten repeated white margins in bundle views')
                sub.add_argument('--source-page', type=Path, action='append', default=[],
                                 help='Supply the complete ordered map list when a supplement adds a page')
            sub.add_argument('packet', type=lambda value: Path(value).resolve())
            if command == 'stage':
                sub.add_argument('decision', type=Path)
                sub.add_argument('--paired', action='store_true',
                                 help='With --proof, append the Japanese and changes for edited groups')
                action = sub.add_mutually_exclusive_group()
                action.add_argument('--proof', action='store_true',
                                    help='Check the decision and print continuous Chinese without staging')
                action.add_argument('--publish', type=lambda value: Path(value).resolve(), metavar='OUTPUT',
                                    help='Publish this staged review to a distinct manifest')
        elif command == 'publish':
            sub.add_argument('output', type=lambda value: Path(value).resolve())
            sub.add_argument('packets', type=lambda value: Path(value).resolve(), nargs='+')
        else:
            sub.add_argument('section')
            sub.add_argument('--from-batch')
    args = parser.parse_args()
    try:
        if args.command == 'show':
            sys.stdout.reconfigure(encoding='utf-8')
            print(preview(args.packet, draft=args.draft, compact=args.compact, paired=args.paired))
            return
        if args.command == 'prepare':
            if args.compact_margins and not args.bundle:
                parser.error('--compact-margins requires --bundle')
            args.packet.relative_to(args.manifest.parent)
            context = read_json(args.context) if args.context else None
            result = {'packet': prepare(args.manifest, args.batch, args.packet, context=context,
                                        source_pages=args.source_page)}
            if args.show or args.compact or args.bundle:
                sys.stdout.reconfigure(encoding='utf-8')
                view = preview(args.packet, compact=args.compact or bool(args.bundle))
                if args.bundle:
                    from inspect_source import page_bundle

                    packet = read_packet(args.packet / 'source.json')
                    maps = [project_path(args.manifest.parent, page['map']) for page in packet['pages']]
                    labels = {row['ref']['passage']: row['ref']['passage'] for group in packet['sources'].values()
                              for row in group if 'passage' in row['ref']}
                    view = page_bundle(view, maps, args.bundle, labels=labels, review=True,
                                       compact_margins=args.compact_margins)
                print(view)
                return
        elif args.command == 'stage':
            args.packet.relative_to(args.manifest.parent)
            receipt = stage(args.manifest, args.packet, read_json(args.decision), proof=args.proof, paired=args.paired)
            if args.proof:
                sys.stdout.reconfigure(encoding='utf-8')
                print(receipt)
                return
            result = {'staged': receipt['result'], 'edits': len(receipt['edits'])}
            if args.publish:
                result['resume'] = publish(args.manifest, args.publish, [args.packet])
        elif args.command == 'publish':
            result = publish(args.manifest, args.output, args.packets)
        else:
            result = status(args.manifest, args.section, start=args.from_batch)
        print(json.dumps(result, ensure_ascii=True))
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(1, f'Fidelity review failed: {exc}\n')


if __name__ == '__main__':
    main()
