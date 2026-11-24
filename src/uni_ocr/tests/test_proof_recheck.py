"""Recheck entry is a read-only route; the existing validity and saves stay authoritative."""
from shipping_store import SCHEMA_VERSION
from dataclasses import asdict
import hashlib
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from PySide6.QtGui import QPalette,QColor
from test_proof_queue import store,qapp,shipment,attach,queue,dispose
from uni_data import proof_review
import proof_storage as storage


def confirmed(store,record,identifier):
    data=proof_review.read(store,record.id,identifier)
    proof_review.confirm(store,store.get(record.id),identifier,expected=data['expected_key'],run=data['run_id'],revision=data['file_revision'])


def change_quantity(store,record):
    record=store.get(record.id);record.items[0].quantity='144'
    return store.save(record)


def test_stale_entry_reads_current_same_file_without_ocr_save_completion_or_move(store,qapp):
    r=shipment(store);identifier=attach(store,r);confirmed(store,r,identifier)
    r=change_quantity(store,r);other=shipment(store);d=queue(store,[r,other],qapp)
    try:
        before=proof_review.read(store,r.id,identifier);record_before=asdict(store.get(r.id))
        original=hashlib.sha256(storage.load(store,r.id,identifier).data).hexdigest()
        assert before['state']=='stale' and d.recheck_notice.isVisible()
        assert d.recheck_button.text()=='최신 자료로 재검수'
        assert 'OCR' in d.recheck_hint.text() and d.confirm_button.isEnabled()
        writes=store.connection.total_changes
        QTest.mouseClick(d.recheck_button,Qt.MouseButton.LeftButton);qapp.processEvents()
        after=proof_review.read(store,r.id,identifier)
        assert d.record.id==r.id and d.panel.identifier==identifier and d.position==0 and d.list.count()==2
        assert d.ocr.jobs==[] and after==before and store.connection.total_changes==writes
        assert asdict(store.get(r.id))==record_before
        assert hashlib.sha256(storage.load(store,r.id,identifier).data).hexdigest()==original
        assert '대조 중' in d.recheck_text.text() and d.confirm_button.isEnabled()
        assert not after['verified_at'] and len(after['events'])==len(before['events'])
        assert store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
    finally:dispose(d,qapp)


def test_changed_draft_is_guarded_and_cancel_preserves_original_selection(store,qapp,monkeypatch):
    r=shipment(store);first=attach(store,r);second=attach(store,r,'delivery_receipt','red')
    d=queue(store,[r],qapp)
    try:
        d.file_choice.setCurrentIndex(d.file_choice.findData(second));d.panel.note.setPlainText('보존할 미저장 메모')
        old=d.panel;change_quantity(store,r);d.ocr_changed();qapp.processEvents()
        assert not d.confirm_button.isEnabled() and d.recheck_notice.isVisible()
        assert '메모' in d.recheck_text.text() and '최신 자료로 재검수' in d.save_hint.text()
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        QTest.mouseClick(d.recheck_button,Qt.MouseButton.LeftButton)
        assert d.panel is old and d.panel.note.toPlainText()=='보존할 미저장 메모' and d.panel.identifier==second
        assert d.file_choice.currentData()==second and not d.ocr.jobs
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
        QTest.mouseClick(d.recheck_button,Qt.MouseButton.LeftButton)
        assert d.panel is not old and d.panel.identifier==second and d.panel.note.toPlainText()==''
        assert d.panel.data['expected_key']!=old.data['expected_key'] and d.confirm_button.isEnabled()
        assert not d.ocr.jobs and d.position==0
    finally:dispose(d,qapp)


def test_recheck_does_not_add_a_confirmation_prerequisite_to_task_completion(store,qapp):
    r=shipment(store);identifier=attach(store,r);confirmed(store,r,identifier);r=change_quantity(store,r)
    d=queue(store,[r],qapp)
    try:
        assert d.recheck_notice.isVisible() and d.complete_button.isEnabled()
        d.complete_button.click()
        assert d.current_task.state=='done' and not proof_review.read(store,r.id,identifier)['verified_at']
        assert d.recheck_notice.isVisible() and d.position==0
    finally:dispose(d,qapp)


def test_same_file_current_result_from_history_does_not_enqueue_ocr(store,qapp):
    r=shipment(store);identifier=attach(store,r);previous=proof_review.read(store,r.id,identifier)['run_id']
    latest=proof_review.start(store,store.get(r.id),identifier)
    proof_review.finish(store,r.id,identifier,latest,state='failed')
    d=queue(store,[r],qapp)
    try:
        d.panel.run_choice.setCurrentIndex(d.panel.run_choice.findData(previous))
        assert d.panel.data['historical'] and not d.confirm_button.isEnabled()
        assert d.recheck_notice.isVisible()
        d.recheck_button.click()
        assert not d.panel.data['historical'] and d.panel.data['run_id']==latest
        assert not d.ocr.jobs and not proof_review.read(store,r.id,identifier)['verified_at']
    finally:dispose(d,qapp)


