"""Check the actual before/after evidence without opening business data."""
from pathlib import Path
import hashlib,json,sys
from PIL import Image,ImageChops

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v13-20261119'
before=json.loads((OUT/'before/result.json').read_text(encoding='utf-8'))
after=json.loads((OUT/'after/result.json').read_text(encoding='utf-8'))
checks=[]
def check(name,passed):checks.append(dict(name=name,passed=bool(passed)))
check('focused UI checks passed',after['failed']==0)
for code in ('N01','N05','N08','N16'):
    a=Image.open(OUT/'before'/f'{code}-protected.png').convert('RGB')
    b=Image.open(OUT/'after'/f'{code}-protected.png').convert('RGB')
    check(code+' unchanged pixels',a.size==b.size and ImageChops.difference(a,b).getbbox() is None)
for key in ('KPP','closing'):
    check(key+' original synthetic records preserved',before['metrics'][key]==after['metrics'][key])
old,new=(data['metrics']['calendar'] for data in (before,after))
check('calendar horizontal gap halved',new['horizontal']*2==old['horizontal'])
check('calendar vertical gap unchanged',new['vertical']==old['vertical'])
check('calendar cell dimensions unchanged',new['cells']==old['cells'])
check('calendar todo ratio unchanged at 2:1',old['ratio']==new['ratio']==2)
origins={}
for field in ('month','day'):
    im=Image.open(OUT/'after'/f'N02-{field}-field.png').convert('RGB')
    ink=[(x,y) for y in range(4,im.height-4) for x in range(4,100) if im.getpixel((x,y))==(24,34,48)]
    origins[field]=[min(x for x,y in ink),min(y for x,y in ink)]
check('N02 rendered year/month glyphs have same origin',origins['month']==origins['day'])
sys.path.insert(0,str(ROOT/'scripts'))
from module_manifest import manifest
check('product files unchanged',manifest(ROOT)==json.loads((OUT/'product-before.json').read_text(encoding='utf-8'))['files'])
previous=json.loads((OUT/'previous-prototypes.json').read_text(encoding='utf-8'))
check('all previous prototype files unchanged',all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in previous.items()))
icons=ROOT/'prototypes/workdori-readable-light-v13/assets'
assets=json.loads((icons/'manifest.json').read_text(encoding='utf-8'))
check('additional pinned icons and license hashes match',all(hashlib.sha256((icons/p).read_bytes()).hexdigest()==v for p,v in assets['files'].items()))
result=dict(checks=checks,passed=sum(c['passed'] for c in checks),failed=sum(not c['passed'] for c in checks),
    date_ink_origins=origins,previous_prototype_files=len(previous),
    scope='Synthetic UI and file comparison only; no business DB, printer, EXE or physical DPI verification')
(OUT/'comparison-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
raise SystemExit(1 if result['failed'] else 0)
