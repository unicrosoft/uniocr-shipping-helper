"""Actual OCR/review presentation, explicit synthetic storage, no engine changes."""
from dataclasses import asdict,replace
import pytest
from PySide6.QtCore import Qt,QPoint,QRect
from PySide6.QtGui import QImage,QPalette,QFont,QTextCursor
from PySide6.QtWidgets import QDialogButtonBox,QMessageBox,QStyleOptionViewItem,QScrollArea
from PySide6.QtTest import QTest
from conftest import wait
import _uni_ui_library
from uni_ui.design.theme import COLORS as C
from input_probe import synthetic_packet
from request_review import RequestReview,ArchiveViewer
from ocr_review_design import apply_review


@pytest.fixture(autouse=True)
def isolated_hotkey(monkeypatch):
    import ocr_runtime
    from hotkey_settings import hotkey_spec
    class Hotkey:
        def __init__(self,callback,sequence):self.spec=hotkey_spec(sequence);self.registered=False
        def close(self):self.registered=False
    monkeypatch.setattr(ocr_runtime,'GlobalCaptureHotkey',Hotkey)


def settle(app):
    for _ in range(5):app.processEvents();QTest.qWait(20)


def inside(root,w):return root.rect().contains(QRect(w.mapTo(root,QPoint()),w.size()))


def contract(d):
    return dict(outer=d.layout().count(),source_tabs=[d.evidence.tabs.tabText(i)for i in range(d.evidence.tabs.count())],
        sections=[d.tabs.tabText(i)for i in range(d.tabs.count())],left_hidden=d.left_tabs.tabBar().isHidden(),
        input_hidden=d.tabs.tabBar().isHidden(),split=d.review_splitter.count(),stack=d.review_workspace.stack.count(),
        margins=[d.layout().contentsMargins().left(),d.layout().contentsMargins().top(),d.layout().contentsMargins().right(),d.layout().contentsMargins().bottom()],
        spacing=d.layout().spacing(),items=[d.items.horizontalHeaderItem(i).text()for i in range(d.items.columnCount())],
        children=(id(d.evidence),id(d.evidence.view),id(d.review_form),id(d.tabs),id(d.review_assistance)),
        save=d.save_button.text(),folds=[d.editor_layout.dispatch_fold.toggle.text(),d.review_optional.toggle.text()])


@pytest.fixture
def review(qapp,assembled):
    m=assembled();m.host.show();m.host.menu.select('shipping')
    source=synthetic_packet();d=RequestReview(m.store,source,m.shipping)
    m.shipping.request_dialog=d;d.show();settle(qapp)
    yield m,d,source
    if d.dictionary_dialog is not None:d.dictionary_dialog.done(0)
    if d.destination_dialog is not None:d.destination_dialog.done(0)
    d.done(0);m.shipping.request_dialog=None;d.deleteLater();settle(qapp)


@pytest.mark.parametrize('theme',['dark','light'])
def test_page_style_keeps_scene_words_selection_preview_and_global_palette(qapp,assembled,theme):
    m=assembled();m.host.resize(1920,1080);m.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1);m.reveal_ocr();settle(qapp)
    p=m.ocr.ocr_page;source=synthetic_packet();page=source.sources[0].pages[0]
    p.view.set_page(QImage.fromData(page.image),list(page.words));p.view.select([0,1]);p.view.zoom(1.2)
    p.preview.setPlainText('검수 중 원문 123');cursor=p.preview.textCursor();cursor.setPosition(1);cursor.movePosition(QTextCursor.MoveOperation.Right,QTextCursor.MoveMode.KeepAnchor,3);p.preview.setTextCursor(cursor)
    before=(p.view.scene(),tuple(p.view.words),tuple(p.view.polygons),set(p.view.selected),p.view.transform(),p.preview.toPlainText(),p.preview.textCursor().selectedText())
    palette=QPalette(qapp.palette());font=QFont(qapp.font());db=m.store.connection.serialize()
    for _ in range(3):p.apply_common_design()
    settle(qapp)
    assert before==(p.view.scene(),tuple(p.view.words),tuple(p.view.polygons),set(p.view.selected),p.view.transform(),p.preview.toPlainText(),p.preview.textCursor().selectedText())
    assert qapp.palette()==palette and qapp.font()==font and m.store.connection.serialize()==db
    assert p.open_button.font().pixelSize()==18 and p.open_button.height()>=48
    assert p.preview.palette().color(QPalette.ColorRole.Text).name()==C['text'].lower()


