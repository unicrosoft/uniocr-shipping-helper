"""Read-only user-preference and preserved-release fingerprints for RC QA."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import winreg

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/uni_ocr'))
from hotkey_settings import HotkeySettings


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def snapshot():
    settings=HotkeySettings().path
    try:settings_record={'exists':True,'sha256':digest(settings)}
    except FileNotFoundError:settings_record={'exists':False,'sha256':None}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run',0,winreg.KEY_QUERY_VALUE) as key:
            value,kind=winreg.QueryValueEx(key,'UniOCR')
        encoded=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=True).encode()
        run={'exists':True,'kind':kind,'sha256':hashlib.sha256(encoded).hexdigest()}
    except FileNotFoundError:run={'exists':False}
    baseline=json.loads((ROOT/'docs/source-1.22-manifest.json').read_text(encoding='utf-8'))
    current={name:digest(ROOT/'src/uni_ocr'/name) for name in baseline['files']}
    old_releases={}
    for name in ['UniOCR-1.18-relocated','UniOCR-1.19-P1','UniOCR-1.20-P2','UniOCR-1.21-Region-Compare','UniOCR-1.22-Difference']:
        folder=ROOT/'releases'/name
        records={}
        for line in (folder/'SHA256SUMS.txt').read_text().splitlines():
            expected,file=line.split('  ',1)
            actual=digest(folder/file)
            if actual!=expected:raise ValueError('Previous release checksum mismatch: '+name+'/'+file)
            records[file]=actual
        old_releases[name]=records
    return {'settings':settings_record,
            'production_run':run,'source_hashes':current,'old_releases':old_releases}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--before',type=Path)
    args=parser.parse_args()
    output=args.output.resolve()
    if not output.is_relative_to(ROOT/'verification'):raise ValueError('Use verification/ for local audit output.')
    if output.exists():raise FileExistsError('Preserve the existing audit; choose a new output.')
    result=snapshot()
    if args.before:
        before=json.loads(args.before.read_text(encoding='utf-8'))
        result['settings_unchanged']=before['settings']==result['settings']
        result['production_run_unchanged']=before['production_run']==result['production_run']
        result['old_releases_unchanged']=before['old_releases']==result['old_releases']
        result['changed_source_files']=[name for name,h in before['source_hashes'].items() if h!=result['source_hashes'][name]]
        result['passed']=all(result[k] for k in ['settings_unchanged','production_run_unchanged','old_releases_unchanged']) and set(result['changed_source_files'])=={'app.py','README.txt'}
    else:
        baseline=json.loads((ROOT/'docs/source-1.22-manifest.json').read_text(encoding='utf-8'))
        result['passed']=all(h==baseline['files'][name]['sha256'] for name,h in result['source_hashes'].items())
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':result['passed'],'source_files':len(result['source_hashes']),
                      'old_releases':len(result['old_releases']),'settings_content_recorded':False}))
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
