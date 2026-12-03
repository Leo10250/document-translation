"""Copy only a reviewed project's dependencies for isolated full-inventory/export checks."""
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'document-translation/scripts'))
from source_files import read_json, save_json
from source_text import source_document
from validate import read_project
from build_epub import build


def run(original, destination):
    if destination.exists():
        raise ValueError('Choose a new empty confirmation workspace')
    destination.mkdir(parents=True)
    manifest = read_json(original/'manifest.json')
    index = read_json(original/'source-index.json')
    files = {original/'manifest.json',original/'source-index.json'}
    supplements = set()
    maps = sorted((original/'ocr-final/source').glob('p*.json'))
    for path in maps:
        files.add(path)
        doc = source_document(path)
        files.add(Path(doc['source']['image']))
        for art in doc['figures']:
            if art.get('image'): files.add((path.parent/art['image']).resolve())
        for review in [*doc.get('reviews',{}).values(),doc.get('order_review',{})]:
            if review.get('evidence'):
                evidence = (path.parent/review['evidence']).resolve()
                files.add(evidence)
                if evidence.with_suffix('.json').exists(): files.add(evidence.with_suffix('.json'))
    for row in index['pages']:
        files.add((original/row['image']).resolve())
    for figure in manifest['figures']:
        files.add(original/figure['path'])
        figure['source_ref'] = {'file':f"ocr-final/source/p{figure['source_page']:05}.json", 'figure':figure['native_id']}
    for row in manifest['batches']:
        batch = original/row['path']; files.add(batch)
        data = read_json(batch)
        for unit in data['units']:
            for block in unit['blocks']:
                for ref in block.get('source_refs',[]):
                    path = (batch.parent/ref['file']).resolve(); files.add(path)
                    if 'block' in ref: supplements.add(path.relative_to(original).as_posix())
    for path in files:
        relative = path.relative_to(original)
        target = destination/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,target)
    manifest['source_inventory'] = {'index':'source-index.json','maps':[p.relative_to(original).as_posix() for p in maps],
                                    'supplements':sorted(supplements),'complete':True}
    # Isolate the sole cover marker without dropping any translated cover text.
    first = manifest['batches'][0]
    data = read_json(destination/first['path'])
    if data['units'][0]['blocks'][0] == {'figure':'cover'}:
        data['units'][0]['blocks'].pop(0)
        save_json(destination/first['path'],data)
        cover = {'id':'cover-only','kind':'illustration','locator':'Original unnumbered cover composition'}
        manifest['units'].insert(0,cover)
        manifest['figures'][0]['unit'] = cover['id']
        save_json(destination/'reviewed/cover-only.json',{'units':[{'id':cover['id'],'blocks':[{'figure':'cover'}]}]})
        manifest['batches'].insert(0,{'id':cover['id'],'section':cover['id'],'title':'封面','show_heading':False,'path':'reviewed/cover-only.json'})
    save_json(destination/'manifest.json',manifest)
    project = read_project(destination/'manifest.json')
    save_json(destination/'audit.json',project.checkpoint())
    print(json.dumps(project.checkpoint(),ensure_ascii=True,indent=2))
    if project.complete:
        build(destination/'manifest.json',destination/'output/experimental-validated.epub',allow_partial=False)
        print('Isolated EPUB built and structurally verified')


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
