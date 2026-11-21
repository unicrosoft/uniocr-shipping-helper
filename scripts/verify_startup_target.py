"""Synthetic startup-target UI and separate logon-process QA; never use Run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import winreg


ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--source',action='store_true')
    source.add_argument('--exe',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    if not output.is_relative_to(ROOT/'verification'):raise ValueError('Use a new verification folder in this checkout')
    output.mkdir(parents=True,exist_ok=False)
    if args.source:command=[sys.executable,str(ROOT/'src/uni_ocr/workdori_entry.py')]
    else:
        exe=args.exe.resolve()
        if not exe.is_relative_to(ROOT/'releases') or not exe.is_file():raise ValueError('Use a built EXE in releases')
        command=[str(exe)]
    summary={'source':args.source,'results':[],'business_database_used':False,'real_Run_key_written':False,
             'physical_reboot_tested':False,'frozen_expected':not args.source,'all_functional_runs_passed':False}
    if not args.source:
        with exe.open('rb') as f:summary['exe_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
    for scale in (1,2):
        case=output/f'scale-{scale}'
        env=dict(os.environ)
        for key in list(env):
            if key.upper().startswith(('PYTHON','_PYI','CONDA')) or key.upper() in ('VIRTUAL_ENV','QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH','QT_SCREEN_SCALE_FACTORS','QT_FONT_DPI','QT_AUTO_SCREEN_SCALE_FACTOR'):
                env.pop(key,None)
        for key in ('LOCALAPPDATA','APPDATA','TEMP','TMP'):
            p=output/'profiles'/str(scale)/key;p.mkdir(parents=True,exist_ok=True);env[key]=str(p)
        env['QT_QPA_PLATFORM']='windows';env['QT_SCALE_FACTOR']=str(scale)
        if not args.source:
            system_root=os.environ['SYSTEMROOT']
            env['PATH']=os.pathsep.join((str(Path(system_root)/'System32'),system_root))
        try:
            for phase in ('create','reopen'):
                if phase=='reopen' and not summary['results'][-1]['functional_passed']:
                    summary['results'].append({'scale':scale,'phase':phase,'status':'not_run','functional_passed':False});break
                log=output/f'{scale}-{phase}.log'
                invocation=command+['--verify-startup-target',str(case),'--startup-phase',phase]
                if phase=='reopen':invocation.append('--uniocr-startup')
                with log.open('wb') as stream:
                    process=subprocess.Popen(invocation,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
                    try:code=process.wait(timeout=120)
                    except subprocess.TimeoutExpired:
                        subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True,check=False)
                        process.wait(timeout=10);code=process.returncode
                path=case/(phase+'.json')
                report=json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
                text=log.read_text(encoding='utf-8',errors='replace')
                row={'scale':scale,'phase':phase,'status':'executed','exit_code':code,'report_present':bool(report),
                     'functional_passed':code==0 and report.get('passed',False) and report.get('frozen')==bool(not args.source),
                     'checks':len(report.get('checks',[])),'errors':report.get('errors',[]),
                     'geometry':report.get('geometry'),'native_messages':[line for line in text.splitlines() if 'Windows fatal exception:' in line or 'Windows exception:' in line]}
                summary['results'].append(row);print(json.dumps(row),flush=True)
        finally:
            keyfile=case/'probe-key.json'
            if keyfile.is_file():
                data=json.loads(keyfile.read_text(encoding='utf-8'));key=data['key'];leaf=key.rsplit('\\',1)[-1]
                if data.get('tag')!='workdori-startup-target-synthetic-v1' or key!='Software\\UniOCR\\Verification\\'+leaf or len(leaf)!=32 or any(c not in '0123456789abcdef' for c in leaf):
                    raise ValueError('Refuse cleanup outside the owned verification leaf')
                try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
                except FileNotFoundError:pass
    summary['all_functional_runs_passed']=len(summary['results'])==4 and all(r['functional_passed'] for r in summary['results'])
    summary['native_messages_observed']=any(r.get('native_messages') for r in summary['results'])
    (output/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return 0 if summary['all_functional_runs_passed'] else 1


if __name__=='__main__':raise SystemExit(main())
