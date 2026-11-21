"""Final bounds, capture, rendered palette and source-preservation checks."""
from pathlib import Path
import json,sys
import pdfplumber
from PIL import Image
from collections import Counter
import hashlib
from pypdf import PdfReader
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"workdori-readable-light-v1"))
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"workdori-readable-light-v11"))
from grid_tokens import COLORS as C
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v12-20261119'
PDF_DIR=ROOT/'output/pdf/workdori-readable-light-v12-20261119'
pdf=next(PDF_DIR.glob('*.pdf'))
summary=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
with pdfplumber.open(pdf) as doc:
    assert len(doc.pages)==23
    for page in doc.pages:
        assert page.width==1920 and page.height==1260
        assert all(ch['x0']>=0 and ch['x1']<=page.width+.1 and ch['top']>=0 and ch['bottom']<=page.height+.1 for ch in page.chars)
        assert page.extract_text()
for side in ('before','after'):
    for code in summary['screens']:assert Image.open(OUT/side/f'{code}.png').size==(1920,1080)
rendered=list((PDF_DIR/'rendered').glob('page-*.png'));assert len(rendered)==23
reader=PdfReader(pdf);embedded=set()
for page in reader.pages:
    for ref in page['/Resources'].get('/Font',{}).values():
        f=ref.get_object();name=str(f.get('/BaseFont',''))
        if 'Pretendard' in name:
            assert f['/FontDescriptor'].get_object().get('/FontFile2')
            embedded.add(name.split('+')[-1])
assert {'Pretendard-Regular','Pretendard-Bold'}<=embedded
assets=Path(__file__).parent/'assets';asset_manifest=json.loads((assets/'manifest.json').read_text(encoding='utf-8'))
for name,meta in asset_manifest['files'].items():assert hashlib.sha256((assets/name).read_bytes()).hexdigest()==meta['sha256']
prior_hashes=json.loads((OUT/'previous-prototypes.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest for name,digest in prior_hashes.items())
scale_reports={n:json.loads((OUT/'scales'/n/'result.json').read_text(encoding='utf-8')) for n in ('100','125','150')}
assert all(r['failed']==0 and r['space_limited_reference_canvas'] for r in scale_reports.values())
for n in ('125','150'):
    for a,b in zip(scale_reports['100']['screens'],scale_reports[n]['screens']):
        assert [[line[2] for line in plan] for plan in a['table_plans']]==[[line[2] for line in plan] for plan in b['table_plans']]
component=Counter(Image.open(OUT/'after/components.png').convert('RGB').get_flattened_data())
observed={}
for name in ('blue','text','helper','success','success_bg','info','info_bg','warning','warning_bg','danger','danger_bg','cancelled','cancelled_bg'):
    hexcolor=C[name];rgb=tuple(int(hexcolor[i:i+2],16) for i in (1,3,5));observed[name]=component[rgb];assert component[rgb]>=5
sys.path.insert(0,str(ROOT/'scripts'))
from module_manifest import manifest
assert manifest(ROOT)==json.loads((OUT/'product-before.json').read_text(encoding='utf-8'))['files']
result={'pdf_pages':23,'text_within_pages':True,'full_screen_images_per_version':8,'all_pages_rendered':True,
    'rendered_palette_pixel_counts':observed,'source_manifest_unchanged':True,
    'visual_review':'All 23 PDF pages reviewed in contact sheet; pages 2, 3, 20, 22, 23 and all 8 after captures inspected at large size',
    'embedded_pdf_fonts':sorted(embedded),'source_assets_unchanged':True,'previous_prototypes_unchanged':True,
    'resource_bundle_sha256':hashlib.sha256((assets/'design-system.rcc').read_bytes()).hexdigest(),
    'scale_simulation':{n:{'passed':r['passed'],'failed':r['failed'],'space_constraint':True} for n,r in scale_reports.items()},
    'physical_windows_dpi_verified':False,'product_exe_built':False}
(OUT/'artifact-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