def test_processing_and_unchanged_review_do_not_add_a_stale_warning(store,qapp):
    r=shipment(store);identifier=attach(store,r);d=queue(store,[r],qapp)
    try:
        assert not d.recheck_notice.isVisible()
        proof_review.start(store,store.get(r.id),identifier);d.ocr_changed()
        assert not d.recheck_notice.isVisible() and not d.confirm_button.isEnabled()
    finally:dispose(d,qapp)


def test_removed_selected_file_never_falls_back_to_another_proof(store,qapp):
    r=shipment(store);first=attach(store,r);second=attach(store,r,'delivery_receipt','red');d=queue(store,[r],qapp)
    try:
        d.file_choice.setCurrentIndex(d.file_choice.findData(first))
        revision=next(f['revision'] for f in storage.listing(store,r.id) if f['id']==first)
        storage.trash(store,store.get(r.id),first,revision)
        d.reload_button.click()
        assert d.panel is None and d.file_choice.currentData() is None
        assert not d.confirm_button.isEnabled() and second in [f['id'] for f in d.files]
        assert d.position==0 and not d.ocr.jobs and '자동 선택하지 않았습니다' in d.status.text()
        d.reload_button.click();assert d.panel is None and d.file_choice.currentData() is None
        assert storage.load(store,r.id,first).data  # Trashed original stays preserved.
    finally:dispose(d,qapp)


def test_busy_owned_ocr_cannot_be_abandoned_by_recheck(store,qapp,monkeypatch):
    r=shipment(store);identifier=attach(store,r);confirmed(store,r,identifier);r=change_quantity(store,r)
    d=queue(store,[r],qapp)
    try:
        old=d.panel;owner=d.ocr;owner.running=True;owner.can_stop=False
        d.panel.note.setPlainText('중지 확인 전 메모')
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
        d.recheck_button.click()
        assert d.panel is old and d.ocr is owner and owner.running
        assert old.note.toPlainText()=='중지 확인 전 메모' and d.position==0 and not owner.jobs
        assert '중지' in d.status.text()
    finally:dispose(d,qapp)


def test_human_confirmation_after_recheck_hides_notice_without_completing_work(store,qapp,monkeypatch):
    r=shipment(store);identifier=attach(store,r);confirmed(store,r,identifier);r=change_quantity(store,r)
    d=queue(store,[r],qapp)
    try:
        count=len(proof_review.read(store,r.id,identifier)['events'])
        d.recheck_button.click();d.panel.note.setPlainText('변경된 자료 직접 확인')
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Yes)
        d.confirm_button.click();qapp.processEvents()
        data=proof_review.read(store,r.id,identifier)
        assert data['verified_at'] and len(data['events'])==count+1 and not d.recheck_notice.isVisible()
        assert d.position==0 and d.list.count()==1 and not d.ocr.jobs
        assert next(t for t in store.get(r.id).tasks if t.title=='영수증 처리').state=='pending'
    finally:dispose(d,qapp)


@pytest.mark.parametrize('dark',[False,True])
def test_recheck_entry_palette_and_footer_at_small_size(store,qapp,dark):
    r=shipment(store);identifier=attach(store,r);confirmed(store,r,identifier);r=change_quantity(store,r)
    d=queue(store,[r],qapp)
    try:
        palette=QPalette(d.palette());palette.setColor(QPalette.ColorRole.Window,QColor('#25282e' if dark else '#ffffff'))
        palette.setColor(QPalette.ColorRole.WindowText,QColor('#eceff3' if dark else '#24272b'))
        d.setPalette(palette);d.resize(700,460);qapp.processEvents()
        assert d.recheck_notice.isVisible() and d.recheck_button.isVisible()
        assert d.rect().contains(d.recheck_button.mapTo(d,d.recheck_button.rect().center()))
        assert d.recheck_notice.grab().toImage().pixelColor(2,d.recheck_notice.height()//2).name()==('#5c4b22' if dark else '#fff3c4')
        before=d.footer.geometry();d.panel_area.verticalScrollBar().setValue(d.panel_area.verticalScrollBar().maximum());qapp.processEvents()
        assert d.footer.geometry()==before
        for button in (d.confirm_button,d.complete_button,d.previous,d.next):
            assert d.footer.isAncestorOf(button) and d.rect().contains(button.mapTo(d,button.rect().bottomRight()))
    finally:dispose(d,qapp)
