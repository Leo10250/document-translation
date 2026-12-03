"""Controlled typography stress cases; these are not external real-book evidence."""
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

SCRIPTS = Path(__file__).resolve().parents[1]/'document-translation/scripts'
sys.path.insert(0, str(SCRIPTS))
from recognition_candidate import recognizer, split_row
from ocr_benchmark import edits


def run(output, fonts):
    output.mkdir(parents=True, exist_ok=True)
    recognize, runtime = recognizer()
    text = '彼は約束を忘れていない。二〇二六年十二月三日、三人は静かな庭で再び会った。'
    records = []
    for font_path in fonts:
        for size in (16,24,32):
            font = ImageFont.truetype(str(font_path), size)
            for vertical in (False,True):
                image = Image.new('RGB',(1500,1800),'white')
                draw = ImageDraw.Draw(image)
                draw.rectangle((30,30,1470,1770),outline='gray',width=2)
                if vertical:
                    for number,char in enumerate(text):
                        draw.text((1100,80+number*size),char,font=font,fill='black')
                    # A nearby small ruby-like label remains outside the body crop.
                    ruby = ImageFont.truetype(str(font_path),max(8,size//2))
                    for number,char in enumerate('やくそく'):
                        draw.text((1100+size+3,80+number*size//2),char,font=ruby,fill='black')
                    box = [1100,80,1100+size,80+len(text)*size+size//3]
                else:
                    draw.text((80,80),text,font=font,fill='black')
                    box = [80,80,min(1480,80+len(text)*size),80+size+size//3]
                name = f'{font_path.stem}-{size}-{int(vertical)}'
                image.save(output/f'{name}.png')
                crop = image.crop(box)
                full = recognize(crop)
                candidate = full
                if vertical and crop.height>=700 and crop.height/crop.width>=20:
                    row = split_row(crop)
                    candidate = recognize(crop.crop((0,0,crop.width,row)))+recognize(crop.crop((0,row,crop.width,crop.height)))
                records.append({'font':str(font_path),'size':size,'vertical':vertical,'reference':text,
                                'full':full,'split_candidate':candidate,'full_edits':edits(text,full),
                                'candidate_edits':edits(text,candidate),'bbox':box,'image':name+'.png'})
    (output/'results.json').write_text(json.dumps({'runtime':runtime,'cases':records,
        'limitation':'Authored glyph-by-glyph vertical layouts with ruby/decorative controls; not natural typesetting or an external accuracy validation.'},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'cases':len(records),'full_errors':sum(r['full_edits']['errors'] for r in records),
                      'candidate_errors':sum(r['candidate_edits']['errors'] for r in records)},indent=2))


if __name__ == '__main__':
    run(Path(sys.argv[1]),[Path(s) for s in sys.argv[2:]])
