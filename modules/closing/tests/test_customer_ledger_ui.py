import time
import pytest
from PySide6.QtCore import QDate,QPoint,QRect
from shipping_store import ShippingStore
from customer_ledger_ui import CustomerLedgerDialog,ExceptionsDialog
from customer_ledger_probe_data import seed,add_sale


def wait(app,predicate):
    until=time.monotonic()+25
    while time.monotonic()<until:
        app.processEvents()
        if predicate():return
        time.sleep(.005)
    raise AssertionError('Customer ledger worker timeout')


@pytest.fixture
def report(tmp_path,qapp):
    s=ShippingStore(tmp_path/'synthetic.db');v=seed(s);d=CustomerLedgerDialog(s,day=QDate(2026,11,15));d.show();d.reload();wait(qapp,lambda:not d.busy)
    assert d.snapshot is not None,d.status.text()
    yield s,v,d
    d.reject();wait(qapp,lambda:not d.busy);d.deleteLater();qapp.processEvents();s.close()


def choose(d,v):d.groups.selectRow(next(i for i,g in enumerate(d.snapshot['groups']) if g['key']==('jiwoo',v['customer']['id'],'')))


def test_pending_failed_and_empty_protect_previous_result(report,qapp,monkeypatch):
    import customer_ledger_ui as mod
    s,v,d=report;choose(d,v);old=d.snapshot
    d.search.setText('合成');assert not d.preview.isEnabled() and d.snapshot is old
    def fail(*_):raise OSError('synthetic denied')
    monkeypatch.setattr(mod,'read',fail);d.query.click();wait(qapp,lambda:not d.busy)
    assert d.failed and d.snapshot is old and '유지' in d.status.text() and not d.preview.isEnabled()
    monkeypatch.undo();d.query.click();wait(qapp,lambda:not d.busy)
    assert d.group() is None and not d.preview.isEnabled() and not d.records.rows and d.heading.text()=='조회된 내용이 없습니다.'


def test_preview_one_group_exceptions_evidence_and_no_writes(report,qapp):
    s,v,d=report;before=s.connection.serialize();choose(d,v)
    d.preview.click();wait(qapp,lambda:not d.busy)
    body=d.child_dialog.browser.toPlainText();assert '선택 거래처 1곳' in body and '1,050,000원' in body and '70,000원' not in body
    assert not d.child_dialog.print_button.isEnabled();d.child_dialog.reject();qapp.processEvents()
    d.exclusions.click();wait(qapp,lambda:not d.busy);child=d.child_dialog
    assert isinstance(child,ExceptionsDialog) and len(child.records.rows)==4
    child.records.table.selectRow(0);child.evidence.click();wait(qapp,lambda:not d.busy)
    assert d.evidence_dialog and '보존된 변경 이력' in d.evidence_dialog.browser.toPlainText()
    d.evidence_dialog.reject();child.reject();qapp.processEvents()
    d.records.table.selectRow(0);d.evidence.click();wait(qapp,lambda:not d.busy)
    assert d.evidence_dialog and '900,000원' in d.evidence_dialog.browser.toPlainText();d.evidence_dialog.reject()
    assert s.connection.serialize()==before


def test_data_change_blocks_preview_without_destroying_table(report,qapp):
    s,v,d=report;choose(d,v);old=d.snapshot;s.sales.cancel(v['sale']['id'],v['sale']['revision'],'합성 취소')
    d.preview.click();wait(qapp,lambda:not d.busy)
    assert d.failed and not d.child_dialog and d.snapshot is old and '변경' in d.status.text()
    d.reload();wait(qapp,lambda:not d.busy);assert not d.failed and d.preview.isEnabled()


def test_whole_preview_separate_page_and_selection_requery(report,qapp):
    s,v,d=report
    for _ in range(51):add_sale(s,v,day='2026-10-01',amount='1')
    d.start.setDate(QDate(2026,10,1));d.end.setDate(QDate(2026,10,31));d.reload();wait(qapp,lambda:not d.busy);choose(d,v)
    assert len(d.records.rows)==102 and d.records.table.rowCount()==100
    d.records.next.click();assert d.records.table.rowCount()==2
    d.preview.click();wait(qapp,lambda:not d.busy);body=d.child_dialog.browser.toPlainText();assert '51건' in body and '102행' in body
    d.child_dialog.reject();qapp.processEvents();key=d.group()['key'];d.reload();wait(qapp,lambda:not d.busy);assert d.group()['key']==key


def test_small_actions_and_busy_close(report,qapp,monkeypatch):
    import customer_ledger_ui as mod
    from closing_data import Cancelled
    s,v,d=report;d.resize(640,480);qapp.processEvents()
    for b in (d.exclusions,d.preview,d.evidence,d.close_button):assert d.rect().contains(QRect(b.mapTo(d,QPoint()),b.size()))
    def slow(path,spec,stop):
        while not stop.wait(.005):pass
        raise Cancelled()
    monkeypatch.setattr(mod,'read',slow);d.reload();assert d.busy;d.reject();wait(qapp,lambda:not d.busy)
    assert d.closing and not d.isVisible()


def test_closed_exceptions_cancel_evidence_no_late_window(report,qapp,monkeypatch):
    import customer_ledger_ui as mod
    from closing_data import Cancelled
    s,v,d=report;choose(d,v);old=d.snapshot;d.exclusions.click();wait(qapp,lambda:not d.busy);child=d.child_dialog;child.records.table.selectRow(0)
    def slow(reader,snapshot,key,row,stop):
        while not stop.wait(.005):pass
        raise Cancelled()
    monkeypatch.setattr(mod,'evidence',slow);child.evidence.click();assert d.busy;child.reject();wait(qapp,lambda:not d.busy)
    assert not d.child_dialog and not d.evidence_dialog and d.snapshot is old and not d.failed


def test_tooltip_renders_document_text_without_html_resources(report):
    from customer_ledger_ui import fill
    s,v,d=report;raw='<img src="file:///not-a-real-file">'
    fill(d.groups,[(raw,'','')])
    item=d.groups.item(0,0)
    assert item.text()==raw and '&lt;img' in item.toolTip() and '<img' not in item.toolTip()
