"""Stage stable unnumbered frames; accept only explicit image/neighbor-backed identities.

Draft capture never turns a page or joins the numbered capture loop. Keep this
exception index separate, then compose source indexes in verified reading order.
"""
import argparse
import json
from pathlib import Path
import re

from PIL import Image
from capture_pages import fingerprint, read_profile, wait_for_frame, write_png
from source_files import box, crop, digest, file_digest, identifier, indexed_pages, positive_int, read_json, save_json
from source_text import area, intersection, relative_path
from translation_batch import save_once


def position(value):
    match = re.fullmatch(r'([1-9][0-9]*)/([1-9][0-9]*)', value or '')
    if not match or int(match[1]) > int(match[2]):
        raise ValueError('Record the observed public reader position as current/total')
    return tuple(map(int, match.groups()))


def stage(reader, profile, destination, *, reader_position, setup_evidence, timeout=30, read_label=None):
    position(reader_position)
    if setup_evidence is None:
        raise ValueError("Review a clean setup image before staging an exception")
    frame = wait_for_frame(reader, profile, {}, read_label, timeout=timeout, identity_pending=True,
                           setup_evidence=setup_evidence)
    image = destination.parent/f'{destination.stem}-{fingerprint(frame)[:16]}.png'
    write_png(image, frame)
    record = {'schema_version': 1, 'status': 'identity_pending', 'profile': profile,
              'profile_digest': digest(profile), 'reader_position': reader_position,
              'image': relative_path(image, destination.parent), 'image_sha256': file_digest(image),
              'frame_size': list(frame.size), 'pixels': fingerprint(frame),
              'label_probe': 'numeric_only' if read_label else 'not_run',
              'observed_labels': [read_label(crop(frame,p['label'])) for p in profile['pages']] if read_label else None}
    save_once(destination, record)
    return record


def checked_frame(record_path):
    record = read_json(record_path)
    if record.get('status') != 'identity_pending' or digest(record['profile']) != record['profile_digest']:
        raise ValueError('Invalid or changed pending capture profile')
    image = (record_path.parent/record['image']).resolve()
    if file_digest(image) != record['image_sha256']:
        raise ValueError('Pending capture bytes changed')
    with Image.open(image) as opened:
        frame = opened.convert('RGB')
    if list(frame.size) != record['frame_size'] or fingerprint(frame) != record['pixels']:
        raise ValueError('Pending capture pixels or geometry changed')
    return record, image


def neighbor(value, root, size):
    if not isinstance(value,dict) or not value.get('anchor','').strip():
        raise ValueError('Each neighbor needs an actually viewed image, position and content anchor')
    position(value.get('position'))
    image = (root/value['image']).resolve()
    with Image.open(image) as opened:
        opened.load()
        if list(opened.size) != size:
            raise ValueError('Neighbor capture geometry changed; reverify the layout join')
    return {'image':str(image), 'sha256':file_digest(image), 'position':value['position'], 'anchor':value['anchor']}


