"""Row identity, original coordinates, copy semantics and read-only review navigation."""
from qa_company import synthetic_companies,selected_review
from copy import deepcopy
from dataclasses import replace,asdict
import hashlib
import pytest
from PySide6.QtCore import Qt,QPointF
from PySide6.QtTest import QTest
from core import Word,selection_text
from row_location import locate_row
from request_split import classify_many
from request_review import RequestReview,ArchiveViewer
from test_request_split import dispatch_form,pairs
from test_request_document import packet
from test_daily_intake import window,intake
from test_app import qapp,pump


@pytest.mark.parametrize('row',[0,1,2,3])
def test_saved_row_resolves_correct_band_not_neighbors_or_total(row):
    data=dispatch_form();drafts=classify_many(data);before=deepcopy(data)
    loc=locate_row(data,drafts[row].row_scope)
    assert loc and loc.row==row+1 and loc.row_count==4 and data==before
    _,top,_,bottom=loc.box
    assert top<=213+100*row<=bottom
    assert all(not top<=213+100*j<=bottom for j in range(5) if j!=row)


def test_no_grid_has_finite_bounded_fallback_without_claiming_other_row():
    data=dispatch_form(grid=False);drafts=classify_many(data)
    loc=locate_row(data,drafts[-1].row_scope)
    assert loc and 0<=loc.box[1]<513<loc.box[3]<=data.sources[0].pages[0].height
    assert not loc.box[1]<=613<=loc.box[3]


@pytest.mark.parametrize('patch',[
    {'source_id':'0'*32},{'page':999},{'quantity_words':[999999]},
    {'table_words':[0]},{'row':1},{'row_count':99},{'quantity_words':[]},
    {'quantity_words':[True]},{'page':True}])
def test_missing_or_inconsistent_row_is_never_guessed_from_ordinal(patch):
    data=dispatch_form();scope={**classify_many(data)[2].row_scope,**patch}
    assert locate_row(data,scope) is None


def multi_page():
    data=dispatch_form();page=data.sources[0].pages[0]
    return replace(data,sources=(replace(data.sources[0],pages=(page,replace(page,index=1))),))


def open_row(window,qapp,*,data=None,index=6):
    data=data or multi_page();saved=window.store.register_requests(synthetic_companies(pairs(data)))
    record=saved[index];archive=window.store.request_evidence(record.id)
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive))
    dialog.show();QTest.qWait(25);qapp.processEvents()
    return dialog,record,archive


def test_review_opens_second_page_third_row_without_selecting_or_writing(window,qapp,monkeypatch):
    import core
    monkeypatch.setattr(core.LocalOCR,'__init__',lambda *a,**k:(_ for _ in ()).throw(AssertionError('OCR must not run')))
    dialog,record,archive=open_row(window,qapp)
    before=hashlib.sha256(window.store.path.read_bytes()).hexdigest();values=asdict(window.store.get(record.id))
    try:
        focus=dialog.evidence.row_focus
        assert dialog.evidence.page_refs[dialog.evidence.pages.currentIndex()][1].index==1
        assert focus.location.row==3 and '2쪽' in focus.label.text() and '3/4행' in focus.label.text()
        assert focus.marker is not None and focus.marker.acceptedMouseButtons()==Qt.MouseButton.NoButton
        assert not dialog.evidence.view.selected
        assert dialog.evidence.view.viewport().rect().contains(dialog.evidence.view.mapFromScene(focus.marker.rect().center()))
        assert window.store.request_evidence(record.id)==archive and asdict(window.store.get(record.id))==values
    finally:dialog.reject();dialog.deleteLater();qapp.processEvents()
    assert hashlib.sha256(window.store.path.read_bytes()).hexdigest()==before


def test_other_page_clears_marker_and_return_preserves_current_mode(window,qapp):
    dialog,record,archive=open_row(window,qapp)
    try:
        pane=dialog.evidence;focus=pane.row_focus
        pane.pages.setCurrentIndex(0);qapp.processEvents()
        assert focus.marker is None and '다른 페이지' in focus.label.text()
        pane.mode.setCurrentIndex(pane.mode.findData(1))
        QTest.mouseClick(focus.jump_button,Qt.MouseButton.LeftButton);QTest.qWait(20)
        assert pane.pages.currentIndex()==1 and pane.mode.currentData()==1 and focus.marker is not None
        assert '다른 페이지' not in focus.label.text()
        pane.tabs.setCurrentIndex(1);QTest.mouseClick(focus.jump_button,Qt.MouseButton.LeftButton)
        assert pane.tabs.currentIndex()==0
        assert window.store.request_evidence(record.id)==archive
    finally:dialog.done(0);dialog.deleteLater()


def test_focus_button_never_changes_copy_selection_fields_or_clipboard(window,qapp):
    dialog,record,archive=open_row(window,qapp)
    try:
        pane=dialog.evidence;scope=archive['classification']['row_scope'];i=scope['quantity_words'][0]
        before=asdict(dialog.value());pane.view.select([i]);pane.view.zoom(2)
        window.copy_text('합성 클립보드 유지');pump(qapp,lambda:qapp.clipboard().text()=='합성 클립보드 유지')
        QTest.mouseClick(pane.row_focus.jump_button,Qt.MouseButton.LeftButton)
        assert pane.view.selected=={i} and qapp.clipboard().text()=='합성 클립보드 유지'
        assert asdict(dialog.value())==before
        pane.view.setFocus();qapp.processEvents();QTest.keyClick(pane.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==pane.view.words[i].text)
    finally:dialog.done(0);dialog.deleteLater()


