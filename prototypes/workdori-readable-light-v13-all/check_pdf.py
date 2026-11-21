"""Render all PDF pages, inspect dimensions/text bounds and make contact sheets."""
from pathlib import Path
import json,subprocess,shutil
import pdfplumber
from pypdf import PdfReader
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/pdf/workdori-readable-light-v13-all-20261119'
meta=json.loads((OUT/'pages.json').read_text(encoding='utf-8'));pdf=OUT/meta['pdf']
render=OUT/'render';render.mkdir(exist_ok=True)
poppler=shutil.which('pdftoppm');assert poppler
subprocess.run([poppler,'-png','-r','72',str(pdf),str(render/'page')],check=True,timeout=60)
reader=PdfReader(pdf);assert len(reader.pages)==meta['page_count']
with pdfplumber.open(pdf) as doc:
    for i,(page,expected) in enumerate(zip(doc.pages,meta['pages']),1):
        assert [int(page.width),int(page.height)]==expected['size']
        words=page.extract_words()
        bad=[w['text'] for w in words if w['x0']<0 or w['x1']>page.width+.1 or w['top']<0 or w['bottom']>page.height+.1]
        assert not bad,(i,bad)
        im=Image.open(render/f'page-{i:02d}.png');assert im.size==tuple(expected['size'])
for page in reader.pages:
    for ref in page['/Resources'].get('/Font',{}).values():
        desc=ref.get_object().get('/FontDescriptor')
        if desc:assert any(key in desc.get_object() for key in ('/FontFile','/FontFile2','/FontFile3'))
files=sorted(render.glob('page-*.png'))
for start in range(0,len(files),16):
    board=Image.new('RGB',(1920,1360),'#E2E8F0');draw=ImageDraw.Draw(board)
    for i,path in enumerate(files[start:start+16]):
        im=Image.open(path).convert('RGB');im.thumbnail((464,304));x=i%4*480+8;y=i//4*340+28
        board.paste(im,(x,y));draw.text((x,y-20),f'{start+i+1:02d}',fill='#182230')
    board.save(OUT/f'contact-{start//16+1:02d}.png')
(OUT/'pdf-check.json').write_text(json.dumps(dict(page_count=len(files),all_pages_rendered=True,text_bounds_ok=True,fonts_embedded=True),indent=2),encoding='utf-8')
print(json.dumps(dict(page_count=len(files),rendered=True,bounds_ok=True,fonts_embedded=True)))
