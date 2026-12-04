"""Reconcile a declared capture scope with actual accepted source references.

This accounts for known OCR/manual text and accepted art, not undetected print.
Legacy manifests stay explicitly unbound rather than acquiring a false guarantee.
"""
from collections import Counter
from pathlib import Path
import re

from source_files import file_digest, indexed_pages, read_json, pixel_box
from source_text import source_document


def identity(reference, root):
    return (str((root / reference['file']).resolve()),
            reference.get('passage', reference.get('block')))


def audit(binding, root, batches, figures):
    issues, expected, expected_text, skipped, rendered = [], [], {}, [], []

    def issue(reason, *, blocking=True, **locator):
        issues.append({'reason': reason, 'blocking': blocking, **locator})

    def local(name):
        path = (root/name).resolve()
        if not path.is_relative_to(root) or not isinstance(name, str):
            raise ValueError('Source inventory paths must stay within the project')
        return path

    if binding.get('complete') is not True:
        issue('Source inventory terminal scope is unfinished', blocking=False)
    pages = indexed_pages(local(binding['index']), read_json(local(binding['index'])))
    documents = {}
    for name in binding['maps']:
        path = local(name)
        doc = source_document(path)
        if doc['page_id'] in documents:
            issue('Duplicate source map', page=doc['page_id'])
        documents[doc['page_id']] = (path, doc)
    page_ids = {p.id for p in pages}
    for extra in set(documents)-page_ids:
        issue('Source map outside bound index', page=extra)
    image_hashes = {}
    accepted_art, art_aliases = {}, {}
    for page in pages:
        if page.id not in documents:
            issue('Missing source map for indexed page', blocking=False, page=page.id)
            continue
        path, doc = documents[page.id]
        source = doc['source']
        image_hashes.setdefault(page.image, None)
        if image_hashes[page.image] is None:
            image_hashes[page.image] = file_digest(page.image)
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
    for name in binding.get('supplements', []):
        path = local(name)
        blocks = [p.strip() for p in re.split(r'\n[ \t]*\n+', path.read_text(encoding='utf-8-sig').strip()) if p.strip()]
        for number, text in enumerate(blocks, 1):
            key = (str(path), number)
            supplement_keys.append(key)
            expected_text[key] = text
    if len(set(expected+supplement_keys)) != len(expected+supplement_keys):
        issue('Duplicate known source identity in inventory')
    for batch_path, data in batches:
        actual = []
        for unit in data['units']:
            for block in unit['blocks']:
                refs = block.get('source_refs', [])
                if 'source' in block and not refs:
                    issue('Bound source text has no references', batch=str(batch_path), unit=unit['id'])
                for text, ref in zip(block.get('source', []), refs):
                    key = identity(ref, batch_path.parent)
                    actual.append(key)
                    rendered.append(key)
                    if expected_text.get(key) != text:
                        issue('Accepted source text differs from inventory', source=key)
        for group in data.get('coverage', {}).get('groups', []):
            if 'skip' in group:
                refs = group.get('source_refs', [])
                if not refs or not isinstance(group['skip'], str) or not group['skip'].strip():
                    issue('Skip requires explicit source references and reason', batch=str(batch_path))
                keys = [identity(ref, batch_path.parent) for ref in refs]
                actual.extend(keys)
                skipped.extend(keys)
        locations = data.get('coverage', {}).get('locations', [])
        declared = [identity(row['source_ref'], batch_path.parent) for row in locations if 'source_ref' in row]
        if len(declared) != len(locations) or Counter(declared) != Counter(actual):
            issue('Coverage declarations disagree with actual rendered/reviewed-skip references', batch=str(batch_path))
    counts = Counter(rendered+skipped)
    for key in expected+supplement_keys:
        if not counts[key]:
            issue('Uncovered known source passage', blocking=False, source=key)
    for key, count in counts.items():
        if key not in expected_text:
            issue('Reference outside bound source inventory', source=key)
        if count > 1:
            issue('Duplicate source passage across accepted work', source=key, count=count)
    # Skips do not render; manual supplements have their own explicit file order.
    for sequence in (expected, supplement_keys):
        expected_rendered = [key for key in sequence if key in rendered]
        actual_rendered = [key for key in rendered if key in set(sequence)]
        if actual_rendered != expected_rendered:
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
        if represented[key] != 1:
            issue('Accepted source artwork missing or duplicated', blocking=False, source=key)
    return issues
