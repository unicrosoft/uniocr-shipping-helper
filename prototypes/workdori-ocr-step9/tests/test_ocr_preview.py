from pathlib import Path
from dataclasses import FrozenInstanceError,replace
import json
import pytest
from PySide6.QtCore import Qt,QEvent,QCoreApplication
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QLabel,QLineEdit,QPushButton,QGridLayout,QApplication,QFileDialog
from PySide6.QtTest import QTest


def contract():return json.loads((Path(__file__).parent/'fixtures/original-contract.json').read_text(encoding='utf-8'))
def pane_for(view,code):return view.reader if code=='N22' else view.review


def layout_contract(layout):
    m=layout.contentsMargins();out={'class':type(layout).__name__,'margins':[m.left(),m.top(),m.right(),m.bottom()],'spacing':layout.spacing(),'children':[]}
    if isinstance(layout,QGridLayout):out.update(horizontal=layout.horizontalSpacing(),vertical=layout.verticalSpacing())
    for i in range(layout.count()):
        item=layout.itemAt(i);widget=item.widget();child=item.layout()
        entry={'stretch':layout.stretch(i)} if hasattr(layout,'stretch') else {'cell':list(layout.getItemPosition(i))}
        if widget is not None:
            entry['widget']=type(widget).__name__
            if isinstance(widget,(QLabel,QPushButton,QLineEdit)):entry['text']=widget.text()
            if widget.layout() is not None:entry['layout']=layout_contract(widget.layout())
        elif child is not None:entry['layout']=layout_contract(child)
        else:entry['spacer']=True
        out['children'].append(entry)
    return out


@pytest.mark.parametrize('code',['N22','N23'])
def test_full_approved_inner_layout_contract_unchanged(page,qapp,code):
    page.show_screen(code);qapp.processEvents();pane=pane_for(page,code);c=contract()[code]
    assert [page.tabs.tabText(i) for i in range(page.tabs.count())]==c['tabs']
    assert layout_contract(pane.layout())==c['layout']
    assert [l.text() for l in pane.findChildren(QLabel)]==c['labels']
    assert [(b.text(),b.isEnabled(),b.toolTip()) for b in pane.findChildren(QPushButton)]==[tuple(b) for b in c['buttons']]


@pytest.mark.parametrize('code',['N22','N23'])
def test_original_field_types_order_values_minimum_and_source_ratio(page,qapp,code):
    page.show_screen(code);qapp.processEvents();pane=pane_for(page,code);c=contract()[code]
    assert list(pane.inputs)==[f['name'] for f in c['fields']]
    for f in c['fields']:
        w=pane.inputs[f['name']]
        assert w.text()==f['value'] and isinstance(w,QLineEdit)==f['editable'] and w.minimumHeight()==f['minimum_height']
    assert [pane.columns.stretch(i) for i in range(2)]==c['source_ratio']
    assert abs(pane.source.width()/pane.target.width()-5/4)<.01
    assert pane.paper.text()==c['source_text'] and int(pane.paper.alignment())==c['source_alignment']
    assert not pane.paper.wordWrap()


def test_review_edits_do_not_replace_source_readonly_fields_or_date_basis(page,qapp):
    page.show_screen('N23');review=page.review;original=page.content;before=page.reader.values();paper=review.paper.text();basis=review.reason.text()
    review.inputs['하차지'].setText('합성 장소 · 상세 주소 확인 필요');review.inputs['수량'].setText('수량 미정');review.inputs['상차일'].setText('확인 필요')
    assert page.review_values()['하차지']=='합성 장소 · 상세 주소 확인 필요'
    assert page.reader.values()==before and review.paper.text()==paper and review.reason.text()==basis and page.content==original
    assert not review.register.isEnabled() and not review.destination.isEnabled() and not review.copy.isEnabled()


def test_tab_and_screen_changes_keep_same_input_objects_drafts_and_selection(page,qapp):
    page.show_screen('N23');field=page.review.inputs['거래처'];field.setText('탭 이동 후에도 유지할 합성 입력');field.setSelection(3,6)
    selection=(field.selectionStart(),field.selectedText());assert selection==(3,field.text()[3:9])
    for _ in range(10):page.show_screen('N22');page.show_screen('N23')
    qapp.processEvents()
    assert page.review.inputs['거래처'] is field and field.text()=='탭 이동 후에도 유지할 합성 입력'
    assert (field.selectionStart(),field.selectedText())==selection
    assert page.tabs.currentIndex()==1 and page.current_code=='N23'


def test_keyboard_tab_flow_and_plain_text_entry(page,qapp):
    page.show_screen('N23');fields=list(page.review.inputs.values());fields[0].setFocus();qapp.processEvents()
    for i,field in enumerate(fields):
        assert field.hasFocus()
        if i<len(fields)-1:QTest.keyClick(field,Qt.Key.Key_Tab);qapp.processEvents()
    text='한글 English １２３ <b>사용자 입력</b>'
    fields[-1].setText(text);assert fields[-1].text()==text and fields[-1].toolTip()==text


