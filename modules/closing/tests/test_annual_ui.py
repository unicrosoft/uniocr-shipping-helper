from dataclasses import asdict
from threading import Event
import time
import pytest
from PySide6.QtCore import QDate,QTimer,QPoint,QRect
from PySide6.QtWidgets import QApplication
from shipping_store import ShippingStore
from annual_closing_ui import AnnualClosingDialog,RecordsDialog
from annual_closing_probe_data import seed


def wait(app,predicate):
    end=time.monotonic()+25
    while time.monotonic()<end:
        app.processEvents()
        if predicate():return
        time.sleep(.005)
    raise AssertionError('Annual worker timeout')


@pytest.fixture
def report(tmp_path,qapp):
    s=ShippingStore(tmp_path/'synthetic.db');v=seed(s);d=AnnualClosingDialog(s,day=QDate(2026,11,15));d.show();d.reload();wait(qapp,lambda:not d.busy)
    assert d.snapshot is not None,d.status.text()
    yield s,v,d
    d.reject();wait(qapp,lambda:not d.busy);d.deleteLater();qapp.processEvents();s.close()


def test_month_selection_pending_and_readonly(report,qapp):
    s,v,d=report;before=s.connection.serialize();old=d.snapshot
    assert d.months.rowCount()==12
    d.months.selectRow(0);assert d.detail.isEnabled()
    d.year.setValue(2024);assert d.snapshot is old and not d.detail.isEnabled() and not d.preview.isEnabled()
    d.query.click();wait(qapp,lambda:not d.busy);assert d.snapshot['spec'].year==2024
    assert s.connection.serialize()==before


def test_actual_record_evidence_unknown_and_full_preview(report,qapp):
    s,v,d=report;before=s.connection.serialize();d.months.selectRow(0);d.detail.click();wait(qapp,lambda:not d.busy)
    assert isinstance(d.child_dialog,RecordsDialog) and d.child_dialog.records.table.rowCount()==1
    view=d.child_dialog.records.table
    assert view.rowHeight(0)>=view.fontMetrics().height()*2+16
    child=d.child_dialog;child.records.table.selectRow(0);child.evidence.click();wait(qapp,lambda:not d.busy)
    assert d.evidence_dialog and '111,111원' in d.evidence_dialog.browser.toPlainText()
    d.evidence_dialog.reject();child.reject();qapp.processEvents()
    d.unknown.click();wait(qapp,lambda:not d.busy);assert d.child_dialog.records.rows
    d.child_dialog.reject();qapp.processEvents();d.preview.click();wait(qapp,lambda:not d.busy)
    html=d.child_dialog.browser.toPlainText();assert '333,333원' in html and '12월' in html and '날짜 미확인' in html
    assert not d.child_dialog.print_button.isEnabled();d.child_dialog.reject()
    assert s.connection.serialize()==before


def test_recheck_failure_and_missing_year_keeps_old(report,qapp,monkeypatch):
    import annual_closing_ui as mod
    s,v,d=report;old=d.snapshot;s.sales.cancel(v['sale']['id'],v['sale']['revision'],'합성 변경')
    d.preview.click();wait(qapp,lambda:not d.busy);assert d.failed and d.snapshot is old and not d.child_dialog
    d.reload();wait(qapp,lambda:not d.busy);assert not d.failed
    old=d.snapshot
    def fail(*_):raise OSError('synthetic denied')
    monkeypatch.setattr(mod,'read',fail);d.reload();wait(qapp,lambda:not d.busy)
    assert d.snapshot is old and d.failed and not d.preview.isEnabled() and '유지' in d.status.text()


def test_group_month_preserved_only_same_conditions(report,qapp):
    s,v,d=report;d.groups.selectRow(1);d.months.selectRow(5);key=d.group_key()
    d.reload();wait(qapp,lambda:not d.busy);assert d.group_key()==key and d.months.currentRow()==5
    d.tabs['aj'].click();assert not d.preview.isEnabled();d.reload();wait(qapp,lambda:not d.busy)
    assert d.snapshot['spec'].kind=='aj' and d.months.currentRow()==-1
    d.year.setValue(2025);d.reload();wait(qapp,lambda:not d.busy)
    assert not d.snapshot['groups'] and d.groups.currentRow()==-1 and d.months.rowCount()==0


def test_small_fixed_actions_and_busy_close(report,qapp,monkeypatch):
    import annual_closing_ui as mod
    from closing_data import Cancelled
    s,v,d=report;d.resize(640,480);qapp.processEvents()
    for b in (d.preview,d.close_button,d.detail,d.unknown):assert d.rect().contains(QRect(b.mapTo(d,QPoint()),b.size()))
    def slow(path,spec,stop):
        end=time.monotonic()+5
        while time.monotonic()<end:
            if stop.is_set():raise Cancelled()
            time.sleep(.003)
        raise AssertionError('Cancellation not signalled')
    monkeypatch.setattr(mod,'read',slow);d.reload();assert d.busy;d.reject();wait(qapp,lambda:not d.busy)
    assert d.closing and not d.isVisible()


def test_closed_records_cancel_its_evidence_without_late_popup(report,qapp,monkeypatch):
    import annual_closing_ui as mod
    from closing_data import Cancelled
    s,v,d=report;old=d.snapshot;before=s.connection.serialize();d.months.selectRow(0);d.detail.click();wait(qapp,lambda:not d.busy)
    child=d.child_dialog;child.records.table.selectRow(0)
    def slow(reader,snapshot,selected,stop):
        until=time.monotonic()+5
        while time.monotonic()<until:
            if stop.is_set():raise Cancelled()
            time.sleep(.003)
        raise AssertionError('Closing records did not cancel evidence')
    monkeypatch.setattr(mod,'evidence',slow);child.evidence.click();assert d.busy;child.reject();wait(qapp,lambda:not d.busy)
    assert not d.child_dialog and not d.evidence_dialog and d.snapshot is old and not d.failed
    assert s.connection.serialize()==before and d.preview.isEnabled()
