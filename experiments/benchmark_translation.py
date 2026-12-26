"""Replay local validation and measure text sent to a translator. No model calls."""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter


SCRIPTS = Path(__file__).resolve().parents[1] / 'document-translation' / 'scripts'


def validate_once(scripts, manifest):
    if not (scripts / 'validate.py').is_file():
        raise ValueError('Supply a scripts directory containing validate.py')
    sys.path.insert(0, str(scripts))
    from source_files import digest
    from validate import read_project

    start = perf_counter()
    project = read_project(manifest, strict_receipts=True)
    seconds = perf_counter() - start
    if not project.complete:
        raise ValueError('Supply a complete, validated project with current receipts')
    return {'seconds': seconds, 'checkpoint': digest(project.checkpoint()), 'files': len(project.files)}


def timings(manifest, baseline, runs):
    # A fresh interpreter for each sample keeps module imports and caches separate.
    paths = {'current': SCRIPTS}
    if baseline:
        paths['baseline'] = baseline
    samples = {name: [] for name in paths}
    expected = None
    for i in range(runs):
        for name in reversed(paths) if i % 2 else paths:
            result = subprocess.check_output([sys.executable, '-B', __file__, str(manifest),
                                              '--validate-once', str(paths[name])])
            row = json.loads(result)
            samples[name].append(row.pop('seconds'))
            if expected is not None and expected != row:
                raise ValueError('Validation results changed during replay')
            expected = row
    return {key: {'seconds': values, 'median': median(values)} for key, values in samples.items()}


def views(manifest, ledgers, size):
    sys.path.insert(0, str(SCRIPTS))
    import fidelity_review
    import translation_batch
    from editorial import hint_lines, profile_hints
    from source_files import read_json
    from validate import project_path

    counts = Counter()
    for ledger in ledgers:
        data = read_json(ledger)
        counts['ledgers'] += 1
        counts['numbered'] += size(translation_batch.preview(data))
        counts['numbered_compact'] += size(translation_batch.preview(data, compact=True))
    project = read_json(manifest)
    profile = None
    if 'editorial_profile' in project:
        profile = read_json(project_path(manifest.parent, project['editorial_profile']))
    for receipt in project.get('fidelity_review', {}).values():
        directory = project_path(manifest.parent, receipt['file']).parent
        counts['packets'] += 1
        for side in ('source', 'draft'):
            data = read_json(directory / f'{side}.json')
            counts[side + '_json'] += size(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
            counts[side + '_view'] += size(fidelity_review.preview(directory, draft=side == 'draft'))
            counts[side + '_compact'] += size(fidelity_review.preview(directory, draft=side == 'draft', compact=True))
            if side == 'source' and profile:
                # Compare the same compact spelling format with and without per-batch selection.
                passages = (r['text'] for key in data['group_order'] if key not in data['skip_reasons']
                            for r in data['sources'][key])
                hints = profile_hints(profile, passages)
                counts['selected_hints'] += size('\n'.join(hint_lines(hints)))
                counts['selected_terms'] += sum(len(terms) for terms in hints.get('glossary', {}).values())
    if counts['packets'] and profile:
        # One rendering per canonical term, even for names that overlap or have aliases.
        all_hints = profile_hints(profile, (), include_glossary=False)
        terms = {}
        for term in profile['glossary']['entries']:
            choices = [term['target'], *term.get('allowed', [])]
            terms.setdefault(term['status'], {})[term['source']] = choices if len(choices) > 1 else choices[0]
        all_hints['glossary'] = terms
        counts['all_hints_once'] = size('\n'.join(hint_lines(all_hints)))
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--baseline', type=Path, help='Trusted scripts directory from the comparison checkout')
    parser.add_argument('--runs', type=int, default=3)
    parser.add_argument('--ledgers', type=Path, nargs='+', default=[])
    parser.add_argument('--tokens', action='store_true', help='Use tiktoken o200k_base instead of character counts')
    parser.add_argument('--validate-once', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    manifest = args.manifest.resolve()
    if args.validate_once:
        print(json.dumps(validate_once(args.validate_once, manifest)))
        return
    if args.runs < 1:
        parser.error('--runs must be positive')
    if args.tokens:
        import tiktoken
        encoding = tiktoken.get_encoding('o200k_base')

        def size(text):
            return len(encoding.encode_ordinary(text))
    else:
        size = len
    print(json.dumps({'validation': timings(manifest, args.baseline, args.runs),
                      'text_unit': 'o200k_base' if args.tokens else 'characters',
                      'views': views(manifest, args.ledgers, size)}, indent=2))


if __name__ == '__main__':
    main()