def accept(pending_path, index_path, review, *, review_root=None):
    record, image = checked_frame(pending_path)
    root = review_root or pending_path.parent
    if review.get('reader_position') != record['reader_position'] or not review.get('reason','').strip():
        raise ValueError('Review must explicitly confirm the staged reader position and reason')
    current = position(record['reader_position'])
    neighbors = {}
    for side in ('before','after'):
        value = review.get(side)
        if value is None:
            if not review.get('scope_start' if side=='before' else 'scope_end','').strip():
                raise ValueError('Verify both neighboring anchors or explicitly document a scope endpoint')
            continue
        proof = neighbor(value, root, record['frame_size'])
        observed = position(proof['position'])
        if observed[1] != current[1] or not (observed[0] < current[0] if side=='before' else observed[0] > current[0]):
            raise ValueError('Neighbor reader positions contradict the claimed navigation order')
        with Image.open(proof['image']) as opened:
            same = fingerprint(opened.convert('RGB')) == record['pixels']
        if same and not review.get('identical_frames_reason','').strip():
            raise ValueError('Identical frames are ambiguous; independently verify distinct positions and explain blank/stalled-frame evidence')
        neighbors[side] = proof
    rows = review.get('pages')
    if not isinstance(rows,list) or not 1 <= len(rows) <= 2:
        raise ValueError('Explicitly identify one or two logical pages; never infer a kind from a missing label')
    index = read_json(index_path) if index_path.exists() else {'schema_version':1,'layout':record['profile']['layout']+'-exceptions',
                    'capture_exceptions':True,'profile_digest':record['profile_digest'],'frame_size':record['frame_size'],'pages':[]}
    if not index.get('capture_exceptions') or 'capture_run' in index:
        raise ValueError('Use a separate exception index; do not weaken a numbered capture run')
    if index.get('profile_digest') != record['profile_digest'] or index.get('frame_size') != record['frame_size']:
        raise ValueError('Exception profile or geometry changed; use a new index and verify the layout join')
    indexed_pages(index_path,index)
    for existing in index['pages']:
        if file_digest(index_path.parent/existing['image']) != existing['capture_review']['image_sha256']:
            raise ValueError('Previously accepted exception capture changed')
        for proof in existing['capture_review']['neighbors'].values():
            if file_digest(index_path.parent/proof['image']) != proof['sha256']:
                raise ValueError('Previously verified neighbor evidence changed')
    token = file_digest(pending_path)
    existing_ids = {p['id'].casefold() for p in index['pages']}
    additions, ids = [], set()
    for page in rows:
        key = identifier(page['id'])
        if key.casefold() in ids:
            raise ValueError('Duplicate logical page ID in review')
        ids.add(key.casefold())
        if page.get('kind') not in ('text','illustration','blank') or 'printed_label' not in page or not page.get('anchor','').strip():
            raise ValueError('Every page needs a reviewed kind, explicit printed_label (possibly null), and content anchor')
        label = page['printed_label']
        if label is not None and (type(label) is not int or label < 1):
            raise ValueError('Printed labels must be positive integers or null')
        region = box(page['crop'])
        protected = [p['crop'] for p in record['profile']['pages']]
        covered = sum(intersection(region,p) for p in protected)
        if len(protected)==2:
            overlap = [max(protected[0][0],protected[1][0]),max(protected[0][1],protected[1][1]),
                       min(protected[0][2],protected[1][2]),min(protected[0][3],protected[1][3])]
            covered -= intersection(region,overlap)
        if covered < area(region)-1e-12:
            raise ValueError('Reviewed page lies outside the staged protected source region')
        if record['observed_labels'] is not None and label not in record['observed_labels'] and not page.get('label_review_reason','').strip():
            raise ValueError('Explain the visually verified label recognition discrepancy')
        proof = {'pending_sha256':token,'image_sha256':record['image_sha256'],'reader_position':record['reader_position'],
                 'reason':review['reason'],'anchor':page['anchor'],'neighbors':{
                     side:{**n,'image':relative_path(n['image'],index_path.parent)} for side,n in neighbors.items()},
                 'scope_start':review.get('scope_start'),'scope_end':review.get('scope_end'),
                 'identical_frames_reason':review.get('identical_frames_reason'),
                 'label_review_reason':page.get('label_review_reason')}
        additions.append({'id':key,'kind':page['kind'],'image':relative_path(image,index_path.parent), 'crop':region,
                          'printed_label':label,'capture_review':proof})
    prior = [p for p in index['pages'] if p.get('capture_review',{}).get('pending_sha256')==token]
    if prior:
        if prior != additions:
            raise ValueError('This pending frame was already accepted differently; preserve it and re-review explicitly')
        return index
    if ids & existing_ids:
        raise ValueError('Logical page ID already exists in this exception index')
    if len(additions) == 2 and intersection(additions[0]['crop'], additions[1]['crop']) > 1e-12:
        raise ValueError('Logical pages overlap; retain a complete composition as one page')
    if index['pages']:
        last = index['pages'][-1]['capture_review']['reader_position']
        if position(last)[0] >= current[0] or neighbors.get('before',{}).get('position') != last:
            raise ValueError('Exception index join needs the last accepted frame as its verified preceding anchor')
        if neighbors['before']['sha256'] != index['pages'][-1]['capture_review']['image_sha256']:
            raise ValueError('Preceding anchor does not match the last accepted exception frame')
    index['pages'].extend(additions)
    save_json(index_path,index)
    return index


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    draft=commands.add_parser('stage');draft.add_argument('profile',type=Path);draft.add_argument('pending',type=Path)
    draft.add_argument('--position',required=True);draft.add_argument('--setup-evidence',required=True,type=Path)
    draft.add_argument('--timeout',type=positive_int,default=30)
    reviewed=commands.add_parser('accept');reviewed.add_argument('pending',type=Path);reviewed.add_argument('index',type=Path)
    reviewed.add_argument('review',type=Path)
    args=parser.parse_args()
    try:
        if args.command=='stage':
            from windows_reader import WindowsReader
            profile=read_profile(args.profile)
            result=stage(WindowsReader(profile['window_title']),profile,args.pending.resolve(),reader_position=args.position,
                         setup_evidence=args.setup_evidence.resolve(),timeout=args.timeout)
        else:
            result=accept(args.pending.resolve(),args.index.resolve(),read_json(args.review),review_root=args.review.resolve().parent)
        print(json.dumps(result,ensure_ascii=True,indent=2))
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
        parser.exit(1,f'Capture exception failed: {exc}\n')


if __name__=='__main__':
    main()
