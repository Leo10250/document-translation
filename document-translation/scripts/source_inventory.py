"""Reconcile a declared capture scope with actual accepted source references.

This accounts for known OCR/manual text and accepted art, not undetected print.
Legacy manifests stay explicitly unbound rather than acquiring a false guarantee.
"""
from collections import Counter
from pathlib import Path

from source_files import file_digest, indexed_pages, read_json, pixel_box, page_image, verify_capture_hash
from source_text import paragraphs, reference_identity, source_document


def batch_reference_order(data, rendered_groups, resolve):
    """Reconstruct ledger order using the accepted blocks and reasoned skips."""
    groups = data.get('coverage', {}).get('groups', [])
    if not groups:
        return [key for group in rendered_groups for key in group]
    order, consumed, next_alias = [], 0, 1
    for group in groups:
        first, last = group['first'], group['last']
        if not isinstance(last, str) or not last.isascii() or not last.isdecimal():
            raise ValueError('Invalid coverage alias')
        stop = int(last)
        if first != f'{next_alias:03}' or last != f'{stop:03}' or stop < next_alias:
            raise ValueError('Coverage aliases must be contiguous and ordered')
        if 'skip' in group:
            if not isinstance(group['skip'], str) or not group['skip'].strip():
                raise ValueError('Skip requires explicit source references and reason')
            keys = [resolve(ref) for ref in group.get('source_refs', [])]
        else:
            if consumed == len(rendered_groups):
                raise ValueError('Coverage groups exceed accepted text blocks')
            keys = rendered_groups[consumed]
            consumed += 1
        if len(keys) != stop - next_alias + 1:
            raise ValueError('Coverage alias range differs from its source references')
        next_alias = stop + 1
        order.extend(keys)
    if consumed != len(rendered_groups):
        raise ValueError('Coverage groups omit accepted text blocks')
    return order