@pytest.mark.parametrize('code',['N22','N23'])
def test_inactive_actions_cannot_open_files_clipboard_or_register(page,qapp,monkeypatch,code):
    def forbidden(*_):raise AssertionError('A preview action reached the system')
    monkeypatch.setattr(QApplication,'clipboard',forbidden);monkeypatch.setattr(QFileDialog,'getOpenFileName',forbidden)
    page.show_screen(code);pane=pane_for(page,code);before=pane.values();source=pane.paper.text()
    for b in pane.findChildren(QPushButton):
        assert not b.isEnabled();b.click();QTest.mouseClick(b,Qt.MouseButton.LeftButton)
    qapp.processEvents();assert pane.values()==before and pane.paper.text()==source
    assert len(qapp.topLevelWidgets())>=1


def test_unknown_time_range_not_completed_or_included_in_new_fields(page):
    for pane in (page.reader,page.review):
        assert pane.values()['상차일']=='확인 필요' and pane.values()['하차일']=='미정'
        assert '임의 확정하지 않음' in pane.reason.text() and list(pane.inputs)==['거래처','하차지','상차일','하차일','품목','수량']
        assert '출고일  11/19' in pane.paper.text() and '2026' not in pane.values()['상차일']


def test_very_long_review_text_preserved_and_tooltip_is_current(page,qapp):
    page.show_screen('N23');field=page.review.inputs['품목'];text='긴 합성 품목명 · 한글·English 1234567890 '*40
    field.setText(text);field.setCursorPosition(len(text));qapp.processEvents()
    assert field.text()==text and field.toolTip()==text and page.review_values()['품목']==text
    field.clear();assert field.toolTip()=='' and field.text()=='' and page.content.fields[4][1]=='합성 종이컵 A'


def test_common_style_preserves_layout_and_disabled_legibility(page,qapp):
    page.show_screen('N23');qapp.processEvents();p=page.review
    assert p.inputs['거래처'].font().family()=='Pretendard' and p.inputs['거래처'].font().pixelSize()==18
    assert p.paper.font().pixelSize()==24 and p.reason.property('role')=='warning'
    for b in p.findChildren(QPushButton):assert b.height()>=48
    assert p.grid.horizontalSpacing()==28 and p.grid.verticalSpacing()==10 and p.columns.spacing()==22
    assert p.copy.geometry().bottom()<=p.copy.parentWidget().height()


def test_repeat_style_and_navigation_do_not_rebuild_or_duplicate_inner_parts(page,qapp):
    from uni_ui.design import apply_design
    before=(page.reader,page.review);fields=tuple(page.review.inputs.values())
    for _ in range(6):apply_design(page);page.show_screen('N23');page.show_screen('N22');qapp.processEvents()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    assert (page.reader,page.review)==before and tuple(page.review.inputs.values())==fields
    assert len(page.findChildren(QLineEdit))==6 and len(page.findChildren(QPushButton))==12


def test_empty_display_content_remains_empty_and_inactive(qapp):
    from ocr_preview_ui import PreviewContent,OcrPreviewWorkspace
    view=OcrPreviewWorkspace(PreviewContent('',(),''));view.show();qapp.processEvents()
    try:
        assert view.review_values()=={} and view.reader.paper.text()=='' and view.review.reason.text()==''
        assert not any(b.isEnabled() for b in view.findChildren(QPushButton))
    finally:view.hide();view.deleteLater();qapp.processEvents()


def test_preview_content_is_immutable_and_no_global_font_or_palette_change(qapp):
    from ocr_preview_ui import OcrPreviewWorkspace
    from fixtures import synthetic_content
    content=synthetic_content();palette=QPalette(qapp.palette());font=qapp.font().toString();v=OcrPreviewWorkspace(content)
    try:
        with pytest.raises(FrozenInstanceError):content.source_text='overwrite'
        assert qapp.palette()==palette and qapp.font().toString()==font
    finally:v.deleteLater();qapp.processEvents()


def test_actual_preview_window_selector_state_geometry_and_fresh_instance(qapp):
    from app import PreviewWindow
    w=PreviewWindow();w.resize(1920,1009);w.show();qapp.processEvents()
    try:
        w.selector.setCurrentIndex(1);field=w.page.review.inputs['하차지'];field.setText('합성 수정 값')
        w.selector.setCurrentIndex(0);w.page.tabs.setCurrentIndex(1);qapp.processEvents()
        assert w.selector.currentData()=='N23' and field.text()=='합성 수정 값' and w.size().toTuple()==(1920,1009)
        for widget in (w.page.review.register,w.page.review.copy,w.page.review.destination):
            assert widget.isVisible() and widget.mapTo(w,widget.rect().bottomRight()).y()<w.height()
        other=PreviewWindow()
        try:assert other.page.review_values()['하차지']=='선택 원문을 직접 지정'
        finally:other.deleteLater()
    finally:w.close();w.deleteLater();qapp.processEvents()
