import pytest
from pathlib import Path


def pytest_addoption(parser):
    parser.addoption('--trace-file-denials',action='store_true',default=False,help='Record scoped synthetic rename/replace errors without retrying')


@pytest.fixture(autouse=True)
def optional_file_denial_trace(request,tmp_path,monkeypatch):
    if not request.config.getoption('--trace-file-denials'):yield;return
    import os,json,traceback
    root=tmp_path.resolve();errors=[];counts={}
    def observe(operation,original):
        def call(source,target,*args,**kwargs):
            counts[operation]=counts.get(operation,0)+1
            try:return original(source,target,*args,**kwargs)
            except OSError as exc:
                try:
                    a,b=Path(source).resolve(),Path(target).resolve()
                    if a.is_relative_to(root) and b.is_relative_to(root):
                        def attributes(p):
                            try:
                                s=p.stat();return dict(size=s.st_size,windows_attributes=getattr(s,'st_file_attributes',None))
                            except OSError as e:return dict(error=type(e).__name__,winerror=getattr(e,'winerror',None))
                        errors.append(dict(operation=operation,winerror=getattr(exc,'winerror',None),errno=exc.errno,
                            source=str(a.relative_to(root)),target=str(b.relative_to(root)),
                            source_attributes=attributes(a),target_attributes=attributes(b),traceback=traceback.format_exc()))
                except (OSError,ValueError,TypeError):pass
                raise
        return call
    monkeypatch.setattr(os,'rename',observe('rename',os.rename));monkeypatch.setattr(os,'replace',observe('replace',os.replace))
    yield
    (root/'file-operation-observation.json').write_text(json.dumps(dict(counts=counts,errors=errors,no_retry=True,no_delay=True),ensure_ascii=False,indent=2),encoding='utf8')


@pytest.fixture
def paths(tmp_path):
    from shipping_store import ShippingStore, Shipment
    from work_journal.store import JournalStore
    from work_calendar.store import CalendarStore
    from work_calendar.rules import Event
    from workspace_backup.format import targets
    value=targets(tmp_path/'shipping.db',tmp_path/'journal.db',tmp_path/'calendar.db',tmp_path/'settings.ini')
    s=ShippingStore(value['shipping']);s.save(Shipment(customer='합성 거래처',shipping_company='jiwoo'));s.close()
    j=JournalStore(value['journal']);j.add_todo('합성 할 일');j.add_entry('2026-11-13','합성 일지');j.close()
    c=CalendarStore(value['calendar']);c.add(Event('31일 확인','2026-01-31',kind='monthly'));c.close()
    value['settings'].write_bytes(b'[synthetic]\nvalue=before\n')
    return value
