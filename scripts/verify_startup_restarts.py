"""Sequential cold-process restarts using only tagged synthetic QA databases."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--release',type=Path)
    mode.add_argument('--source',action='store_true')
    parser.add_argument('--seed',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--runs',type=int,default=10)
    parser.add_argument('--scales',type=int,nargs='+',choices=(1,2),default=[1,2])
    args=parser.parse_args()
    seed=args.seed.resolve();output=args.output.resolve()
    if not seed.is_relative_to(ROOT/'verification') or not output.is_relative_to(ROOT/'verification'):
        raise ValueError('Use synthetic folders under this checkout verification directory')
    original=read(seed/'create.json')
    if original.get('tag')!='work-journal-synthetic-qa-v1' or not original.get('passed') or original.get('business_database_used'):
        raise ValueError('A successful tagged synthetic seed is required')
    if args.runs<1 or len(set(args.scales))!=len(args.scales):raise ValueError('Use positive runs and distinct scales')
    if output.exists():raise ValueError('Use a new output directory')
    if args.source:
        command=[sys.executable,str(ROOT/'src/uni_ocr/workdori_entry.py')]
        executable_hash=None
    else:
        release=args.release.resolve()
        if not release.is_relative_to(ROOT/'releases'):raise ValueError('Use a release from this checkout')
        artifacts=read(release/'build.json')['artifacts']
        candidates=[a for a in artifacts if a['mode']=='menu']
        if len(candidates)!=1:raise ValueError('One integrated EXE is required')
        artifact=candidates[0]
        if Path(artifact['file']).name!=artifact['file']:raise ValueError('Invalid EXE name')
        exe=release/artifact['file'];executable_hash=digest(exe)
        if executable_hash.upper()!=artifact['sha256'].upper():raise ValueError('EXE hash mismatch')
        command=[str(exe)]
    output.mkdir(parents=True)
    sys.path.insert(0,str(ROOT/'src/uni_ocr'))
    from core import install_offline_guard
    install_offline_guard()
    def audit(event,values):
        if event!='sqlite3.connect' or str(values[0])==':memory:':return
        value=str(values[0])
        if value.startswith('file:'):
            from urllib.parse import urlsplit,unquote
            value=unquote(urlsplit(value).path).lstrip('/')
        if not Path(value).resolve().is_relative_to(output):raise PermissionError('DB outside synthetic output')
    sys.addaudithook(audit)
    from daily_backup import DailyBackups
    result={'passed':False,'source':args.source,'exe_sha256':executable_hash,'runs_per_scale':args.runs,
            'scales':args.scales,'business_database_used':False,'results':[],'failure':None}
    for scale in args.scales:
        case=output/f'scale-{scale}'
        case.mkdir()
        # Copy just the tagged seed inputs, never user paths or an old report.
        for name in ('create.json','shipping.sqlite3','notebook.sqlite3','settings.ini'):
            if (seed/name).is_file():shutil.copy2(seed/name,case/name)
        ini=case/'settings.ini'
        DailyBackups(case/'shipping.sqlite3',case/'일일 백업').daily(
            ini.read_bytes() if ini.exists() else b'',settings_present=ini.exists())
        before={name:digest(case/name) for name in ('shipping.sqlite3','notebook.sqlite3')}
        history=case/'runs';history.mkdir()
        for index in range(1,args.runs+1):
            report_path=case/'reopen.json'
            if report_path.exists():report_path.unlink()  # This script owns the new synthetic folder.
            env=os.environ.copy()
            for key in ('PYTHONHOME','PYTHONPATH','QT_QPA_PLATFORM'):env.pop(key,None)
            env['QT_SCALE_FACTOR']=str(scale)
            if not args.source:env['PATH']=os.pathsep.join((str(Path(env['SYSTEMROOT'])/'System32'),env['SYSTEMROOT']))
            start=time.monotonic()
            process=subprocess.Popen(command+['--verify-journal',str(case),'--journal-phase','reopen'],
                env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            timed_out=False
            try:stdout,_=process.communicate(timeout=120)
            except subprocess.TimeoutExpired:
                timed_out=True;process.kill();stdout,_=process.communicate()
            log=history/str(index);log.mkdir()
            (log/'output.log').write_bytes(stdout)
            for name in ('reopen.json','reopen-native.log','reopen-progress.json','reopen-past-records.png'):
                if (case/name).exists():shutil.copy2(case/name,log/name)
            report=read(report_path) if report_path.exists() else {}
            unchanged=all(digest(case/name)==value for name,value in before.items())
            row={'scale':scale,'run':index,'exit_code':process.returncode,'seconds':round(time.monotonic()-start,3),
                 'timed_out':timed_out,'report_present':bool(report),'database_bytes_unchanged':unchanged,
                 'passed':process.returncode==0 and report.get('passed',False) and unchanged
                    and report.get('frozen')==bool(not args.source) and not report.get('business_database_used',True)}
            result['results'].append(row);print(json.dumps(row),flush=True)
            if not row['passed']:
                result['failure']=row
                (output/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf8')
                return 1
    result['passed']=True
    (output/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    return 0


if __name__=='__main__':raise SystemExit(main())
