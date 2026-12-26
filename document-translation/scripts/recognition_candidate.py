"""Opt-in line recovery candidates, never canonical OCR or automatic acceptance."""
import argparse
from difflib import SequenceMatcher
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys

from PIL import Image, ImageOps
from inspect_source import checked_source
from source_files import digest, file_digest, read_json, save_json
from source_text import contains, intersection


RECIPE = 'vertical-h700-aspect20-middle8pct-lowink180-v1'
REPETITION_RECIPE = 'vertical-aspect20-middle8pct-lowink180-v1'
LEGACY_SHORT_RECIPE = 'short-column-aspect20-middle8pct-lowink180-pad2-v1'
SHORT_RECIPE = 'short-column-aspect10-middle8pct-lowink180-pad2-v1'
COLUMN_RECIPES = (LEGACY_SHORT_RECIPE, SHORT_RECIPE)
ROW_RECIPE = 'short-row-aspect10-middle8pct-lowink180-v1'


def short_bounds(document, line):
    bounds = list(map(int, line["bbox"]))
    x, y, right, bottom = bounds
    padded = [x-2, y-2, right+2, bottom+2]
    if not contains(document["source"]["crop_box"], padded):
        return bounds
    neighbors = [other["bbox"] for other in document["lines"] if other["id"] != line["id"] and other["bbox"]]
    neighbors.extend(ruby["bbox"] for ruby in document["ruby"] if ruby.get("bbox"))
    if any(intersection(padded, box) > intersection(bounds, box) for box in neighbors):
        return bounds
    return padded


def split_eligible(width, height, *, recipe=RECIPE):
    if recipe == ROW_RECIPE:
        return height > 0 and width >= 10 * height
    if recipe == SHORT_RECIPE:
        return width > 0 and height >= 10 * width
    minimum = 700 if recipe == RECIPE else 0
    return width > 0 and height >= max(minimum, 20 * width)


def split_row(image):
    middle, radius = image.height // 2, max(2, int(image.height * .08))
    start, stop = middle - radius, middle + radius + 1
    width = image.width
    band = image.crop((0, start, width, stop)).convert('L')
    ink = band.point([1] * 180 + [0] * (256 - 180)).tobytes()

    def score(y):
        offset = (y - start) * width
        return ink.count(1, offset, offset + width), abs(y - middle), y

    return min(range(start, stop), key=score)


def inputs(document, line_id, runtime, *, recipe=RECIPE):
    if recipe not in (RECIPE, REPETITION_RECIPE, ROW_RECIPE, *COLUMN_RECIPES):
        raise ValueError("Unknown recognition recipe")
    line = next((line for line in document['lines'] if line['id'] == line_id), None)
    if not line or line['status'] == 'excluded' or not line['bbox']:
        raise ValueError('Select a known non-excluded line with original-pixel coordinates')
    if not contains(document['source']['crop_box'], line['bbox']):
        raise ValueError('Resolve cross-page source indexing before requesting a recognition candidate')
    record = {'recipe': recipe, 'page': document['page_id'], 'line': line_id, 'bbox': line['bbox'],
            'pixel_digest': document['source']['pixel_digest'], 'image_sha256': document['source']['image_sha256'],
            'raw_key': document['raw_key'], 'raw_text': line['raw_text'], 'current_text': line['text'], 'runtime': runtime}
    if recipe in COLUMN_RECIPES:
        record["crop"] = short_bounds(document, line)
        # Keep existing candidate identities for columns eligible before the extension.
        x, y, right, bottom = map(int, line['bbox'])
        if split_eligible(right - x, bottom - y, recipe=LEGACY_SHORT_RECIPE):
            record['recipe'] = LEGACY_SHORT_RECIPE
    return record


def verify(record, document, runtime, *, recipe=RECIPE):
    expected = inputs(document, record['input']['line'], runtime, recipe=recipe)
    if record['input'] != expected or record['result_digest'] != digest({k:v for k,v in record.items() if k != 'result_digest'}):
        raise ValueError('Stale or damaged recognition candidate')
    return record


def candidate_filename(identity):
    return f"{identity['line']}-{digest(identity)[:24]}.json"


