"""Isolated current-source reruns; keeps every attempt and baseline node intact."""
from pathlib import Path
import os,sys,json,subprocess,datetime,runpy,xml.etree.ElementTree as ET
import re,threading
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'.local/integration-qa'
OUT.mkdir(parents=True,exist_ok=True)
SCOPES={'movements','customer-ledger','annual-closing','monthly-closing','sales','pallets','native-regression','calculation','catalog','core','auxiliary','reference','reference-ui',*('module:'+name for name in ('runtime','calendar','journal','input','closing','proofs','common-backup','backups','dashboard','shipping-design'))}
def child(folder,selection):
    folder=Path(folder).resolve()
    if selection not in SCOPES or not folder.is_relative_to(OUT.resolve()):raise ValueError('Use an owned QA directory and documented scope')
    os.environ.update(LOCALAPPDATA=str(folder/'local'),APPDATA=str(folder/'roaming'),TEMP=str(folder/'temp'),TMP=str(folder/'temp'))
    (folder/'temp').mkdir(parents=True,exist_ok=True)
    # The native startup test owns a random Verification key, never Run.
    # Only a key named by this run's synthetic probe metadata can be written.
    registry=threading.local()
    def permitted_key(key):
        if not isinstance(key,str) or not re.fullmatch(r'Software\\UniOCR\\Verification\\[0-9a-f]{32}',key):return False
        return any(json.loads(p.read_text(encoding='utf-8')).get('key')==key for p in (folder/'tmp').rglob('probe-key.json'))
    assert not permitted_key(r'Software\Microsoft\Windows\CurrentVersion\Run')
    assert not permitted_key(r'Software\UniOCR\Verification\outside')
    def audit(event,args):
        if event.startswith(('winreg.CreateKey','winreg.SetValue','winreg.Delete')):
            import winreg
            key=getattr(registry,'key',None)
            if event.startswith(('winreg.CreateKey','winreg.DeleteKey')):
                if (int(args[0])&0xffffffff)==(int(winreg.HKEY_CURRENT_USER)&0xffffffff) and permitted_key(args[1]):return
            elif key is not None and permitted_key(key) and args[1]=='UniOCR':return
            raise PermissionError('Registry write outside this run\'s synthetic Verification key')
        if event=='socket.connect':raise PermissionError('Offline stability QA')
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(folder):raise PermissionError('Database outside stability QA')
    sys.addaudithook(audit)
    sys.path.insert(0,str(ROOT/'src/uni_ocr'))
    import _uni_desktop_library
    from uni_desktop.windows_startup import WindowsRunValue
    original_write=WindowsRunValue.write
    def scoped_write(self,value):
        if not permitted_key(self.key) or self.name!='UniOCR':raise PermissionError('Only this run\'s synthetic startup record is writable')
        registry.key=self.key
        try:return original_write(self,value)
        finally:registry.key=None
    WindowsRunValue.write=scoped_write
    class Progress:
        def pytest_runtest_logstart(self,nodeid,location):
            (folder/'running-test.txt').write_text(nodeid,encoding='utf-8')
            with (folder/'tests-started.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'nodeid':nodeid})+'\n')
    plugins=[Progress()]
    if os.environ.get('QA_HOTKEY_TRACE')=='1':
        import ctypes
        from uni_desktop.capture import GlobalCaptureHotkey
        active={'test':'collection'}
        def log_hotkey(data):
            with (folder/'hotkeys.jsonl').open('a',encoding='utf-8')as stream:stream.write(json.dumps(dict(data,test=active['test'],thread=threading.get_native_id()))+'\n')
        initialize_hotkey=GlobalCaptureHotkey.__init__
        def traced_hotkey(self,*args,**kwargs):
            ctypes.set_last_error(0);initialize_hotkey(self,*args,**kwargs)
            log_hotkey(dict(operation='register',id=self.id,registered=self.registered,error=ctypes.get_last_error(),key=self.spec.virtual_key,modifiers=self.spec.modifiers))
            unregister=self.user.UnregisterHotKey
            def traced_unregister(handle,identity):
                ctypes.set_last_error(0);result=unregister(handle,identity)
                log_hotkey(dict(operation='unregister',id=identity,result=bool(result),error=ctypes.get_last_error()))
                return result
            self.user.UnregisterHotKey=traced_unregister
        GlobalCaptureHotkey.__init__=traced_hotkey
        class Trace:
            def pytest_runtest_setup(self,item):active['test']=item.nodeid
        plugins.append(Trace())
    import pytest
    if selection=='native-regression':nodes=['src/uni_ocr/tests/'+name for name in ('test_native_qa_context.py','test_app.py','test_capture_clipboard.py','test_clipboard_qa_input.py','test_jl_clipboard_receipt.py','test_hotkey_settings.py')]
    elif selection=='pallets':nodes=['src/uni_ocr/tests/test_pallet_ui.py']
    elif selection=='movements':nodes=['src/uni_ocr/tests/test_kpp_movement_ui.py']
    elif selection=='monthly-closing':nodes=['modules/closing/tests/test_monthly_data.py','modules/closing/tests/test_monthly_ui.py']
    elif selection=='annual-closing':nodes=['modules/closing/tests/test_annual_data.py','modules/closing/tests/test_annual_ui.py']
    elif selection=='customer-ledger':nodes=['modules/closing/tests/test_customer_ledger_data.py','modules/closing/tests/test_customer_ledger_ui.py']
    elif selection=='sales':nodes=['src/uni_ocr/tests/test_sales_ui.py']
    elif selection=='calculation':nodes=['src/uni_ocr/tests/test_shipment_calculation_ui.py']
    elif selection=='catalog':nodes=['src/uni_ocr/tests/test_catalog.py']
    elif selection=='reference-ui':nodes=['src/uni_ocr/tests/test_reference_ui.py']
    elif selection=='reference':
        nodes=['src/uni_ocr/tests/'+name for name in ('test_shipping_store.py','test_shipping_query.py','test_jl_dispatch.py','test_jl_ui.py','test_jl_review.py','test_jl_review_ui.py','test_reference_ui.py','test_destination_dictionary.py','test_classification_review.py')]
    elif selection=='core':nodes=['src/uni_ocr/tests']
    elif selection.startswith('module:'):nodes=[str(ROOT/'modules'/selection.split(':')[1]/'tests')]
    elif selection=='auxiliary':nodes=[str(ROOT/'modules/runtime/tests/test_auxiliary_design.py')]
    else:raise ValueError('Unknown QA scope')
    config=ROOT/'modules'/selection.split(':')[1]/'pytest.ini' if selection.startswith('module:') else ROOT/'modules/runtime/pytest.ini'if selection=='auxiliary'else ROOT/'pytest.ini'
    args=['-c',str(config),*nodes,('-vv' if os.environ.get('QA_VERBOSE')=='1' else '-q'),'--basetemp='+str(folder/'tmp'),'--junitxml='+str(folder/'results.xml')]
    (folder/'pytest-args.json').write_text(json.dumps(args,ensure_ascii=False,indent=2),encoding='utf-8')
    raise SystemExit(pytest.main(args,plugins=plugins))
if '--help' in sys.argv:
    print('Usage: python scripts/qa_integration.py core | module:runtime | module:calendar | auxiliary')
    raise SystemExit(0)
if len(sys.argv)>1 and sys.argv[1]=='--child':child(sys.argv[2],sys.argv[3])
else:
    selection=sys.argv[1] if len(sys.argv)>1 else 'core'
    if selection not in SCOPES:raise ValueError('Choose a documented QA scope')
    folder=OUT/('run-'+datetime.datetime.now().strftime('%H%M%S-%f')+'-'+uuid4().hex[:8]);folder.mkdir()
    source=runpy.run_path(str(ROOT/'scripts/module_manifest.py'))['manifest'](ROOT)
    (folder/'source-before.json').write_text(json.dumps(source,indent=2),encoding='utf-8')
    from native_qa_context import execution_context,diagnostic_logs
    (folder/'execution-context.json').write_text(json.dumps(execution_context(),indent=2),encoding='utf-8')
    env=dict(os.environ,QT_QPA_PLATFORM=os.environ.get('QA_PLATFORM','windows'if os.name=='nt'else'offscreen'),QT_SCALE_FACTOR='1',PYTHONUTF8='1')
    if env['QT_QPA_PLATFORM']not in ('windows','offscreen'):raise ValueError('Choose Windows or offscreen QA')
    print(str(folder),flush=True)
    from contextlib import nullcontext
    from qa_native_lock import exclusive_native_run,NativeVerificationBusy
    not_run=None
    try:
        with exclusive_native_run() if env['QT_QPA_PLATFORM']=='windows' else nullcontext():
            with (folder/'process.log').open('w',encoding='utf-8') as log:
                p=subprocess.Popen([sys.executable,str(__file__),'--child',str(folder),selection],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
                code=p.wait()
    except NativeVerificationBusy:
        code=2;not_run='another native GUI verification is already running'
    result={'selection':selection,'platform':env['QT_QPA_PLATFORM'],'exit_code':code,'real_business_data_used':False,
            'source_unchanged':source==runpy.run_path(str(ROOT/'scripts/module_manifest.py'))['manifest'](ROOT),'not_run_reason':not_run}
    result['native_diagnostics']=diagnostic_logs(folder,fixture_dirs=('tmp',))
    if (folder/'results.xml').is_file():
        s=ET.parse(folder/'results.xml').getroot().find('testsuite');result.update({k:int(s.get(k,0)) for k in ('tests','failures','errors','skipped')})
    (folder/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result),flush=True)
    raise SystemExit(0 if code==0 else 1)
