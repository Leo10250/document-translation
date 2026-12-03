"""Explicit real-model experiment; no book data or model downloads in this repository.

Workspace supplies corpus.json and visually verified ground-truth.jsonl. Splitting
is intentionally a candidate, never a replacement for a native OCR triplet.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random
import sys
import time


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def edits(reference, actual):
    # Stable Levenshtein alignment, substitutions preferred for tied alignments.
    previous = [(i, 0, 0, i) for i in range(len(actual) + 1)]
    for i, a in enumerate(reference, 1):
        current = [(i, 0, i, 0)]
        for j, b in enumerate(actual, 1):
            cost, s, d, ins = previous[j - 1]
            choices = [(cost + (a != b), s + (a != b), d, ins)]
            cost, s, d, ins = previous[j]
            choices.append((cost + 1, s, d + 1, ins))
            cost, s, d, ins = current[-1]
            choices.append((cost + 1, s, d, ins + 1))
            current.append(min(choices, key=lambda x: x[0]))
        previous = current
    return dict(zip(('errors', 'substitutions', 'deletions', 'insertions'), previous[-1]))


def split_row(image):
    import numpy as np
    ink = (np.asarray(image.convert('L')) < 180).sum(axis=1)
    middle = image.height // 2
    radius = max(2, int(image.height * .08))
    return min(range(middle - radius, middle + radius + 1), key=lambda y: (ink[y], abs(y-middle), y))


def run(workspace, split):
    import numpy as np
    from PIL import Image, ImageOps
    import yaml
    import parseq
    from parseq import PARSEQ
    from model_download import model_cache_dir
    base = Path(parseq.__file__).parent
    name = 'parseq-ndl-24x768-100-tiny-153epoch-261124.onnx'
    weights = next(p for p in (base/'model'/name, model_cache_dir()/name) if p.is_file())
    charset = base/'config'/'NDLmoji.yaml'
    configuration = {'recipe': 'vertical-h700-aspect20-middle8pct-lowink180-v1',
                     'weights': sha(weights), 'recognizer': sha(parseq.__file__), 'charset': sha(charset),
                     'reference': sha(workspace/'ground-truth.jsonl'), 'corpus': sha(workspace/'corpus.json')}
    frozen = workspace/'recipe.json'
    if frozen.exists() and json.loads(frozen.read_text()) != configuration:
        raise ValueError('Frozen recipe/reference changed; create a separately named experiment')
    if split == 'heldout' and not frozen.exists():
        raise ValueError('Freeze the development recipe before held-out inference')
    frozen.write_text(json.dumps(configuration, indent=2), encoding='utf-8')
    started = time.monotonic()
    model = PARSEQ(str(weights), list(yaml.safe_load(charset.read_text(encoding='utf-8'))['model']['charset_train']), device='cpu')
    initialization = time.monotonic()-started
    references = [json.loads(s) for s in (workspace/'ground-truth.jsonl').read_text(encoding='utf-8').splitlines()]
    if not all(r['verified'] for r in references):
        raise ValueError('References must be verified before candidate inference')
    pages = json.loads((workspace/'corpus.json').read_text())['pages']
    output = workspace/f'{split}-results.jsonl'
    done = [json.loads(s) for s in output.read_text(encoding='utf-8').splitlines()] if output.exists() else []
    completed = {r['line_id'] for r in done}
    with output.open('a', encoding='utf-8') as stream:
        for page in pages:
            if page['split'] != split:
                continue
            document = json.loads(Path(page['source']).read_text(encoding='utf-8'))
            lines = {r['id']: r for r in document['lines']}
            with Image.open(page['image']) as source:
                source = ImageOps.exif_transpose(source).convert('RGB')
                for ref in references:
                    if ref['page'] != page['page'] or ref['line_id'] in completed:
                        continue
                    line = lines[ref['line_id']]
                    crop = source.crop(tuple(map(int, line['bbox'])))
                    native = line['raw_text']
                    result = {**ref, 'baseline': native, 'candidate': native, 'eligible': False}
                    tick = time.monotonic()
                    if crop.height >= 700 and crop.height / crop.width >= 20:
                        boundary = split_row(crop)
                        full = model.read(np.asarray(crop)[:, :, ::-1].copy())
                        segments = [crop.crop((0, 0, crop.width, boundary)), crop.crop((0, boundary, crop.width, crop.height))]
                        texts = [model.read(np.asarray(s)[:, :, ::-1].copy()) for s in segments]
                        result.update(eligible=True, full_repeat=full, candidate=''.join(texts),
                                      segments=texts, split_y=int(line['bbox'][1])+boundary)
                    result['seconds'] = time.monotonic()-tick
                    result['baseline_edits'] = edits(ref['text'], native)
                    result['candidate_edits'] = edits(ref['text'], result['candidate'])
                    stream.write(json.dumps(result, ensure_ascii=False)+'\n')
                    stream.flush()
                    done.append(result)
            print(f"{split}: page {page['page']} saved", flush=True)
    by_page = defaultdict(lambda: {'baseline': 0, 'candidate': 0, 'characters': 0})
    for r in done:
        totals = by_page[r['page']]
        totals['baseline'] += r['baseline_edits']['errors']
        totals['candidate'] += r['candidate_edits']['errors']
        totals['characters'] += len(r['text'])
    values = list(by_page.values())
    rng = random.Random(20261203)
    deltas = []
    for _ in range(10000):
        sample = rng.choices(values, k=len(values))
        deltas.append(sum(v['baseline']-v['candidate'] for v in sample))
    deltas.sort()
    metrics = {'configuration': configuration, 'pages': dict(by_page), 'lines': len(done),
               'eligible': sum(r['eligible'] for r in done), 'initialization_seconds': initialization,
               'inference_seconds': sum(r['seconds'] for r in done),
               'baseline_errors': sum(v['baseline'] for v in values),
               'candidate_errors': sum(v['candidate'] for v in values),
               'reference_characters': sum(v['characters'] for v in values),
               'page_bootstrap_error_reduction_95pct': [deltas[250], deltas[9749]],
               'regressed_lines': [r['line_id'] for r in done if r['candidate_edits']['errors'] > r['baseline_edits']['errors']]}
    (workspace/f'{split}-metrics.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--split', choices=('development', 'heldout'), required=True)
    args = parser.parse_args()
    run(args.workspace, args.split)