def candidate(path, line_id, output, recognize, runtime, *, recipe=RECIPE):
    document = checked_source(path)
    identity = inputs(document, line_id, runtime, recipe=recipe)
    output = output / candidate_filename(identity)
    if output.exists():
        return verify(read_json(output), document, runtime, recipe=recipe)
    x, y, right, bottom = map(int, identity['bbox'])
    if not split_eligible(right-x, bottom-y, recipe=recipe):
        if recipe == ROW_RECIPE:
            raise ValueError('Select a horizontal row at least ten times as wide as it is tall')
        if recipe == SHORT_RECIPE:
            raise ValueError('Select a vertical column at least ten times as tall as it is wide')
        raise ValueError('This experimental recipe is limited to long narrow vertical columns')
    bounds = identity.get("crop") or [x, y, right, bottom]
    with Image.open(document['source']['image']) as source:
        image = ImageOps.exif_transpose(source).convert('RGB').crop(bounds)
    if recipe == ROW_RECIPE:
        # Transpose only for the ink search. Read both crops in the original orientation.
        cut = split_row(image.transpose(Image.Transpose.TRANSPOSE))
        regions = [(0, 0, cut, image.height), (cut, 0, image.width, image.height)]
    else:
        cut = split_row(image)
        regions = [(0, 0, image.width, cut), (0, cut, image.width, image.height)]
    boxes = [[x + bounds[0], y + bounds[1], r + bounds[0], b + bounds[1]] for x, y, r, b in regions]
    crops = [image.crop(region) for region in regions]
    full = recognize(image) if recipe == RECIPE else None
    segments = [{'bbox': box, 'pixels': digest({'size': crop.size, 'bytes_sha256': hashlib.sha256(crop.tobytes()).hexdigest()}),
                 'text': recognize(crop)} for box,crop in zip(boxes,crops)]
    record = {'kind': 'derived-recognition-candidate', 'input': identity,
              'full_repeat': full, 'segments': segments, 'candidate': ''.join(s['text'] for s in segments),
              'acceptance': 'requires original-image review and inspect_source correct; no automatic promotion',
              'limitation': 'Can improve omissions but introduce split-boundary glyph/name errors; failed general held-out adoption gate'}
    if recipe in (*COLUMN_RECIPES, ROW_RECIPE):
        if recipe == ROW_RECIPE:
            record['limitation'] = 'Experimental horizontal split. Verify both halves and the join against the print.'
        elif identity['recipe'] == SHORT_RECIPE:
            record['limitation'] = 'Experimental shorter column. Verify both halves and the join against the print.'
        if any(not segment["text"].strip() for segment in segments):
            raise ValueError("Line retry returned an empty segment")
        before, after = identity["current_text"], record["candidate"]
        record["changes"] = [
            {"original_span": [a,b], "original": before[a:b], "candidate": after[c:d]}
            for tag,a,b,c,d in SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
            if tag != "equal"
        ]
    record['result_digest'] = digest(record)
    # Source may have changed during inference. Do not cache a candidate for old pixels.
    verify(record, checked_source(path), runtime, recipe=recipe)
    save_json(output, record)
    return record


def recognizer():
    import numpy as np
    import parseq
    import yaml
    from model_download import model_cache_dir
    from ocr_images import runtime_fingerprint
    if not importlib.metadata.version('ndlocr-lite').startswith('2.'):
        raise ValueError('Use the installed NDLOCR-Lite v2 environment')
    base = Path(parseq.__file__).parent
    name = 'parseq-ndl-24x768-100-tiny-153epoch-261124.onnx'
    locations = [base/'model'/name, model_cache_dir()/name]
    if sys.platform == 'win32':
        locations.append(Path.home()/'AppData/Local/ndlocr-lite/models/v2'/name)
    weights = next((p for p in locations if p.is_file()), None)
    if weights is None:
        raise ValueError('Pre-provision the official 100-character model; this helper never downloads weights')
    runtime = runtime_fingerprint(sys.executable)
    weight_sha = file_digest(weights)
    if weight_sha != '06462b0dbd5b0b8508545c8c3d485cf20dbf4ffa652fe145e69c9e7457080602':
        raise ValueError('The recovery model does not match the official NDLOCR-Lite v2 weights')
    runtime.update(pillow=importlib.metadata.version('Pillow'), numpy=importlib.metadata.version('numpy'),
                   onnxruntime=importlib.metadata.version('onnxruntime'), device='cpu', weight_sha256=weight_sha)
    model = None

    def read(image):
        nonlocal model
        if model is None:
            charset = yaml.safe_load((base/'config/NDLmoji.yaml').read_text(encoding='utf-8'))['model']['charset_train']
            model = parseq.PARSEQ(str(weights), list(charset), device='cpu')
        return model.read(np.asarray(image)[:,:,::-1].copy())

    return read, runtime


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('ids', nargs='+')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--short-column', dest='recipe', action='store_const', const=SHORT_RECIPE,
                       help='Offer a padded split for a flagged short column')
    group.add_argument('--short-row', dest='recipe', action='store_const', const=ROW_RECIPE,
                       help='Offer a left-to-right split for a suspect horizontal row')
    parser.set_defaults(recipe=RECIPE)
    parser.add_argument('--compact', action='store_true', help='Print only the line, suggestion and review requirement')
    args = parser.parse_args()
    try:
        if not 1 <= len(args.ids) <= 8 or len(set(args.ids)) != len(args.ids):
            raise ValueError('Select 1–8 distinct lines after inspecting the source uncertainty')
        if args.compact:
            sys.stdout.reconfigure(encoding='utf-8')
        read, runtime = recognizer()
        source, output = args.source.resolve(), args.output.resolve()
        for key in args.ids:
            result = candidate(source, key, output, read, runtime, recipe=args.recipe)
            if args.compact:
                print(f'{key} (verify against print) {result["candidate"]}')
            else:
                print(json.dumps(result, ensure_ascii=True))
    except (OSError, ValueError, KeyError, ImportError) as exc:
        parser.exit(1, f'Recovery candidate failed: {exc}\n')