def audit(binding, root, batches, figures, *, source_cache=None):
    # Only reuse reads from this read_project call. Inventory expectations are
    # still checked independently against the index, even for shared captures.
    cache = {} if source_cache is None else source_cache
    issues, expected, expected_text, accepted_order = [], [], {}, []

    def issue(reason, *, blocking=True, **locator):
        issues.append({'reason': reason, 'blocking': blocking, **locator})

    def local(name):
        if not isinstance(name, str) or not name or Path(name).is_absolute():
            raise ValueError('Source inventory paths must be project-relative')
        path = (root/name).resolve()
        if not path.is_relative_to(root):
            raise ValueError('Source inventory paths must stay within the project')
        return path

    if binding.get('complete') is not True:
        issue('Source inventory terminal scope is unfinished', blocking=False)
    text_only = 'text_files' in binding
    if text_only:
        if set(binding) & {'index', 'maps', 'supplements'} or not isinstance(binding['text_files'], list) or not binding['text_files']:
            raise ValueError('Text-only inventory requires a nonempty text_files list without image binding fields')
        pages, maps, text_files = [], [], binding['text_files']
    else:
        index_path = local(binding['index'])
        pages = indexed_pages(index_path, read_json(index_path))
        maps, text_files = binding['maps'], binding.get('supplements', [])
    if not isinstance(maps, list) or not isinstance(text_files, list):
        raise ValueError('Source maps and text files must be arrays')
    documents = {}
    for name in maps:
        path = local(name)
        doc = cache.get(('map', path)) or source_document(path)
        if doc['page_id'] in documents:
            issue('Duplicate source map', page=doc['page_id'])
        documents[doc['page_id']] = (path, doc)
    page_ids = {p.id for p in pages}
    for extra in set(documents)-page_ids:
        issue('Source map outside bound index', page=extra)
    image_hashes = {}
    accepted_art, art_aliases = {}, {}
    for page in pages:
        if page.capture_blocker:
            issue('Indexed capture has confirmed clipping', page=page.id, detail=page.capture_blocker)
        if page.expected_image_sha256 or page.legacy_pixel_prefix or page.id in documents:
            if page.image not in image_hashes:
                if page.legacy_pixel_prefix:
                    image_hashes[page.image] = page_image(page)[1]["image_sha256"]
                else:
                    image_hashes[page.image] = cache.get(('image', page.image)) or file_digest(page.image)
            verify_capture_hash(page, image_hashes[page.image])
        if page.id not in documents:
            issue('Missing source map for indexed page', blocking=False, page=page.id)
            continue
        path, doc = documents[page.id]
        source = doc['source']
        if (Path(source['image']).resolve() != page.image.resolve()
                or image_hashes[page.image] != source['image_sha256']
                or list(pixel_box(tuple(source['image_size']), page.region)) != source['crop_box']):
            issue('Source map does not match current indexed pixels/region', page=page.id)
        if any(i.get('blocking') for i in doc['issues']) or doc['coverage']['review']:
            issue('Source page has unresolved review', blocking=False, page=page.id)
        for passage in doc['passages']:
            key = (str(path), passage['id'])
            expected.append(key)
            expected_text[key] = passage['text']
        for art in doc['figures']:
            if art['status'] == 'accepted':
                key = (str(path), art['id'])
                canonical = (source['image_sha256'], art['id'])
                art_aliases[key] = canonical
                accepted_art[canonical] = path.parent/art['image']
                if art.get('image_sha256') and file_digest(accepted_art[canonical]) != art['image_sha256']:
                    issue('Accepted source artwork bytes changed after extraction/review', page=page.id, figure=art['id'])
            elif art['status'] != 'rejected':
                issue('Artwork disposition unresolved', blocking=False, page=page.id, figure=art['id'])
    supplement_keys = []
    seen_text_files = set()
    for name in text_files:
        path = local(name)
        if path in seen_text_files:
            issue('Duplicate source text file', source=str(path))
            continue
        seen_text_files.add(path)
        blocks = cache.get(('text', path))
        if blocks is None:
            blocks = paragraphs(path.read_text(encoding='utf-8-sig'))
        if not blocks:
            issue('Source text file has no paragraphs', source=str(path))
        for number, text in enumerate(blocks, 1):
            key = (str(path), number)
            supplement_keys.append(key)
            expected_text[key] = text
    for batch_path, data in batches:
        def resolve(ref):
            return reference_identity(ref, batch_path.parent, cache)

        rendered_groups = []
        for unit in data['units']:
            for block in unit['blocks']:
                if 'source' not in block:
                    continue
                refs = block.get('source_refs', [])
                if not refs:
                    issue('Bound source text has no references', batch=str(batch_path), unit=unit['id'])
                keys = [resolve(ref) for ref in refs]
                rendered_groups.append(keys)
                for text, key in zip(block['source'], keys):
                    if expected_text.get(key) != text:
                        issue('Accepted source text differs from inventory', source=key)
        try:
            actual = batch_reference_order(data, rendered_groups, resolve)
        except (KeyError, TypeError, ValueError) as exc:
            issue(f'Invalid coverage groups: {exc}', batch=str(batch_path))
            continue
        locations = data.get('coverage', {}).get('locations', [])
        declared = [resolve(row['source_ref']) for row in locations if 'source_ref' in row]
        if len(declared) != len(locations) or declared != actual:
            issue('Coverage declarations disagree with ordered rendered/reviewed-skip references', batch=str(batch_path))
        accepted_order.extend(actual)
    full_page_transcripts = set()
    for path, doc in documents.values():
        supplement = doc.get('page_review', {}).get('supplement')
        if not supplement:
            continue
        transcript = (path.parent / supplement).resolve()
        if transcript not in seen_text_files:
            issue('Full-page transcript is missing from the source inventory', page=doc['page_id'])
        if transcript in full_page_transcripts:
            issue('A full-page transcript must identify one logical page', page=doc['page_id'])
        full_page_transcripts.add(transcript)
        if any(i['code'] in ('stale_transcript_review', 'stale_page_review') for i in doc['issues']):
            issue('Full-page transcript needs visual revalidation', page=doc['page_id'])
    counts = Counter(accepted_order)
    for key in expected + supplement_keys:
        if not counts[key]:
            issue('Uncovered known source passage', blocking=False, source=key)
    for key, count in counts.items():
        if key not in expected_text:
            issue('Reference outside bound source inventory', source=key)
        if count > 1:
            issue('Duplicate source passage across accepted work', source=key, count=count)
    # Supplements have their own file order unless explicitly anchored to an image.
    for sequence in (expected, supplement_keys):
        expected_present = [key for key in sequence if key in counts]
        sequence_keys = set(sequence)
        actual_present = [key for key in accepted_order if key in sequence_keys]
        if actual_present != expected_present:
            issue('Accepted source references are out of inventory reading order')
    represented = Counter()
    for figure in figures:
        ref = figure.get('source_ref')
        if not ref:
            issue('Bound artwork requires a source reference', figure=figure['id'])
            continue
        key = (str((root/ref['file']).resolve()), ref.get('figure'))
        canonical = art_aliases.get(key)
        represented[canonical] += 1
        if canonical not in accepted_art or file_digest(local(figure['path'])) != file_digest(accepted_art[canonical]):
            issue('Packaged artwork does not match accepted source artwork', figure=figure['id'])
    for key in accepted_art:
        if represented[key] == 0:
            issue('Accepted source artwork missing', blocking=False, source=key)
        elif represented[key] > 1:
            issue('Accepted source artwork duplicated', source=key)
    return issues