def test_marker_allows_double_click_and_drag_original_copy(window,qapp):
    dialog,record,archive=open_row(window,qapp)
    try:
        pane=dialog.evidence;i=archive['classification']['row_scope']['quantity_words'][0]
        point=pane.view.mapFromScene(pane.view.polygons[i].boundingRect().center())
        QTest.mouseDClick(pane.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
        pump(qapp,lambda:qapp.clipboard().text()==pane.view.words[i].text)
        assert pane.row_focus.marker is not None
        polygon=pane.view.polygons[i].boundingRect().adjusted(-2,-2,2,2)
        QTest.mousePress(pane.view.viewport(),Qt.MouseButton.LeftButton,pos=pane.view.mapFromScene(polygon.topLeft()))
        QTest.mouseMove(pane.view.viewport(),pane.view.mapFromScene(polygon.bottomRight()),delay=10)
        QTest.mouseRelease(pane.view.viewport(),Qt.MouseButton.LeftButton,pos=pane.view.mapFromScene(polygon.bottomRight()))
        window.copy_text('합성 드래그 복사 대기');pump(qapp,lambda:qapp.clipboard().text()=='합성 드래그 복사 대기')
        pane.view.setFocus();QTest.keyClick(pane.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        expected=selection_text([pane.view.words[j] for j in pane.view.selected])
        assert i in pane.view.selected and expected
        pump(qapp,lambda:qapp.clipboard().text()==expected)
    finally:dialog.done(0);dialog.deleteLater()


def test_original_ocr_with_different_indices_keeps_geometric_focus_and_raw_copy(window,qapp):
    data=dispatch_form();page=data.sources[0].pages[0]
    original=Word('1O',((670,400),(705,400),(705,426),(670,426)),0,0,.9)
    page=replace(page,original_words=(original,));data=replace(data,sources=(replace(data.sources[0],pages=(page,)),))
    dialog,record,archive=open_row(window,qapp,data=data,index=2)
    try:
        pane=dialog.evidence;box=pane.row_focus.location.box
        pane.mode.setCurrentIndex(pane.mode.findData(1));QTest.qWait(15)
        assert len(pane.view.words)==1 and not pane.view.selected and pane.row_focus.location.box==box
        pane.view.select([0]);pane.copy_selection();pump(qapp,lambda:qapp.clipboard().text()=='1O')
        assert window.store.request_evidence(record.id)==archive
    finally:dialog.done(0);dialog.deleteLater()


def test_regular_request_has_no_row_annotation(window,qapp):
    r=intake(window.store,packet(['거래처: 가상 일반']));archive=window.store.request_evidence(r.id)
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=r,archive=archive))
    try:
        dialog.show();qapp.processEvents();assert dialog.evidence.row_focus is None
    finally:dialog.done(0);dialog.deleteLater()


def test_image_copy_shortcut_is_available_for_regular_review_without_hijacking_fields(window,qapp):
    r=intake(window.store,packet(['거래처: 가상 일반']));archive=window.store.request_evidence(r.id)
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=r,archive=archive))
    try:
        dialog.show();qapp.processEvents()
        dialog.evidence.view.select([1]);dialog.evidence.view.setFocus()
        window.copy_text('합성 복사 대기');pump(qapp,lambda:qapp.clipboard().text()=='합성 복사 대기')
        QTest.keyClick(dialog.evidence.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='가상')
        dialog.inputs['customer'].setText('합성 입력 필드');dialog.inputs['customer'].selectAll();dialog.inputs['customer'].setFocus()
        QTest.keyClick(dialog.inputs['customer'],Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='합성 입력 필드')
    finally:dialog.done(0);dialog.deleteLater()


def test_unresolved_validly_typed_scope_keeps_manual_review_available(window,qapp):
    saved=window.store.register_requests(synthetic_companies(pairs(dispatch_form())));r=saved[0]
    archive=deepcopy(window.store.request_evidence(r.id));archive['classification']['row_scope']['quantity_words']=[99999]
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=r,archive=archive))
    try:
        dialog.show();qapp.processEvents();focus=dialog.evidence.row_focus
        assert focus.location is None and focus.marker is None and not focus.jump_button.isEnabled()
        assert '확인 필요' in focus.label.text() and dialog.evidence.copy_button.isEnabled()
        assert asdict(window.store.get(r.id))==asdict(r)
    finally:dialog.done(0);dialog.deleteLater()


def test_identical_page_numbers_in_multiple_files_use_saved_source_identity(window,qapp):
    first=dispatch_form();second=dispatch_form()
    data=replace(first,sources=first.sources+second.sources)
    dialog,record,archive=open_row(window,qapp,data=data,index=6)
    try:
        pane=dialog.evidence;scope=archive['classification']['row_scope']
        assert pane.pages.currentIndex()==1 and pane.page_refs[1][0].id==scope['source_id']
        assert pane.row_focus.location.page==0 and pane.row_focus.location.row==3
    finally:dialog.done(0);dialog.deleteLater()


def test_read_only_original_viewer_uses_same_saved_row_without_storage_changes(window,qapp):
    saved=window.store.register_requests(synthetic_companies(pairs(multi_page())));archive=window.store.request_evidence(saved[6].id)
    before=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
    dialog=ArchiveViewer(archive,window)
    try:
        dialog.show();QTest.qWait(20)
        assert dialog.evidence.pages.currentIndex()==1 and dialog.evidence.row_focus.location.row==3
        assert dialog.evidence.row_focus.marker is not None
    finally:dialog.accept();dialog.deleteLater();qapp.processEvents()
    assert hashlib.sha256(window.store.path.read_bytes()).hexdigest()==before
