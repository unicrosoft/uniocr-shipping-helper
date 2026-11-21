"""Read-only artifact/provenance checks and PDF rendering for visual QA."""
import hashlib,json,sys,shutil,subprocess,zipfile
from pathlib import Path
from pypdf import PdfReader
import pdfplumber
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-menu-v02-1080-20261119'
PDF=next((ROOT/'output/pdf/workdori-menu-v02-1080-20261119').glob('*.pdf'))
TMP=ROOT/'.local/menu-ui-v02-1080-20261119/pdf-review'
TMP.mkdir(parents=True,exist_ok=True)
reader=PdfReader(PDF)
assert len(reader.pages)==36
bounds=[]
with pdfplumber.open(PDF) as doc:
    for i,p in enumerate(doc.pages,1):
        assert len(p.extract_text() or '')>80
        for ch in p.chars:
            if ch['x0']<0 or ch['x1']>p.width+.2 or ch['top']<0 or ch['bottom']>p.height+.2:bounds.append(i)
assert not bounds,bounds
poppler=shutil.which('pdftoppm')
assert poppler,'Poppler must be available for final visual inspection'
subprocess.run([poppler,'-scale-to','700','-png',str(PDF),str(TMP/'page')],check=True,capture_output=True)
pages=sorted(TMP.glob('page-*.png'));assert len(pages)==36
font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',16)
sheet=Image.new('RGB',(1800,6*328),'#cdd7e6');draw=ImageDraw.Draw(sheet)
for i,p in enumerate(pages):
    im=Image.open(p).convert('RGB');im.thumbnail((292,298));x=i%6*300;y=i//6*328
    sheet.paste(im,(x+(300-im.width)//2,y+25));draw.text((x+8,y+3),f'PDF {i+1:02d}',fill='#152038',font=font)
sheet.save(TMP/'contact.png')
for n in (1,2,6,11,13,15,33):
    subprocess.run([poppler,'-f',str(n),'-l',str(n),'-scale-to','1400','-singlefile','-png',str(PDF),str(TMP/f'large-{n:02d}')],check=True,capture_output=True)
sys.path.insert(0,str(ROOT/'scripts'))
from module_manifest import manifest
old=json.loads((ROOT/'releases/Workdori-0.2.33-startup-target-20261118/source.json').read_text(encoding='utf-8'))['files']
current=manifest(ROOT)
different=sorted(k for k in set(old)|set(current) if old.get(k)!=current.get(k))
assert different==['scripts/verify_startup_target.py'],different
exe=ROOT/'releases/Workdori-0.2.33-startup-target-20261118/업무돌이-0.2.33.exe'
with exe.open('rb') as f:exe_hash=hashlib.file_digest(f,'sha256').hexdigest()
assert exe_hash=='7463f29267654f170b22a65bdaf9403a16b9576f93e184e1a4b9bc924d9153e9'
zpath=next(OUT.glob('*.zip'))
with zipfile.ZipFile(zpath) as z:
    assert z.testzip() is None
    names=z.namelist();assert len(names)==39
    assert not any(Path(n).suffix.lower() in {'.db','.sqlite3','.exe','.onnx','.jsonl'} for n in names)
    assert len([n for n in names if n.startswith('screens-final/') and n.endswith('.png')])==34
report={'pdf_pages':36,'pdf_text_in_bounds':True,'all_pages_rendered':36,'zip_entries':len(names),'image_screens':34,'product_manifest_matches_build_except_preexisting_verifier':different,'existing_exe_sha256':exe_hash,'business_database_accessed':False,'production_build_performed':False,'OS_DPI_verified':False,'manual_visual_review':'pending rendered-page inspection'}
(OUT/'artifact-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
