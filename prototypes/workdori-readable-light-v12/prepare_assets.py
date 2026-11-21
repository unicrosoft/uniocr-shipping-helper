"""One-time official asset preparation. The review itself never accesses a network."""
from pathlib import Path
import urllib.request,json,zipfile,hashlib,tarfile,base64,io
HERE=Path(__file__).resolve().parent
OUT=HERE.parents[1]/'output/design/workdori-readable-light-v12-20261119'
def fetch(url):
    request=urllib.request.Request(url,headers={'User-Agent':'Workdori-UI-design-review/1.2'})
    with urllib.request.urlopen(request,timeout=60) as response:return response.read()
if __name__=='__main__':
    release=json.loads(fetch('https://api.github.com/repos/orioncactus/pretendard/releases/tags/v1.3.9'))
    print(json.dumps([(a['name'],a['size']) for a in release['assets']]))
    asset=next(a for a in release['assets'] if a['name']=='Pretendard-1.3.9.zip')
    archive=OUT/asset['name']
    if not archive.exists():archive.write_bytes(fetch(asset['browser_download_url']))
    expected=asset.get('digest')
    if expected:assert expected=='sha256:'+hashlib.sha256(archive.read_bytes()).hexdigest()
    assets=HERE/'assets';fonts=assets/'fonts';icons=assets/'lucide';licenses=assets/'licenses'
    for folder in (fonts,icons,licenses):folder.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for weight in ('Regular','SemiBold','Bold'):
            name=f'Pretendard-{weight}.ttf';(fonts/name).write_bytes(z.read('public/static/alternative/'+name))
    (licenses/'Pretendard-OFL-1.1.txt').write_bytes(fetch('https://raw.githubusercontent.com/orioncactus/pretendard/v1.3.9/LICENSE'))
    lucide_version='1.75.0'
    commit=json.loads(fetch('https://api.github.com/repos/lucide-icons/lucide/commits/'+lucide_version))['sha']
    raw='https://raw.githubusercontent.com/lucide-icons/lucide/'+commit+'/'
    (licenses/'Lucide-ISC-and-Feather-MIT.txt').write_bytes(fetch(raw+'LICENSE'))
    names=('house','truck','scan-line','package','receipt-text','calendar-days','database','settings','search','plus','save','x','trash-2','pencil','chevron-left','chevron-right','chevron-down','check','circle-help','info','triangle-alert','circle-check','clipboard-check','file-text','history','arrow-left','arrow-right','rotate-ccw','list-filter','eye')
    package=json.loads(fetch('https://registry.npmjs.org/lucide-static/'+lucide_version))
    data=fetch(package['dist']['tarball'])
    integrity=package['dist']['integrity'];assert integrity=='sha512-'+base64.b64encode(hashlib.sha512(data).digest()).decode('ascii')
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as tar:
        members={m.name:m for m in tar.getmembers() if m.isfile()}
        print('SVG samples:',[n for n in members if n.endswith('.svg')][:4])
        for name in names:
            member=members['package/icons/'+name+'.svg']
            (icons/(name+'.svg')).write_bytes(tar.extractfile(member).read())
    print('Lucide SVGs:',len(names))
    files={p.relative_to(assets).as_posix():{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for folder in (fonts,icons,licenses) for p in folder.iterdir() if p.is_file()}
    manifest={'pretendard':{'version':'1.3.9','release':'https://github.com/orioncactus/pretendard/releases/tag/v1.3.9','license':'SIL Open Font License 1.1','font_files_unmodified':True},'lucide':{'version':lucide_version,'commit':commit,'release':'https://github.com/lucide-icons/lucide/releases/tag/'+lucide_version,'package_tarball':package['dist']['tarball'],'package_integrity':integrity,'license':'ISC; Feather-derived icons include MIT notice','svg_files_unmodified':True},'files':files}
    (assets/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (assets/'THIRD-PARTY-NOTICES.txt').write_text('Workdori UI prototype v1.2 - third-party notices\n\nPretendard 1.3.9, Copyright (c) 2021 Kil Hyung-jin (orioncactus)\nReserved Font Name: Pretendard.\nSIL Open Font License 1.1; see licenses/Pretendard-OFL-1.1.txt\nhttps://github.com/orioncactus/pretendard/releases/tag/v1.3.9\nOriginal, unmodified Regular/SemiBold/Bold TTF files are bundled.\nNo system installation and no runtime font download.\n\nLucide Icons '+lucide_version+'\nISC license, with MIT notice for Feather-derived icons.\nSee licenses/Lucide-ISC-and-Feather-MIT.txt (full upstream license).\nhttps://github.com/lucide-icons/lucide/releases/tag/'+lucide_version+'\nOriginal SVG files are bundled. Color/stroke are set at rendering time.\nTwo checkbox/arrow variants only change stroke color for Qt styling.\nCommit '+commit+'\n\nAll original copyright, permission and disclaimer notices must remain\nwith redistributions. Fonts are not sold on their own. Font files have\nnot been renamed, converted, subsetted, or edited in this prototype.\nThe generated PDF embeds font subsets; its narrative is not font software.\n',encoding='utf-8')
    (OUT/'font-release.json').write_text(json.dumps({'version':'1.3.9','url':asset['browser_download_url'],'sha256':hashlib.sha256(archive.read_bytes()).hexdigest()},indent=2),encoding='utf-8')
