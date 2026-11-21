from dataclasses import asdict
import hashlib
import json
import sys
from pathlib import Path
import pytest
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import QObject,Signal,Qt
from PySide6.QtGui import QPalette,QColor,QPixmap
from PySide6.QtWidgets import QMessageBox,QFileDialog,QStyleOptionViewItem
from conftest import wait
from shipping_store import Shipment,Item,ShippingError
from proof_files import ProofFile,load
import proof_storage
from uni_data import proof_review,delivery_storage


def document(tmp_path,kind='delivery_receipt',suffix='.png'):
    image=Image.new('RGB',(1200,700),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',34)
    lines=['인수증' if kind=='delivery_receipt' else '거래명세서' if kind=='statement' else '파레트 전표',
        '거래처: 합성 거래처','품목명: 합성 컵 | 규격: 6.5온스 | 수량: 12 | 단위: 박스',
        '납품일: 2026-11-10','파레트 종류: 합성 | 파레트 규격: 1100 | 파레트 수량: 3']
    for i,line in enumerate(lines):draw.text((30,30+i*90),line,font=font,fill='black')
    path=tmp_path/(kind+suffix)
    if suffix=='.pdf':image.save(path,'PDF',save_all=True,append_images=[image],resolution=150)
    else:image.save(path)
    return path


def attached(store,path,kind='delivery_receipt'):
    record=store.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',request_date='2026-11-10',
                               items=[Item('합성 컵','12','박스','6.5온스')]))
    identifier=proof_storage.add(store,record,kind,[load(path)])[0]
    return record,identifier


@pytest.mark.parametrize('kind,suffix',[('delivery_receipt','.png'),('statement','.jpg'),('pallet_slip','.pdf')])
def test_actual_offline_ocr_in_isolated_process_keeps_original_and_pages(qapp,store,tmp_path,kind,suffix):
    from proof_ocr import ProofOCR
    path=document(tmp_path,kind,suffix);record,identifier=attached(store,path,kind)
    before=asdict(store.get(record.id));data=path.read_bytes()
    owner=ProofOCR(store,record.id);owner.enqueue([identifier])
    try:
        wait(qapp,lambda:owner.process is not None or proof_review.statuses(store,record.id)[identifier]['state']=='failed')
        wait(qapp,lambda:not owner.running)
        result=proof_review.read(store,record.id,identifier)
        assert result['state']=='ready',owner.message
        assert len(result['raw']['pages'])==(2 if suffix=='.pdf' else 1)
        text=' '.join(w['text'] for p in result['raw']['pages'] for w in p['words'])
        assert '합성' in text and '2026' in text and result['raw']['offline']
        assert proof_review.original(store,record.id,identifier).data==data
        assert asdict(store.get(record.id))==before
        assert review_warning(store,record.id)
    finally:assert owner.shutdown()


def review_warning(store,identifier):return proof_review.summaries(store)[identifier]['warning']


@pytest.mark.parametrize('mode',['crash','missing','cancel'])
def test_child_crash_start_failure_and_cancellation_do_not_close_app(qapp,store,tmp_path,monkeypatch,mode):
    from proof_ocr import ProofOCR
    record,identifier=attached(store,document(tmp_path))
    if mode=='missing':command=(str(tmp_path/'not-present.exe'),[])
    else:command=(sys.executable,['-c','import os;os._exit(73)' if mode=='crash' else 'import time;time.sleep(30)'])
    monkeypatch.setattr(ProofOCR,'worker_command',lambda self:command)
    owner=ProofOCR(store,record.id);owner.enqueue([identifier])
    try:
        wait(qapp,lambda:owner.process is not None or proof_review.statuses(store,record.id)[identifier]['state']=='failed')
        if mode=='cancel':assert owner.shutdown()
        wait(qapp,lambda:not owner.running)
        assert proof_review.read(store,record.id,identifier)['state']==('cancelled' if mode=='cancel' else 'failed')
        assert proof_review.original(store,record.id,identifier).data
        assert store.get(record.id).customer=='합성 거래처'
    finally:assert owner.shutdown()


def known_raw():
    lines=['거래처: 합성 거래처','품목명: 합성 컵 | 규격: 6.5온스 | 수량: 12 | 단위: 박스']
    return {'engine':'test packet, not actual OCR','offline':True,'pages':[{'index':0,'width':1200,'height':700,'words':[
        {'text':line,'line':i,'order':i,'confidence':.99,'polygon':[[30,30+i*90],[1150,30+i*90],[1150,80+i*90],[30,80+i*90]]} for i,line in enumerate(lines)]}]}


