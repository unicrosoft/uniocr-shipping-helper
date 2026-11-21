"""Prepare two more icons from the already pinned official Lucide distribution."""
from pathlib import Path
import json,urllib.request,hashlib,base64,io,tarfile,shutil
HERE=Path(__file__).resolve().parent
old=HERE.parent/'workdori-readable-light-v12/assets'
meta=json.loads((old/'manifest.json').read_text(encoding='utf-8'))['lucide']
url=meta['package_tarball']
assert url.startswith('https://registry.npmjs.org/lucide-static/')
request=urllib.request.Request(url,headers={'User-Agent':'Workdori-UI-review/1.3'})
with urllib.request.urlopen(request,timeout=45) as response:data=response.read()
assert meta['package_integrity']=='sha512-'+base64.b64encode(hashlib.sha512(data).digest()).decode('ascii')
with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
    for name in ('printer','ellipsis'):
        content=archive.extractfile('package/icons/'+name+'.svg').read()
        (HERE/'assets/icons'/f'{name}.svg').write_bytes(content)
shutil.copyfile(old/'licenses/Lucide-ISC-and-Feather-MIT.txt',HERE/'assets/LICENSE-Lucide.txt')
files={p.relative_to(HERE/'assets').as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (HERE/'assets').rglob('*') if p.is_file()}
(HERE/'assets/manifest.json').write_text(json.dumps({'version':meta['version'],'commit':meta['commit'],'official_tarball':url,'integrity':meta['package_integrity'],'files':files},indent=2),encoding='utf-8')
(HERE/'resources.qrc').write_text('<RCC><qresource prefix="/workdori-v13">'+''.join(f'<file alias="{name}">assets/{name}</file>' for name in files)+'</qresource></RCC>',encoding='utf-8')
print('Prepared printer and ellipsis from Lucide '+meta['version'])