@pytest.mark.parametrize('size',[(1920,1080),(640,480)])
def test_page_existing_tool_groups_and_preview_are_reachable_at_both_sizes(qapp,assembled,size):
    m=assembled();h=m.host;h.show();m.reveal_ocr()
    native_wide=size==(1920,1080) and qapp.platformName()=='windows'
    if native_wide:h.showMaximized()
    else:h.resize(*size)
    settle(qapp);p=m.ocr.ocr_page
    groups=[p.tool_panel.flow.itemAt(i).widget()for i in range(p.tool_panel.flow.count())]
    assert len(groups)==9  # Eight OCR groups plus the existing request-registration link.
    if native_wide:assert h.isMaximized() and h.screen().availableGeometry().contains(QRect(h.mapToGlobal(QPoint()),h.size()))
    else:assert (h.width(),h.height())==size
    assert p.view.viewport().height()>=100
    line=p.preview.fontMetrics().height()+2*p.preview.document().documentMargin()
    assert p.preview.viewport().height()>=line
    for w in (p.settings_button,p.copy_button):assert w.isVisible()and inside(h,w)
    if size==(640,480):
        assert p.open_button.font().pixelSize()==16 and p.open_button.height()==36
        assert p.tool_panel.verticalScrollBar().maximum()>0
    else:assert p.open_button.font().pixelSize()==18 and p.open_button.height()==48
    # A later group scrolls into view; order and callback-owning widgets remain.
    p.tool_panel.ensureWidgetVisible(p.review_next);settle(qapp)
    assert p.review_next in p.tool_panel.content.findChildren(type(p.review_next))


def test_file_list_selected_and_active_cues_do_not_reopen_or_reorder_files(qapp,assembled,tmp_path):
    m=assembled();m.host.resize(1920,1080);m.reveal_ocr();p=m.ocr.ocr_page
    files=[str(tmp_path/'합성 긴 요청서 이름 123.png'),str(tmp_path/'다른 합성 요청서.png')]
    p.documents.add_paths(files);p.documents.set_active_path(files[0]);settle(qapp)
    before=p.documents.paths();p.documents.list.setCurrentRow(1)
    p.apply_common_design();settle(qapp)
    assert p.documents.paths()==before and p.documents.active_path==files[0] and m.ocr.path is None
    assert p.documents.list.item(0).font().bold() and not p.documents.list.item(1).font().bold()
    delegate=p.documents.list.itemDelegate();opt=QStyleOptionViewItem();opt.initFrom(p.documents.list)
    assert delegate.paint_font(opt,True).weight()==QFont.Weight.DemiBold
    assert p.documents.list.item(0).toolTip()==files[0]


@pytest.mark.parametrize('theme',['dark','light'])
def test_review_common_display_does_not_change_approved_contract_or_proposal(qapp,review,theme):
    m,d,source=review;before=asdict(d.value());data=m.store.connection.serialize();shape=contract(d)
    m.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    d.evidence.view.select([0]);d.evidence.view.zoom(1.2);scene=d.evidence.view.scene();transform=d.evidence.view.transform()
    for _ in range(2):apply_review(d)
    settle(qapp)
    assert contract(d)==shape and asdict(d.value())==before and d.packet==source
    assert d.evidence.view.scene()is scene and d.evidence.view.transform()==transform and d.evidence.view.selected=={0}
    assert m.store.connection.serialize()==data and not d.assignments
    assert d.evidence.fit_mode=='width' and d.review_workspace.stack.widget(0)is d.review_form
    assert d.property('uniDesignDialogRoot') and d.inputs['customer'].font().pixelSize()==18
    assert d.layout().contentsMargins().left()==10 and d.layout().spacing()==4
    assert d.items.horizontalHeader().required_columns=={0:('품목','')}
    assert d.items.horizontalHeaderItem(0).toolTip()=='품목 · 품목 행이 있을 때 필수'
    assert all(d.items.horizontalHeaderItem(i).toolTip()==d.items.horizontalHeaderItem(i).text()for i in range(1,5))
    assert not d.loading.time_value() and not d.unloading.time_value()


@pytest.mark.parametrize('size',[(1240,820),(936,468)])
def test_review_balanced_source_fixed_save_notes_and_manual_source_focus(qapp,review,size):
    m,d,source=review;d.resize(*size);settle(qapp)
    assert (d.width(),d.height())==size
    assert d.evidence.view.viewport().height()>=200
    actions=d.findChild(QDialogButtonBox);assert actions.parentWidget()is d and inside(d,actions)
    assert d.save_button.height()>=48
    assert d.review_form.rect().contains(d.tabs.geometry())
    d.tabs.setCurrentIndex(3);settle(qapp)
    for field in (d.special,d.memo):
        line=field.fontMetrics().height()+2*field.document().documentMargin()
        assert field.viewport().height()>=line and inside(d.review_form,field)
    value=asdict(d.value());sizes=d.review_splitter.sizes()
    d.review_workspace.focus_button.click();settle(qapp);assert d.review_workspace.source_only
    d.review_workspace.focus_button.click();settle(qapp)
    assert not d.review_workspace.source_only and d.packet==source and asdict(d.value())==value
    assert all(abs(a-b)<=2 for a,b in zip(sizes,d.review_splitter.sizes()))


