"""QA classification must preserve failures/codes and avoid reporting clean diagnostics."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
from native_qa_context import diagnostic_logs, execution_context


def test_diagnostics_keeps_all_native_codes_locations_and_no_document_text(tmp_path):
    (tmp_path/'native.log').write_text('Windows fatal exception: code 0x8001010D\n'
        'secret OCR contents must not be copied\nWindows fatal exception: access violation\n', encoding='utf-8')
    child=tmp_path/'child';child.mkdir()
    (child/'native.log').write_text('Windows fatal exception: code 0x80010108\n', encoding='utf-8')
    result=diagnostic_logs(tmp_path)
    assert result['exception_codes']==['0x80010108','0x8001010d']
    assert len(result['observations'])==3
    assert any(row['access_violation'] for row in result['observations'])
    assert all(set(row)=={'file','line','codes','access_violation'} for row in result['observations'])
    assert 'secret' not in str(result)


def test_no_messages_does_not_claim_complete_exception_coverage(tmp_path):
    result=diagnostic_logs(tmp_path)
    assert result['exception_codes']==[] and result['observations']==[]
    assert 'no claim of complete' in result['coverage']
    assert result['functional_pass_is_separate']


def test_injected_fixture_codes_are_preserved_separately_from_actual_process_log(tmp_path):
    fixture=tmp_path/'tmp';fixture.mkdir()
    (fixture/'native.log').write_text('Windows fatal exception: code 0x80010108\n',encoding='utf-8')
    (tmp_path/'process.log').write_text('Windows fatal exception: code 0x8001010d\n',encoding='utf-8')
    result=diagnostic_logs(tmp_path,fixture_dirs=('tmp',))
    assert result['exception_codes']==['0x8001010d']
    assert len(result['test_fixture_observations'])==1
    assert result['test_fixture_observations'][0]['codes']==['0x80010108']
    assert result['fixture_scope']==['tmp']


def test_execution_metadata_never_copies_token_user_identity(monkeypatch):
    monkeypatch.setattr(sys,'platform','win32')
    result=execution_context(lambda:dict(app_container=1,elevated=0,integrity_rid=4096,username='secret',sid='secret'))
    assert result['security']==dict(app_container=1,elevated=0,integrity_rid=4096)
    assert 'secret' not in str(result)


def test_failed_security_query_is_unknown_and_keeps_error_type(monkeypatch):
    monkeypatch.setattr(sys,'platform','win32')
    def denied():raise PermissionError('private path')
    result=execution_context(denied)
    assert result['security']==dict(status='unavailable',error_type='PermissionError')
    assert 'private' not in str(result)
