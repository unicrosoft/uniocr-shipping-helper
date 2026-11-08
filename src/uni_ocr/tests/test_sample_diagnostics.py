import json,os,subprocess,sys
from pathlib import Path
import pytest
import qa_crash_diagnostics as diagnostic


def test_stage_contains_only_enumerated_metadata_and_keeps_prior_logs(tmp_path):
    with diagnostic.SampleDiagnostics(tmp_path) as trace:
        trace.checkpoint('before_ocr',7,23);first=trace.stage_path
        assert json.loads(first.read_text())=={'stage':'before_ocr','case':7,'checks':23}
        assert trace.metadata()['captures_document_text'] is False
        trace.checkpoint('finished',0,24)
    before=first.read_bytes()
    with diagnostic.SampleDiagnostics(tmp_path) as trace:
        trace.checkpoint('before_ocr',1,0)
        assert trace.stage_path!=first and first.read_bytes()==before
    assert not list(tmp_path.glob('*.pending'))


@pytest.mark.parametrize('values',[('private OCR contents',1,0),('before_ocr','private text',0),('after_ocr',1,-1)])
def test_arbitrary_text_or_invalid_counters_cannot_be_logged(tmp_path,values):
    with diagnostic.SampleDiagnostics(tmp_path) as trace:
        with pytest.raises(ValueError):trace.checkpoint(*values)
        assert trace.stage_path.read_text()==''


def test_existing_fault_handler_is_not_replaced_or_disabled(tmp_path,monkeypatch):
    calls=[]
    monkeypatch.setattr(diagnostic.faulthandler,'is_enabled',lambda:True)
    monkeypatch.setattr(diagnostic.faulthandler,'enable',lambda **kw:calls.append('enable'))
    monkeypatch.setattr(diagnostic.faulthandler,'disable',lambda:calls.append('disable'))
    with diagnostic.SampleDiagnostics(tmp_path) as trace:
        assert trace.metadata()['stack_log'] is None
        trace.checkpoint('before_ocr',1,0)
    assert not calls and not list(tmp_path.glob('*.log'))


def test_stage_creation_failure_releases_owned_handler_and_descriptor(tmp_path,monkeypatch):
    calls=[];original=diagnostic.tempfile.mkstemp
    monkeypatch.setattr(diagnostic.faulthandler,'is_enabled',lambda:False)
    monkeypatch.setattr(diagnostic.faulthandler,'enable',lambda **kw:calls.append('enable'))
    monkeypatch.setattr(diagnostic.faulthandler,'disable',lambda:calls.append('disable'))
    def create(**kw):
        if kw['suffix']=='.json':raise OSError('synthetic failure')
        return original(**kw)
    monkeypatch.setattr(diagnostic.tempfile,'mkstemp',create)
    trace=diagnostic.SampleDiagnostics(tmp_path)
    with pytest.raises(OSError):trace.__enter__()
    assert trace.fd is None and calls==['enable','disable']


def test_native_failure_leaves_stack_locations_and_last_safe_stage(tmp_path):
    script=tmp_path/'native_fault.py'
    script.write_text('''import sys,ctypes,faulthandler
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from qa_crash_diagnostics import SampleDiagnostics
if sys.platform=="win32":ctypes.windll.kernel32.SetErrorMode(0x0002)
faulthandler.disable()
private_document_text="SECRET_DOCUMENT_SENTINEL_DO_NOT_LOG"
with SampleDiagnostics(Path(sys.argv[2])) as trace:
 trace.checkpoint("before_ocr",2,5)
 faulthandler._sigsegv()
''',encoding='utf-8')
    result=subprocess.run([sys.executable,str(script),str(Path(diagnostic.__file__).parent),str(tmp_path)],
                          capture_output=True,timeout=30,env={**os.environ,'PYTHONFAULTHANDLER':''})
    assert result.returncode!=0
    traces=list(tmp_path.glob('ocr-fault-*.log'));assert len(traces)==1
    text=traces[0].read_text(encoding='utf-8',errors='replace')
    assert 'native_fault.py' in text and 'SECRET_DOCUMENT_SENTINEL_DO_NOT_LOG' not in text
    assert json.loads(next(tmp_path.glob('ocr-stage-*.json')).read_text())=={'stage':'before_ocr','case':2,'checks':5}