@pytest.mark.parametrize('theme',['dark','light'])
def test_short_review_scrolls_inactive_pages_without_resizing_or_losing_input(qapp,review,theme):
    m,d,source=review;m.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    d.resize(936,468);settle(qapp)
    d.memo.setPlainText('미저장 메모\n'+('긴 입력 보존 '*100))
    panel=d.calculation_panel;panel.note.setText('계산 사본 메모')
    value=asdict(d.value());database=m.store.connection.serialize()
    assert panel.compact_scroll is not None
    for index in range(d.tabs.count()):
        d.tabs.setCurrentIndex(index);settle(qapp)
        assert (d.width(),d.height())==(936,468)
        assert inside(d,d.save_button) and d.save_button.height()>=48
        page=d.tabs.widget(index)
        if index==1:
            assert page.layout().itemAt(0).widget() is panel.compact_scroll
            assert panel.compact_scroll.verticalScrollBar().maximum()>0
            panel.compact_scroll.ensureWidgetVisible(d.add_item_button);settle(qapp)
            assert inside(d,d.add_item_button) and d.add_item_button.isVisible()
            panel.compact_scroll.ensureWidgetVisible(panel.plan_button);settle(qapp)
            assert inside(d,panel.plan_button) and panel.plan_button.isVisible()
        elif index==2:
            assert isinstance(page,QScrollArea)
            page.ensureWidgetVisible(d.add_task_button);settle(qapp)
            assert inside(d,d.add_task_button) and d.add_task_button.isVisible()
        else:
            assert isinstance(page,QScrollArea)
    for size in ((1240,820),(936,468)):
        d.resize(*size);settle(qapp)
        assert (d.width(),d.height())==size
    assert asdict(d.value())==value and d.packet==source
    assert m.store.connection.serialize()==database


def test_tools_uncertain_navigation_source_and_unsaved_cancel_remain_independent(qapp,review,monkeypatch):
    m,d,source=review;d.memo.setPlainText('저장 전 메모 <원문>');before=asdict(d.value());db=m.store.connection.serialize()
    d.review_tools.toggle.setChecked(True);settle(qapp)
    i=next(i for i,w in enumerate(d.evidence.view.words)if w.text=='합성수신');d.evidence.view.select([i])
    selected=set(d.evidence.view.selected);d.review_assistance.navigate(1);settle(qapp)
    assert d.evidence.view.selected==selected and d.packet==source and asdict(d.value())==before
    d.review_workspace.show_input();settle(qapp)
    monkeypatch.setattr(QMessageBox,'question',lambda *_:QMessageBox.StandardButton.Cancel)
    d.reject();assert d.isVisible() and d.memo.toPlainText()=='저장 전 메모 <원문>'
    assert m.store.connection.serialize()==db and not m.host.menu.select('ocr')


def test_save_failure_retains_manual_fields_and_original_then_explicit_retry(qapp,review,monkeypatch):
    from shipping_store import ShippingError
    m,d,source=review;d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'))
    d.inputs['customer'].setText('검수한 합성 거래처');d.memo.setPlainText('직접 입력한 메모')
    before=asdict(d.value());original=m.store.register_request
    def fail(*a,**k):raise ShippingError('합성 저장 실패 · 입력과 원문은 유지합니다.')
    monkeypatch.setattr(m.store,'register_request',fail);d.save();settle(qapp)
    assert d.saved is None and d.isVisible() and d.save_button.isEnabled() and '합성 저장 실패' in d.error.text()
    assert asdict(d.value())==before and d.packet==source and m.store.list()==[]
    monkeypatch.setattr(m.store,'register_request',original);d.save();settle(qapp)
    saved=m.store.get(d.saved.id);archive=m.store.request_evidence(saved.id)
    assert archive['packet']==source and saved.memo=='직접 입력한 메모' and saved.customer=='검수한 합성 거래처'
    assert saved.items==d.value().items and all(task.state=='pending'for task in saved.tasks)
    assert not saved.loading_time and not saved.unloading_time


def test_archive_initial_and_used_ocr_are_preserved_after_registration(qapp,review):
    m,d,source=review;page=source.sources[0].pages[0]
    initial=replace(page.words[0],text='최초 인식 원문')
    source=replace(source,sources=(replace(source.sources[0],pages=(replace(page,original_words=(initial,)),)),))
    # A separate request uses its own immutable evidence, never edits old OCR.
    other=RequestReview(m.store,source,m.shipping);other.shipping_company.setCurrentIndex(other.shipping_company.findData('jiwoo'))
    other.save();archive=m.store.request_evidence(other.saved.id);other.deleteLater()
    viewer=ArchiveViewer(archive,m.shipping);viewer.show();settle(qapp)
    try:
        assert viewer.property('uniDesignDialogRoot')
        used=viewer.evidence.text.toPlainText();viewer.evidence.mode.setCurrentIndex(1);settle(qapp)
        assert viewer.evidence.text.toPlainText()=='최초 인식 원문' and used!=viewer.evidence.text.toPlainText()
        assert archive['packet']==source
    finally:viewer.done(0);viewer.deleteLater()


@pytest.mark.parametrize('mode',['ocr','shipping'])
def test_standalone_original_ocr_presentation_remains_opt_out(qapp,assembled,mode):
    m=assembled(mode);assert not m.ocr.ocr_page.property('commonOCRDesign')
    assert not hasattr(m.host,'presentation')
