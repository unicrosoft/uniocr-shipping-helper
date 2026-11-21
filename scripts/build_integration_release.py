"""Existing PyInstaller menu recipe, without changing PowerShell execution policy."""
from pathlib import Path
import sys,os,json,subprocess,datetime,hashlib,shutil
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'.local/integration-qa'
OUT.mkdir(parents=True,exist_ok=True)
import re,ast
if '--help' in sys.argv:
    print('Usage: python scripts/build_integration_release.py [NEW-RELEASE-NAME]')
    raise SystemExit(0)
launcher=ast.parse((ROOT/'src/uni_ocr/module_launcher.py').read_text(encoding='utf-8'))
version=next(ast.literal_eval(n.value)for n in launcher.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='MODULE_VERSION'for t in n.targets))
if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version):raise ValueError('Invalid module version')
name=sys.argv[1]if len(sys.argv)>1 else 'Workdori-'+version+'-integration-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',name):raise ValueError('Choose a simple new release name')
release=ROOT/'releases'/name;app=ROOT/'src/uni_ocr'
if release.exists():raise ValueError('Never overwrite a release')
folder=OUT/('build-'+datetime.datetime.now().strftime('%H%M%S'));folder.mkdir();(folder/'temp').mkdir()
release.mkdir();env=dict(os.environ,TEMP=str(folder/'temp'),TMP=str(folder/'temp'),PYINSTALLER_CONFIG_DIR=str(folder/'config'),UNI_MODULE_BUILD='menu',PYTHONUTF8='1')
subprocess.run([sys.executable,str(ROOT/'scripts/check_environment.py'),str(folder/'environment.json')],env=env,cwd=ROOT,check=True)
subprocess.run([sys.executable,str(ROOT/'scripts/module_manifest.py'),str(release/'source.json')],env=env,cwd=ROOT,check=True)
work=folder/'work';assert work.resolve().is_relative_to(OUT.resolve())and not work.exists()
command=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--distpath',str(release),'--workpath',str(work),str(app/'Modules.spec')]
(folder/'command.json').write_text(json.dumps(command,indent=2),encoding='utf-8')
with(folder/'build.log').open('w',encoding='utf-8')as log:
    p=subprocess.run(command,env=env,cwd=app,stdout=log,stderr=subprocess.STDOUT)
if p.returncode:raise SystemExit(p.returncode)
target=release/('업무돌이-'+version+'.exe');(release/'Workdori.exe').rename(target)
shutil.copy2(app/'LICENSE.txt',release/'LICENSE.txt');shutil.copy2(folder/'environment.json',release/'environment.json')
shutil.copytree(ROOT/'licenses/third-party',release/'licenses');shutil.copy2(ROOT/'docs/WORKDORI-MODULES-GUIDE.txt',release/'사용안내.txt')
data=dict(artifacts=[dict(mode='menu',file=target.name,sha256=hashlib.sha256(target.read_bytes()).hexdigest(),verified=False)],build_run=str(folder.relative_to(ROOT)),verified=False,recipe='scripts/build-modules.ps1 menu recipe via direct Python/PyInstaller; Windows execution policy unchanged')
(release/'build.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');print(str(target),flush=True)
