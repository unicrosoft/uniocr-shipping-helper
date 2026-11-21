"""Final bounds, capture, rendered palette and source-preservation checks."""
from pathlib import Path
import json,sys
import pdfplumber
from PIL import Image
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"workdori-readable-light-v1"))
from grid_tokens import COLORS as C
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v11-20261119'
PDF_DIR=ROOT/'output/pdf/workdori-readable-light-v11-20261119'
pdf=next(PDF_DIR.glob('*.pdf'))
summary=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
with pdfplumber.open(pdf) as doc:
    assert len(doc.pages)==20
    for page in doc.pages:
        assert page.width==1920 and page.height==1260
        assert all(ch['x0']>=0 and ch['x1']<=page.width+.1 and ch['top']>=0 and ch['bottom']<=page.height+.1 for ch in page.chars)
        assert page.extract_text()
for side in ('before','after'):
    for code in summary['screens']:assert Image.open(OUT/side/f'{code}.png').size==(1920,1080)
rendered=list((PDF_DIR/'rendered').glob('page-*.png'));assert len(rendered)==20
component=Counter(Image.open(OUT/'after/components.png').convert('RGB').get_flattened_data())
observed={}
for name in ('blue','text','helper','success','success_bg','info','info_bg','warning','warning_bg','danger','danger_bg','cancelled','cancelled_bg'):
    hexcolor=C[name];rgb=tuple(int(hexcolor[i:i+2],16) for i in (1,3,5));observed[name]=component[rgb];assert component[rgb]>=5
sys.path.insert(0,str(ROOT/'scripts'))
from module_manifest import manifest
assert manifest(ROOT)==json.loads((OUT/'product-before.json').read_text(encoding='utf-8'))['files']
result={'pdf_pages':20,'text_within_pages':True,'full_screen_images_per_version':8,'all_pages_rendered':True,
    'rendered_palette_pixel_counts':observed,'source_manifest_unchanged':True,
    'visual_review':'All 20 PDF pages reviewed in contact sheet; pages 2, 3, 20 and all 8 after captures inspected at large size',
    'physical_windows_dpi_verified':False,'product_exe_built':False}
(OUT/'artifact-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
