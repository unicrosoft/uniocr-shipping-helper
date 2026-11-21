"""Render every review page and check basic bounds and embedded fonts."""
from pathlib import Path
import json,shutil,subprocess
import pdfplumber
from pypdf import PdfReader
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/pdf/workdori-readable-light-v13-20261119'
PDF=next(OUT.glob('*.pdf'))
RENDER=OUT/'render';RENDER.mkdir(exist_ok=True)
poppler=shutil.which('pdftoppm')
if not poppler:raise RuntimeError('PDF rendering tool is unavailable')
subprocess.run([poppler,'-png','-r','72',str(PDF),str(RENDER/'page')],check=True,timeout=60)
reader=PdfReader(PDF);assert len(reader.pages)==14
checks=[]
with pdfplumber.open(PDF) as doc:
    for i,page in enumerate(doc.pages,1):
        words=page.extract_words()
        outside=[w['text'] for w in words if w['x0']<0 or w['x1']>page.width+.1 or w['top']<0 or w['bottom']>page.height+.1]
        assert not outside,(i,outside)
        path=RENDER/f'page-{i:02d}.png';im=Image.open(path)
        assert im.size==(int(page.width),int(page.height)),(i,im.size)
        checks.append(dict(page=i,size=im.size,words=len(words),outside=outside))
for page in reader.pages:
    for ref in page['/Resources'].get('/Font',{}).values():
        font=ref.get_object();desc=font.get('/FontDescriptor')
        if desc:
            assert any(k in desc.get_object() for k in ('/FontFile','/FontFile2','/FontFile3'))
board=Image.new('RGB',(1920,1408),'#E2E8F0');draw=ImageDraw.Draw(board)
for i,path in enumerate(sorted(RENDER.glob('page-*.png'))):
    im=Image.open(path).convert('RGB');im.thumbnail((464,310));x=(i%4)*480+8;y=(i//4)*352+28
    board.paste(im,(x,y));draw.text((x,y-20),f'{i+1:02d}',fill='#182230')
board.save(OUT/'contact.png')
(OUT/'pdf-check.json').write_text(json.dumps(dict(pages=checks,page_count=len(checks),all_pages_rendered=True,fonts_embedded=True),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(page_count=len(checks),rendered=True,bounds_ok=True,fonts_embedded=True)))
