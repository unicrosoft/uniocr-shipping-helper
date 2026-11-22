from dataclasses import asdict
import time
import pytest
from PySide6.QtCore import Qt,QDate,QTimer,QPoint,QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog
from monthly_closing_ui import MonthlyClosingDialog,ScopeDialog,HtmlDialog
from monthly_closing_probe_data import seed
from shipping_store import ShippingStore


def wait(app,condition):
    end=time.monotonic()+25
    while time.monotonic()<end:
        app.processEvents()
        if condition():return
        time.sleep(.005)
    raise AssertionError('Monthly report worker did not finish')


@pytest.fixture
def report(tmp_path,qapp):
    store=ShippingStore(tmp_path/'synthetic.sqlite3');values=seed(store)
    d=MonthlyClosingDialog(store,day=QDate(2026,11,15));d.show();d.reload();wait(qapp,lambda:not d.busy)
    assert d.snapshot is not None,d.status.text()
    yield store,values,d
    d.reject();wait(qapp,lambda:not d.busy)
    d.deleteLater();qapp.processEvents();store.close()


def test_actual_filters_and_readonly_inputs(report,qapp):
    s,v,d=report;before=s.connection.serialize();original=d.snapshot
    assert d.sales_table.table.rowCount()==6 and '900,000원' in d.sales_total.toPlainText()
    QTest.mouseClick(d.ops_tab,Qt.MouseButton.LeftButton)
    d.carrier.setCurrentIndex(d.carrier.findData('jl'))
    assert not d.scope_button.isEnabled() and d.snapshot is original
    QTest.mouseClick(d.query,Qt.MouseButton.LeftButton);wait(qapp,lambda:not d.busy)
    assert d.scope_button.isEnabled() and d.snapshot['aj']==original['aj']
    assert d.snapshot['sales']==original['sales'] and len(d.snapshot['freight'])==1
    assert s.connection.serialize()==before


def test_actual_scope_preview_and_evidence_are_independent(report,qapp):
    s,v,d=report;before=asdict(s.get(v['source'].id));seen=[];errors=[]
    def scope():
        dialog=QApplication.activeModalWidget()
        try:
            assert isinstance(dialog,ScopeDialog);seen.append(True)
            for w in dialog.targets.values():w.setChecked(False)
            assert not dialog.go.isEnabled()
            dialog.targets['sales'].setChecked(True);QTest.mouseClick(dialog.go,Qt.MouseButton.LeftButton)
        except Exception as exc:
            errors.append(exc)
            if dialog:dialog.reject()
    QTimer.singleShot(0,scope);QTest.mouseClick(d.scope_button,Qt.MouseButton.LeftButton)
    wait(qapp,lambda:not d.busy)
    assert seen and not errors and isinstance(d.child_dialog,HtmlDialog)
    child=d.child_dialog
    assert '900,000원' in child.browser.toPlainText() and not child.print_button.isEnabled()
    assert not child.browser.openExternalLinks()
    child.reject();qapp.processEvents()
    view=d.sales_table.table
    QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,pos=view.visualItemRect(view.item(0,0)).center())
    QTest.mouseClick(d.sale_evidence,Qt.MouseButton.LeftButton);wait(qapp,lambda:not d.busy)
    assert d.child_dialog and '사유' in d.child_dialog.browser.toPlainText()
    d.child_dialog.reject();assert asdict(s.get(v['source'].id))==before


def test_changed_data_blocks_preview_and_preserves_display(report,qapp):
    s,v,d=report;old=d.snapshot
    s.sales.cancel(v['sale']['id'],v['sale']['revision'],'합성 이후 취소')
    d.begin('preview',sections=('sales',));wait(qapp,lambda:not d.busy)
    assert d.snapshot is old and d.failed and not d.scope_button.isEnabled()
    assert '변경' in d.status.text() and d.child_dialog is None
    d.reload();wait(qapp,lambda:not d.busy);assert not d.failed and d.scope_button.isEnabled()


def test_invalid_and_empty_query_and_unknown_route(report,qapp):
    s,v,d=report;old=d.snapshot
    d.start.setDate(QDate(2026,12,10));d.reload();assert d.snapshot is old and d.failed
    d.end.setDate(QDate(2026,12,31));d.reload();wait(qapp,lambda:not d.busy)
    assert not d.snapshot['sales'] and d.scope_button.isEnabled()
    assert d.sale_unknown.isEnabled()
    def close_unknown():
        child=QApplication.activeModalWidget()
        assert child and '미확인' in child.windowTitle();child.reject()
    QTimer.singleShot(0,close_unknown);QTest.mouseClick(d.sale_unknown,Qt.MouseButton.LeftButton)


def test_failure_keeps_old_snapshot_and_busy_close_joins(report,qapp,monkeypatch):
    import monthly_closing_ui as module
    s,v,d=report;old=d.snapshot
    def fail(*_):raise OSError('synthetic read denied')
    monkeypatch.setattr(module,'read',fail);d.reload();wait(qapp,lambda:not d.busy)
    assert d.snapshot is old and d.failed and '유지' in d.status.text()
    d.failed=False;d.reload();d.reject();wait(qapp,lambda:not d.busy)
    assert not d.isVisible()


def test_narrow_actions_accessible_and_selection_does_not_complete(report,qapp):
    s,v,d=report;before=s.sales.get(v['sale']['id']);d.resize(640,480);d.switch('operations');qapp.processEvents()
    assert d.columns.direction()==d.columns.Direction.TopToBottom
    assert d.size().width()==640 and d.size().height()==480
    for w in (d.scope_button,d.close_button):
        assert d.rect().contains(QRect(w.mapTo(d,QPoint()),w.size()))
    d.sales_table.table.selectRow(0);assert s.sales.get(v['sale']['id'])==before


def test_existing_cancel_warning_gray_and_urgent_presentation(report,qapp):
    from copy import deepcopy
    from uni_ui.design import STATUS_ROLE
    s,v,d=report;t=d.freight_table
    rows=deepcopy(d.snapshot['freight'])
    cancelled=next(r for r in rows if r['id']==v['legacy']['g'].id)
    t.display([cancelled]);assert t.table.item(0,0).data(STATUS_ROLE)=='cancelled' and '원출고 취소' in t.table.item(0,3).text()
    base=dict(cancelled,status='active',complete=True,warnings=[])
    t.display([base]);assert t.table.item(0,0).background().color().name()=='#eeeeee'
    t.table.selectRow(0);assert t.table.item(0,0).background().color().name()=='#eeeeee'
    t.display([dict(base,warnings=['확정 조건 확인 필요'])]);assert t.table.item(0,0).data(STATUS_ROLE)=='warning'
