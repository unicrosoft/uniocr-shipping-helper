"""Scoped Windows restore checks in workspace or fresh local TEMP, no user DBs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]


def child(root,report):
    root=Path(root).resolve();report=Path(report).resolve()
    if not report.is_relative_to(ROOT/'.local/restore-access-db12')or list(root.iterdir())!=[root/'owned-diagnostic.json']:raise ValueError('Diagnostics require a fresh empty owned root')
    marker=json.loads((root/'owned-diagnostic.json').read_text(encoding='utf-8'))
    if marker!={'purpose':'restore-access-db12','report':str(report)}:raise ValueError('Use a newly owned diagnostic root')
    os.environ.update(LOCALAPPDATA=str(root/'local'),APPDATA=str(root/'roaming'),TEMP=str(root/'temp'),TMP=str(root/'temp'),QT_QPA_PLATFORM='windows',QT_SCALE_FACTOR='1')
    (root/'temp').mkdir();sys.path.insert(0,str(ROOT/'src/uni_ocr'))
    from module_verification import install_test_guard
    install_test_guard(root)
    from qa_native_lock import exclusive_native_run
    import pytest
    args=['-c',str(ROOT/'modules/common-backup/pytest.ini'),str(ROOT/'modules/common-backup/tests/test_restore_access.py'),'-k','real_directory_lock_restore_rollback_and_fresh_restart or secondary_target_denial','-q','--tb=short','--basetemp='+str(root/'tmp'),'--junitxml='+str(report/'results.xml')]
    (report/'args.json').write_text(json.dumps(args,indent=2),encoding='utf-8')
    with exclusive_native_run():return pytest.main(args)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--location',choices=('workspace','temp'),default='workspace');p.add_argument('--child',nargs=2);args=p.parse_args()
    if args.child:return child(*args.child)
    out=ROOT/'.local/restore-access-db12'/('run-'+args.location+'-'+uuid4().hex[:12]);out.mkdir(parents=True)
    if args.location=='workspace':root=out/'owned';root.mkdir()
    else:root=Path(tempfile.mkdtemp(prefix='workdori-restore-db12-'))
    (root/'owned-diagnostic.json').write_text(json.dumps(dict(purpose='restore-access-db12',report=str(out.resolve())),indent=2),encoding='utf-8')
    from module_manifest import manifest
    before=manifest(ROOT);(out/'source-before.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
    from native_qa_context import execution_context,diagnostic_logs
    (out/'execution-context.json').write_text(json.dumps(execution_context(),indent=2),encoding='utf-8')
    env=dict(os.environ,PYTHONUTF8='1');env.pop('PYTEST_ADDOPTS',None)
    with(out/'process.log').open('w',encoding='utf-8')as f:
        try:r=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--child',str(root),str(out)],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=180);code=r.returncode
        except subprocess.TimeoutExpired:code='timeout'
    result=dict(location=args.location,root=str(root),exit_code=code,source_unchanged=before==manifest(ROOT),synthetic_only=True,business_data_used=False,logs_preserved=True,not_clean_pc=True,native_diagnostics=diagnostic_logs(root))
    if (out/'results.xml').exists():
        s=ET.parse(out/'results.xml').getroot().find('testsuite');result.update({k:int(s.attrib.get(k,0))for k in ('tests','failures','errors','skipped')})
    result['passed']=code==0 and result['source_unchanged']and result.get('tests')==8 and result['failures']==result['errors']==result['skipped']==0
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=True),flush=True)
    return 0 if result['passed']else 1


if __name__=='__main__':raise SystemExit(main())