def ready(store,record,identifier):
    run=proof_review.start(store,record,identifier);proof_review.finish(store,record.id,identifier,run,raw=known_raw())


def test_review_ui_copy_original_confirm_and_preserve_checklist(qapp,store,tmp_path):
    from proof_review_ui import ProofReviewDialog
    record,identifier=attached(store,document(tmp_path));ready(store,record,identifier)
    before=asdict(store.get(record.id))
    dialog=ProofReviewDialog(store,record.id,identifier);dialog.show();qapp.processEvents()
    try:
        assert dialog.table.rowCount()==5 and '합성' in dialog.raw.toPlainText()
        dialog.raw.selectAll();dialog.raw.copy();assert qapp.clipboard().text()==dialog.raw.toPlainText()
        mime=qapp.clipboard().mimeData()
        assert bytes(mime.data('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"'))==b'\x00'*4
        dialog.focus_source(0,0);assert dialog.view.selected
        dialog.note.setPlainText('합성 원본 확인');dialog.confirm()
        assert proof_review.read(store,record.id,identifier)['verified_at']
        assert asdict(store.get(record.id))==before
    finally:dialog.note.clear();dialog.reject();dialog.deleteLater();qapp.processEvents()


def test_empty_ocr_manual_review_unsaved_note_cancel_and_stale_result(qapp,store,tmp_path,monkeypatch):
    from proof_review_ui import ProofReviewDialog
    record,identifier=attached(store,document(tmp_path))
    dialog=ProofReviewDialog(store,record.id,identifier);dialog.show();qapp.processEvents()
    try:
        dialog.note.setPlainText('보존할 미저장 메모')
        monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Cancel)
        dialog.reject();assert dialog.isVisible() and dialog.note.toPlainText()
        current=store.get(record.id);current.customer='수정한 합성 거래처';store.save(current)
        monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Yes)
        dialog.confirm();assert not proof_review.read(store,record.id,identifier)['verified_at']
        assert dialog.note.toPlainText()
        dialog.reload();dialog.confirm();assert proof_review.read(store,record.id,identifier)['verified_at']
    finally:dialog.note.clear();dialog.reject();dialog.deleteLater();qapp.processEvents()


class IdleOCR(QObject):
    changed=Signal();progress=Signal(str);idle=Signal()
    running=False
    def __init__(self,store,identifier,parent=None):super().__init__(parent);self.queued=[]
    def enqueue(self,identifiers):self.queued.extend(identifiers)
    def shutdown(self):return True
    def cancel(self):pass


@pytest.mark.parametrize('category,title',[('receipt','영수증 처리'),('slip','전표 마감')])
def test_category_entry_links_one_existing_task_without_completing(qapp,store,category,title):
    from proof_ui import ProofDialog
    record=store.save(Shipment(customer='합성 연결 시험',shipping_company='jiwoo'))
    expected=next(t for t in record.tasks if t.title==title)
    before=asdict(record);writes=store.connection.total_changes
    dialog=ProofDialog(store,record,category,ocr_factory=IdleOCR);dialog.show();qapp.processEvents()
    try:
        assert dialog.task_id==expected.id
        assert dialog.complete_button.isVisible() and dialog.complete_button.isEnabled()
        assert store.connection.total_changes==writes and asdict(store.get(record.id))==before
        dialog.complete_button.click()
        assert dialog.isVisible() and dialog.error.text()
        assert asdict(store.get(record.id))==before
    finally:dialog.reject();dialog.deleteLater();qapp.processEvents()


@pytest.mark.parametrize('mode',['ambiguous','excluded','absent','renamed','done'])
def test_category_entry_respects_existing_bindings_and_ambiguity(qapp,store,tmp_path,mode):
    from proof_ui import ProofDialog
    from shipping_store import Task
    record=store.save(Shipment(customer='합성 연결 경계',shipping_company='jiwoo'))
    target=next(t for t in record.tasks if t.title=='영수증 처리')
    if mode=='ambiguous':record.tasks.append(Task('영수증 처리'))
    elif mode=='excluded':target.excluded=True
    elif mode=='absent':record.tasks=[t for t in record.tasks if t.id!=target.id]
    elif mode=='renamed':target.title='기존 증빙 업무 이름 변경'
    if mode=='done':
        proof_storage.add(store,record,'delivery_receipt',[load(document(tmp_path))])
        target.state='done'
    record=store.save(record);before=asdict(record);writes=store.connection.total_changes
    dialog=ProofDialog(store,record,'receipt',ocr_factory=IdleOCR);dialog.show();qapp.processEvents()
    try:
        linked=mode in ('renamed','done')
        assert (dialog.task_id==target.id) if linked else dialog.task_id is None
        assert dialog.complete_button.isVisible()==linked
        if mode=='done':assert not dialog.complete_button.isEnabled()
        assert asdict(store.get(record.id))==before and store.connection.total_changes==writes
        if not linked:assert '체크리스트' in dialog.status.text()
    finally:dialog.reject();dialog.deleteLater();qapp.processEvents()


