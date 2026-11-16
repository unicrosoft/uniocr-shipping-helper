"""Package existing Qt captures for conversation comparison; no product imports."""
from pathlib import Path
from io import BytesIO
import base64,json,re
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'.local/previews/ocr-review-space.html'
OUT.parent.mkdir(parents=True,exist_ok=True)
capture=Path(json.loads((ROOT/'.local/ocr-review-space-v1/latest.json').read_text())['output'])
def uri(path):
    image=Image.open(path).convert('RGB')
    image.thumbnail((1600,1200))
    data=BytesIO();image.save(data,format='WEBP',quality=88,method=6)
    return 'data:image/webp;base64,'+base64.b64encode(data.getvalue()).decode('ascii')
shots={}
for scale in (1,2):
    result=json.loads((capture/f'qt{scale}/result.json').read_text(encoding='utf-8'))
    for item in result['captures']:
        key=f"{item['theme']}-{item['size']}-{item['mode']}"
        shots[key]=uri(capture/f'qt{scale}'/item['file'])
template=Path(__file__).with_name('gallery-template.html').read_text(encoding='utf-8')
html=template.replace('__INITIAL_BALANCED__',shots['dark-compact-balanced']).replace('__INITIAL_FOCUS__',shots['dark-compact-focus'])
html=html.replace('__BEFORE__',uri(ROOT/'.local/input-source-fixed-20261115-233637/menu-2/review-1000.png')).replace('__SHOTS__',json.dumps(shots,separators=(',',':')))
assert not re.search(r'__[A-Z_]+__',html)
assert len(html.encode('utf-8'))<1_000_000
assert not any(tag in html.lower() for tag in ('<!doctype','<html','<head','<body','fetch('))
OUT.write_text(html,encoding='utf-8')
print(json.dumps(dict(path=str(OUT),bytes=OUT.stat().st_size,captures=len(shots)),ensure_ascii=True))
