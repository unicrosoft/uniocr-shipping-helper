"""Build an offline library bundle from reviewed code, existing wheels and models only."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT/'libraries/uniocr'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def normalized(value):
    return value.lower().replace('_','-').replace('.','-')


def copy_source(origin, target):
    target.mkdir(parents=True,exist_ok=False)
    for name in ('README.md','LICENSE','pyproject.toml','requirements-runtime-lock.txt','requirements-test-lock.txt'):
        shutil.copy2(origin/name,target/name)
    for part in ('src','tests'):
        for path in (origin/part).rglob('*.py'):
            if '__pycache__' in path.parts:continue
            destination=target/path.relative_to(origin)
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,destination)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination',required=True)
    parser.add_argument('--wheelhouse',default=str(ROOT/'.local/wheels'))
    args=parser.parse_args()
    target=Path(args.destination).resolve()
    if not target.is_relative_to((ROOT/'releases').resolve()) or target.exists():
        raise ValueError('Use a new release subdirectory; existing outputs are preserved.')
    version=tomllib.loads((LIBRARY/'pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    locked={}
    for filename in ('requirements-runtime-lock.txt','requirements-test-lock.txt'):
        for line in (LIBRARY/filename).read_text().splitlines():
            if not line.strip():continue
            name,wanted=line.split('==')
            if metadata.version(name)!=wanted:raise ValueError('Dependency version mismatch: '+name)
            locked[normalized(name)]=(name,wanted)
    wheelhouse=Path(args.wheelhouse).resolve()
    wheels=[]
    for normalized_name,(name,wanted) in locked.items():
        matches=[p for p in wheelhouse.glob('*.whl') if normalized(p.name.split('-')[0])==normalized_name and p.name.split('-')[1]==wanted]
        if len(matches)!=1:raise ValueError('Supply one existing offline wheel for '+name)
        wheels.append(matches[0])
    models=ROOT/'src/uni_ocr/models'
    manifest=json.loads((models/'manifest.json').read_text(encoding='utf-8'))
    expected={'ch_PP-OCRv5_det_mobile.onnx','korean_PP-OCRv5_rec_mobile.onnx'}
    if set(manifest)!=expected or any(sha(models/name)!=manifest[name]['sha256'] for name in expected):
        raise ValueError('Existing model verification failed; no download fallback.')
    stage=ROOT/'.local/library-builds'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    stage.mkdir(parents=True,exist_ok=False)
    source=stage/'source'
    copy_source(LIBRARY,source)
    output=stage/'wheels'
    temporary=stage/'tmp';temporary.mkdir()
    environment={**os.environ,'TEMP':str(temporary),'TMP':str(temporary)}
    subprocess.run([sys.executable,'-m','pip','wheel','--disable-pip-version-check','--no-index',
                    '--no-cache-dir','--no-deps','--no-build-isolation','--wheel-dir',str(output),str(source)],
                   env=environment,check=True)
    built=list(output.glob('*.whl'))
    if len(built)!=1:raise ValueError('Expected one code wheel.')
    target.mkdir()
    copy_source(source,target/'source')
    shutil.copytree(models,target/'models')
    (target/'wheelhouse').mkdir()
    for path in wheels+[built[0]]:shutil.copy2(path,target/'wheelhouse'/path.name)
    shutil.copy2(built[0],target/built[0].name)
    for name in ('README.md','LICENSE','requirements-runtime-lock.txt','requirements-test-lock.txt'):
        shutil.copy2(LIBRARY/name,target/name)
    notices=ROOT/'src/uni_ocr/THIRD_PARTY'
    (target/'licenses').mkdir()
    for path in notices.iterdir():
        if path.is_dir() and (normalized(path.name) in locked or path.name=='Python'):
            shutil.copytree(path,target/'licenses'/path.name)
    shutil.copy2(notices/'MODEL-NOTICE.txt',target/'licenses/MODEL-NOTICE.txt')
    record={'version':version,'engine_changed':False,'models_changed':False,'gui_dependency':False,
            'models':{name:sha(models/name) for name in expected},
            'files':{p.relative_to(target).as_posix():sha(p) for p in target.rglob('*') if p.is_file()}}
    (target/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'bundle':str(target),'version':version,'dependency_wheels':len(wheels),'models':2},ensure_ascii=True))


if __name__=='__main__':main()