def test_ocr_status_follows_selection_and_confirmation_without_stale_red_prompt(qapp,store,tmp_path):
    from proof_ui import ProofDialog
    record,identifier=attached(store,document(tmp_path));ready(store,record,identifier)
    second=proof_storage.add(store,record,'statement',[load(document(tmp_path,'statement'))])[0]
    dialog=ProofDialog(store,record,'receipt',ocr_factory=IdleOCR);dialog.show();qapp.processEvents()
    try:
        row=next(i for i,r in enumerate(dialog.rows) if r['id']==identifier);dialog.table.selectRow(row)
        before=asdict(store.get(record.id));writes=store.connection.total_changes
        dialog.ocr.progress.emit('증빙 OCR 결과를 보관했습니다. 사용자 검수를 해 주세요.')
        assert not dialog.error.text()
        data=proof_review.read(store,record.id,identifier)
        proof_review.confirm(store,record,identifier,expected=data['expected_key'],run=data['run_id'],revision=data['file_revision'],note='합성 원본 확인')
        dialog.refresh()
        assert '사용자 확인 완료' in dialog.status.text() and '검수를 해 주세요' not in dialog.status.text()
        assert not dialog.error.text() and asdict(store.get(record.id))==before
        dialog.table.selectRow(next(i for i,r in enumerate(dialog.rows) if r['id']==second))
        assert '사용자 확인 완료' not in dialog.status.text() and '확인 필요' in dialog.status.text()
        dialog.table.selectRow(next(i for i,r in enumerate(dialog.rows) if r['id']==identifier))
        assert '사용자 확인 완료' in dialog.status.text()
        assert next(t for t in store.get(record.id).tasks if t.title=='영수증 처리').state=='pending'
        assert store.connection.total_changes>writes  # Only the explicit proof confirmation wrote its review.
        original=proof_review.original(store,record.id,second).data
        run=proof_review.start(store,record,second)
        proof_review.finish(store,record.id,second,run,state='failed')
        dialog.refresh();dialog.table.selectRow(next(i for i,r in enumerate(dialog.rows) if r['id']==second))
        assert 'OCR 실패' in dialog.status.text() and '사용자 확인 완료' not in dialog.status.text()
        assert proof_review.original(store,record.id,second).data==original
        dialog.error.setText('시험용 파일 접근 오류')
        dialog.refresh()
        assert dialog.error.text()=='시험용 파일 접근 오류'  # Status repaint must not hide a real operation error.
    finally:dialog.reject();dialog.deleteLater();qapp.processEvents()


def test_attachment_queues_ocr_original_view_no_legacy_window(qapp,store,tmp_path,monkeypatch):
    from proof_ui import ProofDialog,ProofViewer
    path=document(tmp_path);record=store.save(Shipment(customer='합성 거래처',shipping_company='jiwoo'))
    dialog=ProofDialog(store,record,'receipt',ocr_factory=IdleOCR)
    monkeypatch.setattr(QFileDialog,'getOpenFileNames',lambda *a,**k:([str(path)],''))
    try:
        dialog.add_files();assert len(dialog.ocr.queued)==1
        identifier=dialog.ocr.queued[0];assert dialog.rows[0]['id']==identifier
        viewer=ProofViewer(proof_review.original(store,record.id,identifier),dialog);viewer.reject();viewer.deleteLater()
        assert 'app' not in sys.modules and 'shipping_app' not in sys.modules
    finally:dialog.reject();dialog.deleteLater();qapp.processEvents()


