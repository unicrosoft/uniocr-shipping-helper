"""Read-only review artifact checks; PDF renders go to isolated QA folder."""
from pathlib import Path
import json,subprocess,shutil,zipfile,re
from pypdf import PdfReader
import pdfplumber
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-style-v1-20261119'
PDF=next((ROOT/'output/pdf/workdori-style-v1-20261119').glob('*.pdf'))
TMP=ROOT/'.local/workdori-style-v1-20261119/pdf-qa';TMP.mkdir(parents=True,exist_ok=True)
reader=PdfReader(PDF);assert len(reader.pages)==45
outside=[]
with pdfplumber.open(PDF) as doc:
    for i,p in enumerate(doc.pages,1):
        assert len(p.extract_text() or '')>100
        for ch in p.chars:
            if ch['x0']<0 or ch['x1']>p.width+.2 or ch['top']<0 or ch['bottom']>p.height+.2:outside.append(i)
assert not outside,outside
poppler=shutil.which('pdftoppm');assert poppler
subprocess.run([poppler,'-scale-to','800','-png',str(PDF),str(TMP/'page')],check=True,capture_output=True)
pages=sorted(TMP.glob('page-*.png'));assert len(pages)==45
sheet=Image.new('RGB',(1800,8*452),'#d5dfed');draw=ImageDraw.Draw(sheet);font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',16)
for i,p in enumerate(pages):
    im=Image.open(p).convert('RGB');im.thumbnail((292,420));x=i%6*300;y=i//6*452;sheet.paste(im,(x+(300-im.width)//2,y+25));draw.text((x+8,y+3),f'PDF {i+1:02d}',font=font,fill='#18273c')
sheet.save(TMP/'contact.png')
for n in (1,4,5,10,18,20,29,45):
    subprocess.run([poppler,'-f',str(n),'-l',str(n),'-scale-to','1700','-singlefile','-png',str(PDF),str(TMP/f'large-{n:02d}')],check=True,capture_output=True)
html=(OUT/'index.html').read_text(encoding='utf-8')
js=re.search(r'<script>(.*?)</script>',html,re.S).group(1);(TMP/'gallery.js').write_text(js,encoding='utf-8')
node='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1117-1425-0_26.1117.1425.0_x64__3k8sg7r9htsxt/dependencies/node/bin/node.exe'
subprocess.run([node,'--check',str(TMP/'gallery.js')],check=True,capture_output=True)
with zipfile.ZipFile(next(OUT.glob('*.zip'))) as z:
    assert z.testzip() is None
    names=z.namelist();assert len([n for n in names if n.startswith('before/')])==40
    assert len([n for n in names if n.startswith('after/')])==40
    assert not any(Path(n).suffix.lower() in ('.exe','.db','.sqlite3','.onnx','.pth') for n in names)
assert len(list((OUT/'before').glob('*.png')))==40 and len(list((OUT/'after').glob('*.png')))==40
report=dict(pdf_pages=45,pdf_text_within_page=True,all_pages_rendered=45,before_screens=40,after_screens=40,gallery_js_syntax=True,zip_integrity=True,zip_contains_product_exe_or_db=False,physical_Windows_DPI_verified=False,manual_visual_review='pending inspection of rendered pages')
(OUT/'artifact-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))
