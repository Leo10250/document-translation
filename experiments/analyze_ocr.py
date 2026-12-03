"""Post-run analyses; retain the frozen inference/reference files unchanged."""
from collections import defaultdict
import json
from pathlib import Path
import random
import re
import sys
import unicodedata

from ocr_benchmark import edits


def normalized(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text)).replace('—', '―')


def warnings(rows):
    warnings = []
    long = [r for r in rows if r['bbox'][3]-r['bbox'][1] >= 700 and (r['bbox'][3]-r['bbox'][1])/(r['bbox'][2]-r['bbox'][0]) >= 20]
    densities = sorted(len(normalized(r['baseline']))/(r['bbox'][3]-r['bbox'][1]) for r in long)
    median = densities[len(densities)//2] if densities else 0
    for row in long:
        text = normalized(row['baseline'])
        reasons = []
        if len(text)/(row['bbox'][3]-row['bbox'][1]) < median*.70:
            reasons.append('low column text density')
        if any(text.find(text[i:i+16], i+16) >= 0 for i in range(max(0,len(text)-31))):
            reasons.append('repeated 16-character span')
        if reasons:
            warnings.append({'line_id':row['line_id'], 'reasons':reasons,
                             'has_any_reference_error': normalized(row['text']) != text,
                             'substantial_error': edits(normalized(row['text']),text)['errors'] >= 5})
    return warnings


def analyze(workspace):
    report = {'secondary_normalization': 'NFKC; remove whitespace; map em dash U+2014 to horizontal bar U+2015. No lexical changes.',
              'review_limitations': 'Single implementing agent checked all 36 images before candidates; no independent human reference or measured human adjudication time.',
              'warning_analysis': 'Exploratory post-hoc analysis, not an untouched confirmatory E2 trial. No automatic source corrections.'}
    for split in ('development','heldout'):
        rows = [json.loads(s) for s in (workspace/f'{split}-results.jsonl').read_text(encoding='utf-8').splitlines()]
        strata = defaultdict(lambda: {'lines':0,'characters':0,'baseline':0,'candidate':0,'secondary_baseline':0,'secondary_candidate':0})
        pages = defaultdict(lambda:[0,0,0])
        full_differences = []
        changed, regressed, improved = [], [], []
        for r in rows:
            totals = strata[r['stratum']]
            totals['lines'] += 1; totals['characters'] += len(r['text'])
            totals['baseline'] += r['baseline_edits']['errors']; totals['candidate'] += r['candidate_edits']['errors']
            totals['secondary_baseline'] += edits(normalized(r['text']),normalized(r['baseline']))['errors']
            totals['secondary_candidate'] += edits(normalized(r['text']),normalized(r['candidate']))['errors']
            pages[r['page']][0] += r['baseline_edits']['errors']; pages[r['page']][1] += r['candidate_edits']['errors']; pages[r['page']][2] += len(r['text'])
            if r.get('full_repeat',r['baseline']) != r['baseline']: full_differences.append(r['line_id'])
            if r['candidate'] != r['baseline']:
                changed.append(r['line_id'])
                if r['candidate_edits']['errors'] > r['baseline_edits']['errors']: regressed.append(r['line_id'])
                if r['candidate_edits']['errors'] < r['baseline_edits']['errors']: improved.append(r['line_id'])
        rng, differences = random.Random(20261203), []
        for _ in range(10000):
            sample = rng.choices(list(pages.values()), k=len(pages))
            differences.append(100*sum(p[0]-p[1] for p in sample)/sum(p[2] for p in sample))
        differences.sort()
        queue = []
        for page in pages:
            queue.extend(warnings([r for r in rows if r['page']==page]))
        report[split] = {'strata':dict(strata), 'bootstrap_CER_reduction_percentage_points_95pct': [differences[250],differences[9749]],
                         'changed_lines':changed,'regressed_lines':regressed,'improved_lines':improved,
                         'full100_repeat_differs_from_native':full_differences,
                         'candidate_empty_whole_lines':sum(not r['candidate'].strip() for r in rows),
                         'baseline_empty_whole_lines':sum(not r['baseline'].strip() for r in rows),
                         'warning_queue':queue,'flagged':len(queue),
                         'flags_with_any_reference_error':sum(q['has_any_reference_error'] for q in queue),
                         'flags_with_substantial_error':sum(q['substantial_error'] for q in queue),
                         'substantial_error_lines':sum(edits(normalized(r['text']),normalized(r['baseline']))['errors']>=5 for r in rows)}
    (workspace/'analysis.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:{a:b for a,b in v.items() if a not in ('warning_queue','changed_lines','regressed_lines','improved_lines')} if isinstance(v,dict) else v for k,v in report.items()},ensure_ascii=True,indent=2))


if __name__ == '__main__':
    analyze(Path(sys.argv[1]))