def test_main_count_click_filter_highlight_and_reopen_state(qapp,store,tmp_path):
    from shipping_ui import ShippingWorkspace
    from PySide6.QtCore import QDate
    record,identifier=attached(store,document(tmp_path))
    # Current daily lists use a confirmed schedule, not request receipt alone.
    record.loading_date='2026-11-10';record=store.save(record)
    ready(store,record,identifier)
    delivery_storage.set_completed(store,record,True,0);proof_storage.set_pallet(store,record,'no',0)
    workspace=ShippingWorkspace(store);workspace.show();workspace.day.setDate(QDate(2026,11,10));workspace.refresh()
    try:
        assert workspace.proof_queue_button.text()=='증빙 확인 필요 1건'
        row=next(r for r in workspace.rows if r['id']==record.id)
        assert row['proof_status']['warning']
        listing=workspace.daily_list;listing.setCurrentRow(0)
        for dark in (False,True):
            palette=QPalette();palette.setColor(QPalette.ColorRole.Window,QColor('#222222' if dark else '#ffffff'));listing.setPalette(palette)
            qapp.processEvents();pixels=listing.viewport().grab().toImage()
            # The selected row retains a yellow interior in either palette.
            color=pixels.pixelColor(12,8)
            assert color.red()>color.blue() and color.green()>color.blue()
        workspace.proof_queue_button.click();assert workspace.inquiry.proof_only.isChecked()
        qapp.processEvents()
        assert len(workspace.rows)==1 and workspace.rows[0]['id']==record.id
        assert workspace.detail.isVisible()
        # In the approved compact layout, evidence warnings belong to the
        # separately selectable work pane rather than the detail pane.
        workspace.workbench.choose(1);qapp.processEvents()
        assert workspace.detail.proof_attention.isVisible()
        data=proof_review.read(store,record.id,identifier)
        proof_review.confirm(store,record,identifier,expected=data['expected_key'],run=data['run_id'],revision=data['file_revision'])
        workspace.refresh();assert workspace.proof_queue_button.text()=='증빙 확인 필요 0건' and not workspace.rows
    finally:workspace.close();workspace.deleteLater();qapp.processEvents()


def test_review_decode_failure_keeps_original_and_manager_usable(qapp,store,tmp_path,monkeypatch):
    from proof_ui import ProofDialog
    import proof_review_ui
    from request_document import RequestError
    path=document(tmp_path);record,identifier=attached(store,path)
    dialog=ProofDialog(store,record,'receipt',ocr_factory=IdleOCR)
    def unreadable(*args,**kwargs):raise RequestError('synthetic decode failure')
    monkeypatch.setattr(proof_review_ui,'BytesDocument',unreadable)
    try:
        dialog.open_review()
        assert dialog.review_dialog is None and '원본은 유지' in dialog.error.text()
        assert proof_review.original(store,record.id,identifier).data==path.read_bytes()
        assert dialog.table.rowCount()==1
    finally:dialog.reject();dialog.deleteLater();qapp.processEvents()


def test_actual_blank_blurred_and_multiple_proofs_keep_separate_results(qapp,store,tmp_path):
    from proof_ocr import ProofOCR
    from PIL import ImageFilter
    first=document(tmp_path)
    bad=tmp_path/'poor.png'
    with Image.open(first) as image:image.resize((300,175)).filter(ImageFilter.GaussianBlur(1.8)).save(bad)
    blank=tmp_path/'blank.png';Image.new('RGB',(500,200),'white').save(blank)
    record=store.save(Shipment(customer='합성 거래처',shipping_company='jiwoo'))
    ids=proof_storage.add(store,record,'statement',[load(p) for p in (first,bad,blank)])
    owner=ProofOCR(store,record.id);owner.enqueue(ids)
    try:
        wait(qapp,lambda:owner.process is not None)
        wait(qapp,lambda:not owner.running)
        for identifier,path in zip(ids,(first,bad,blank)):
            data=proof_review.read(store,record.id,identifier)
            assert data['state']=='ready' and proof_review.original(store,record.id,identifier).data==path.read_bytes()
        last=proof_review.read(store,record.id,ids[-1])
        assert last['comparison']['state']=='확인 필요' and not last['raw']['pages'][0]['words']
        assert proof_review.warning_count(store)==1
    finally:assert owner.shutdown()


def test_manager_and_review_controls_fit_narrow_window(qapp,store,tmp_path):
    from proof_ui import ProofDialog
    from proof_review_ui import ProofReviewDialog
    record,identifier=attached(store,document(tmp_path));ready(store,record,identifier)
    manager=ProofDialog(store,record,'receipt',ocr_factory=IdleOCR)
    review=ProofReviewDialog(store,record.id,identifier)
    try:
        for dialog in (manager,review):
            dialog.resize(640,480);dialog.show();qapp.processEvents()
            assert dialog.width()<=640
            for control in ([manager.review_button,manager.retry_button,manager.stop_button,manager.remove_button] if dialog is manager else [review.confirm_button,review.run_choice]):
                position=control.mapTo(dialog,control.rect().bottomRight())
                assert dialog.rect().contains(position),(control.text() if hasattr(control,'text') else control.accessibleName(),position)
            dialog.hide()
    finally:manager.reject();review.reject();manager.deleteLater();review.deleteLater();qapp.processEvents()
