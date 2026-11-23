"""Sequential real source/frozen probes, fresh profiles and explicit QA DBs only."""
from pathlib import Path
import sys,os,json,datetime,subprocess,hashlib
from qa_native_lock import exclusive_native_run
from native_qa_context import execution_context,diagnostic_logs
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'.local/integration-qa'
OUT.mkdir(parents=True,exist_ok=True)
if len(sys.argv)<2 or '--help' in sys.argv:
    print('Usage: python scripts/verify_integration_exe.py source | releases/NEW/EXE.exe [workspace jl request destination proof-queue journal calendar backup closing module]')
    raise SystemExit(0)
binary=sys.argv[1];selected=sys.argv[2:]or['workspace','jl','request','destination','proof-queue','journal','calendar','backup','closing','module','reference']
if binary=='source':command_base=[sys.executable,str(ROOT/'src/uni_ocr/workdori_entry.py')]
else:
    exe=(ROOT/binary).resolve()
    if not exe.is_relative_to(ROOT/'releases')or not exe.is_file():raise ValueError('Choose an existing release executable')
    command_base=[str(exe)]
plan={
    'movements':('--verify-kpp-movements','--review-phase',('create','reopen'),None),
    'customer-ledger':('--verify-customer-ledger','--review-phase',('create','reopen'),None),
    'annual-closing':('--verify-annual-closing','--review-phase',('create','reopen'),None),
    'monthly-closing':('--verify-monthly-closing','--review-phase',('create','reopen'),None),
    'sales':('--verify-sales','--review-phase',('create','reopen'),None),
    'review':('--verify-review-workspace','--review-phase',('create','reopen'),None),
    'pallets':('--verify-pallets','--review-phase',('create','reopen'),None),
    'calculation':('--verify-calculation','--review-phase',('create','reopen'),None),
    'catalog':('--verify-catalog','--review-phase',('create','reopen'),None),
    'reference':('--verify-reference','--review-phase',('create','reopen'),None),
    'workspace':('--verify-workspace',None,('run',),'result.json'),
    'module':('--verify-module',None,('run',),'result.json'),
    'jl':('--verify-jl-review',None,('run',),'result.json'),
    'proof-queue':('--verify-proof-queue',None,('run',),'result.json'),
    'request':('--verify-request-items',None,('run',),'result.json'),
    'destination':('--verify-destination-picker','--review-phase',('create','reopen'),None),
    'journal':('--verify-journal','--journal-phase',('create','reopen'),None),
    'calendar':('--verify-work-calendar','--calendar-phase',('create','reopen'),None),
    'backup':('--verify-common-backup','--backup-phase',('create','reopen','returned'),None),
    'closing':('--verify-closing','--closing-phase',('create','reopen'),None),
}
if any(name not in plan for name in selected):raise ValueError('Choose a documented integration scope')
folder=OUT/(('source'if binary=='source'else'exe')+'-flows-'+datetime.datetime.now().strftime('%H%M%S'));folder.mkdir()
(folder/'execution-context.json').write_text(json.dumps(execution_context(),indent=2),encoding='utf-8')
rows=[]
with exclusive_native_run():
    for name in selected:
        flag,phase_flag,phases,report_name=plan[name];group=folder/name;group.mkdir();(group/'temp').mkdir()
        target=group/'probe'
        scale=os.environ.get('QA_QT_SCALE','1')
        if scale not in ('1','2'):raise ValueError('Choose Qt scale 1 or 2')
        env=dict(os.environ,QT_QPA_PLATFORM='windows',QT_SCALE_FACTOR=scale,PYTHONUTF8='1',LOCALAPPDATA=str(group/'local'),APPDATA=str(group/'roaming'),TEMP=str(group/'temp'),TMP=str(group/'temp'))
        if binary!='source':
            env['PATH']=os.environ['SystemRoot']+'\\System32;'+os.environ['SystemRoot']
            for key in ('PYTHONPATH','PYTHONHOME'):env.pop(key,None)
        for phase in phases:
            command=[*command_base,flag,str(target)]
            if phase_flag:command.extend([phase_flag,phase])
            (group/(phase+'-launch.json')).write_text(json.dumps(dict(command=command,explicit_profile=True,real_business_data_used=False,path_excludes_python=binary!='source'),ensure_ascii=False,indent=2),encoding='utf-8')
            print('START '+name+' '+phase+' '+str(group),flush=True)
            with(group/(phase+'-process.log')).open('w',encoding='utf-8')as log:
                p=subprocess.Popen(command,env=env,cwd=group,stdout=log,stderr=subprocess.STDOUT)
                try:code=p.wait(timeout=360)
                except subprocess.TimeoutExpired:p.terminate();p.wait(timeout=15);code='timeout'
            filename=('result.json'if phase=='create'else'reopen-result.json')if name in ('destination','review')else(report_name or phase+'.json')
            path=target/filename;r=json.loads(path.read_text(encoding='utf-8'))if path.is_file()else{}
            row=dict(name=name,phase=phase,exit_code=code,passed=code==0 and bool(r.get('passed')),checks=len(r.get('checks',[])),errors=r.get('errors',[]),frozen=r.get('frozen'),report=str(path.relative_to(ROOT)),screenshots=sorted(p.name for p in target.glob('*.png')))
            row['native_diagnostics']=diagnostic_logs(group)
            rows.append(row);(folder/'result.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(row,ensure_ascii=False),flush=True)
            if not row['passed']:raise SystemExit(1)
print(str(folder),flush=True)
