from pathlib import Path
import json,shutil,subprocess
import pdfplumber
from PIL import Image,ImageDraw
from pypdf import PdfReader
OUT=Path(__file__).resolve().parents[2]/'output/pdf/workdori-n01-clarity-v13-20261119'
PDF=next(OUT.glob('*.pdf'));render=OUT/'render';render.mkdir(exist_ok=True)
poppler=shutil.which('pdftoppm');assert poppler
subprocess.run([poppler,'-png','-r','72',str(PDF),str(render/'page')],check=True,timeout=60)
reader=PdfReader(PDF);assert len(reader.pages)==5
with pdfplumber.open(PDF) as doc:
    for i,p in enumerate(doc.pages,1):
        expected=(1920,1080) if i in (2,3) else (1920,1260)
        assert (int(p.width),int(p.height))==expected
        assert Image.open(render/f'page-{i}.png').size==expected
        outside=[w for w in p.extract_words() if w['x0']<0 or w['x1']>p.width+.1 or w['top']<0 or w['bottom']>p.height+.1]
        assert not outside,(i,outside)
for p in reader.pages:
    for ref in p['/Resources'].get('/Font',{}).values():
        desc=ref.get_object().get('/FontDescriptor')
        if desc:assert '/FontFile2' in desc.get_object()
board=Image.new('RGB',(1920,690),'#E2E8F0');draw=ImageDraw.Draw(board)
for i,p in enumerate(sorted(render.glob('page-*.png'))):
    im=Image.open(p).convert('RGB');im.thumbnail((624,305));x=i%3*640+8;y=i//3*345+28;board.paste(im,(x,y));draw.text((x,y-20),str(i+1),fill='#182230')
board.save(OUT/'contact.png');(OUT/'pdf-check.json').write_text(json.dumps(dict(pages=5,rendered=True,text_bounds=True,fonts_embedded=True)),encoding='utf-8')
print('5 pages rendered; native canvas and PDF text bounds verified')
