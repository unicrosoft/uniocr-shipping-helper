import hashlib,time
from PySide6.QtCore import QDate,Qt
from closing_ui import ClosingDialog


def wait(app,predicate):
    end=time.monotonic()+15
    while time.monotonic()<end:
        app.processEvents()
        if predicate():return
        time.sleep(.005)
    raise AssertionError('Closing UI job timeout')


def load(seeded,qapp):
    store,values=seeded;d=ClosingDialog(store,day=QDate(2026,11,15));d.show();d.reload()
    wait(qapp,lambda:not d.busy);assert d.snapshot is not None
    return store,values,d


def test_views_preview_filters_and_native_read_only_controls(seeded,qapp):
    store,v,d=load(seeded,qapp);before=store.connection.serialize()
    try:
        assert len(d.snapshot['rows'])==6
        assert d.table.editTriggers()==d.table.EditTrigger.NoEditTriggers
        d.show_preview();wait(qapp,lambda:not d.busy)
        assert '1O' in d.preview.toPlainText() and 'OCR 후보' in d.preview.toPlainText()
        assert not d.print_button.isEnabled() and not d.save_button.isEnabled()
        d.choose('gosok');wait(qapp,lambda:not d.busy)
        assert len(d.snapshot['rows'])==2 and '150,000원' in d.sum_label.text()
        d.choose('jl');wait(qapp,lambda:not d.busy)
        assert '120000' in d.detail.toPlainText() and '130000' in d.detail.toPlainText()
        assert '180,000원' in d.sum_label.text() and '출고 조건 변경' in d.detail.toPlainText()
        d.start.setDate(QDate(2026,11,30));d.end.setDate(QDate(2026,11,1));d.reload()
        assert not d.preview_button.isEnabled() and len(d.snapshot['rows'])==1
        assert '시작일' in d.status.text()
        d.start.setDate(QDate(2027,1,1));d.end.setDate(QDate(2027,1,31));d.reload();wait(qapp,lambda:not d.busy)
        assert not d.snapshot['rows'] and not d.preview_button.isEnabled()
        assert store.connection.serialize()==before
    finally:wait(qapp,lambda:not d.busy);d.reject();d.deleteLater();qapp.processEvents()


def test_paged_ui_full_preview_and_theme_footer(seeded,qapp):
    from shipping_store import Shipment
    from uni_ui.workspace import THEMES
    store,v=seeded
    for i in range(251):store.save(Shipment(customer=f'합성 페이지 {i:03}',shipping_company='hyundai',loading_date='2026-11-15'))
    d=ClosingDialog(store,day=QDate(2026,11,15));d.company.setCurrentIndex(d.company.findData('hyundai'));d.show();d.reload()
    try:
        wait(qapp,lambda:not d.busy);assert d.table.rowCount()==100 and len(d.snapshot['rows'])==251
        d.turn(1);wait(qapp,lambda:not d.busy);d.turn(1);wait(qapp,lambda:not d.busy)
        assert d.table.rowCount()==51 and '201~251' in d.caption.text()
        d.show_preview();wait(qapp,lambda:not d.busy)
        body=d.preview.toPlainText();assert all(f'합성 페이지 {i:03}' in body for i in range(251))
        for name in ('dark','light'):
            d.setPalette(THEMES[name].palette());d.setStyleSheet(THEMES[name].dialog_style())
            d.resize(640,480);qapp.processEvents()
            for widget in (d.close_button,d.preview_button):
                assert d.rect().contains(widget.mapTo(d,widget.rect().bottomRight()))
    finally:wait(qapp,lambda:not d.busy);d.reject();d.deleteLater();qapp.processEvents()


def test_worker_read_failure_is_visible_and_does_not_clear_prior_snapshot(seeded,qapp):
    store,v,d=load(seeded,qapp)
    try:
        original=d.snapshot
        store.connection.execute('UPDATE proof_ocr_runs SET raw_json=? WHERE id=?',('{bad',v['run']));store.connection.commit()
        d.show_preview();wait(qapp,lambda:not d.busy)
        assert d.failed and d.snapshot is original and not d.preview_button.isEnabled()
        assert '확인하지 못' in d.status.text()
        assert not d.print_button.isEnabled() and not d.save_button.isEnabled()
    finally:wait(qapp,lambda:not d.busy);d.reject();d.deleteLater();qapp.processEvents()


def test_close_during_read_waits_for_own_worker_and_keeps_data(seeded,qapp):
    store,v=seeded;before=hashlib.sha256(store.connection.serialize()).hexdigest()
    d=ClosingDialog(store,day=QDate(2026,11,15));d.show();d.reload();assert d.busy
    d.reject();assert d.closing
    wait(qapp,lambda:not d.busy)
    assert not d.isVisible() and hashlib.sha256(store.connection.serialize()).hexdigest()==before
    d.deleteLater();qapp.processEvents()


def test_existing_editor_input_is_not_replaced_by_output_entry(seeded,qapp,tmp_path):
    from shipping_ui import ShippingWorkspace,ShipmentEditor
    from shipping_sort_settings import SortSettings
    store,v=seeded
    w=ShippingWorkspace(store,sort_settings=SortSettings(tmp_path/'test.ini'))
    w.editor=ShipmentEditor(store,store.get(v['j'].id),w)
    original=w.editor.inputs['customer'].text();w.editor.inputs['customer'].setText('보존할 미저장 입력')
    try:
        w.open_closing()
        assert w.closing_dialog is None and w.editor.inputs['customer'].text()=='보존할 미저장 입력'
        assert '입력은 유지' in w.notice.text()
    finally:
        w.editor.inputs['customer'].setText(original);w.editor.reject();w.editor.deleteLater();w.editor=None
        w.dispatch_timer.stop();w.close();w.deleteLater();qapp.processEvents()


def test_bad_history_formatter_failure_stays_in_worker_and_reports_error(seeded,qapp):
    store,v,d=load(seeded,qapp)
    try:
        store.connection.execute('INSERT INTO jl_events(shipment_id,at,action,draft_revision,before_json,after_json) VALUES(?,?,?,?,?,?)',
            (v['j'].id,'2026-11-15T10:00:00','합성 손상 이력',0,'{}','{bad'));store.connection.commit()
        before=store.connection.serialize()
        d.choose('jl');wait(qapp,lambda:not d.busy)
        assert d.failed and '확인하지 못' in d.status.text()
        assert not d.preview_button.isEnabled() and '확인하지 못' in d.detail.toPlainText()
        assert store.connection.serialize()==before
    finally:wait(qapp,lambda:not d.busy);d.reject();d.deleteLater();qapp.processEvents()
