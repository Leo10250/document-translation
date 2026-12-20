"""Optional capability-probed Sumatra CLI preview; never required by the exporter."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from source_files import file_digest, save_json


def discover(configured=None):
    if configured:
        candidates = [Path(configured)]
    else:
        candidates = []
        found = shutil.which('sumatrapdf-tool.exe')
        if found:
            candidates.append(Path(found))
        for name in ('LOCALAPPDATA', 'ProgramFiles', 'ProgramFiles(x86)'):
            if os.environ.get(name):
                candidates.append(Path(os.environ[name])/'SumatraPDF'/'sumatrapdf-tool.exe')
    return next((p.resolve() for p in candidates if p.is_file()), None)


def command(executable, arguments):
    result = subprocess.run([str(executable), 'cli', *arguments], capture_output=True, timeout=120, check=False)
    if result.returncode:
        raise ValueError(result.stderr.decode('utf-8', errors='replace')[-1500:] or f'Sumatra exited {result.returncode}')
    return result.stdout.decode('utf-8-sig')


def preview(book, output, *, reader=None, pages='1', dpi=96):
    book, output = book.resolve(), output.resolve()
    if not re.fullmatch(r'[1-9][0-9]*(?:-[1-9][0-9]*)?(?:,[1-9][0-9]*(?:-[1-9][0-9]*)?)*', pages):
        raise ValueError('Use positive page numbers/ranges separated by commas')
    if not 36 <= dpi <= 300:
        raise ValueError('Preview DPI must be 36–300')
    executable = discover(reader)
    if executable is None:
        return {'status': 'unavailable', 'reason': 'Optional Sumatra console reader was not found'}
    try:
        help_text = command(executable, ['--help'])
    except (ValueError, subprocess.SubprocessError) as exc:
        return {'status': 'unsupported', 'reader': str(executable), 'reason': f'CLI capability probe failed: {exc}'}
    if not all(re.search(rf'^\s*{name}\s', help_text, re.M) for name in ('info', 'toc', 'render')):
        return {'status': 'unsupported', 'reader': str(executable), 'reason': 'Required CLI capabilities unavailable'}
    try:
        from PIL import Image
    except ImportError:
        return {'status': 'unavailable', 'reason': 'Install Pillow to verify native EPUB preview images'}
    if output.exists() and any(output.iterdir()):
        raise ValueError('Choose an empty preview output directory')
    output.mkdir(parents=True, exist_ok=True)
    original = file_digest(book)
    record = {'status': 'rendered', 'reader': str(executable), 'reader_sha256': file_digest(executable),
              'epub_sha256': original, 'pages': pages, 'dpi': dpi,
              'info': json.loads(command(executable, ['info', str(book), '--json'])),
              'toc': json.loads(command(executable, ['toc', str(book), '--json'])),
              'render': json.loads(command(executable, ['render', str(book), '--pages', pages, '--dpi', str(dpi),
                                                        '-o', str(output/'page-<N>.png'), '--json'])),
              'visual_inspection': 'pending', 'interactive_gui': 'not performed',
              'limitation': 'DPI changes raster resolution, not reader font size or reflow viewport'}
    if file_digest(book) != original:
        raise ValueError('Reader changed the input EPUB')
    images = sorted(output.glob('page-*.png'))
    if not images:
        raise ValueError('Reader reported success without rendered PNGs')
    for path in images:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image.load()
    record['images'] = [str(p) for p in images]
    save_json(output/'reader-report.json', record)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('book', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--reader', type=Path)
    parser.add_argument('--pages', default='1')
    parser.add_argument('--dpi', type=int, default=96)
    args = parser.parse_args()
    try:
        print(json.dumps(preview(args.book, args.output, reader=args.reader, pages=args.pages, dpi=args.dpi), ensure_ascii=True, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Optional preview failed: {exc}\n')
