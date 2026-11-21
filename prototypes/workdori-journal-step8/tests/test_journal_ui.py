from pathlib import Path
from dataclasses import replace
import json
import pytest
from PySide6.QtCore import Qt,QDate,QEvent,QCoreApplication
from PySide6.QtGui import QPalette,QFont
from PySide6.QtWidgets import QPushButton,QAbstractItemView,QStyleOptionViewItem
from PySide6.QtTest import QTest
from uni_ui.design import RowDelegate


def contract():return json.loads((Path(__file__).parent/'fixtures/original-contract.json').read_text(encoding='utf-8'))
def values(t):return [[t.item(r,c).text() for c in range(t.columnCount())] for r in range(t.rowCount())]
def prompt_contract(d,c):
    assert d.windowTitle()==c['title'] and d.message.text()==c['body']
    assert [(k,b.text()) for k,b in d.buttons.items()]==[tuple(a) for a in c['actions']]


def test_existing_activity_values_counters_actions_and_copy_meaning(page):
    view,ports=page;a=view.activity;c=contract()
    assert [view.tabs.tabText(i) for i in range(2)]==c['tabs']
    assert [(b.text(),b.isEnabled()) for b in a.findChildren(QPushButton) if b.isVisibleTo(a)]==[tuple(x) for x in c['buttons']]
    assert [a.listing.horizontalHeaderItem(i).text() for i in range(3)]==c['logs']['headers']
    assert values(a.listing)==c['logs']['rows']
    assert [(card.layout().itemAt(0).widget().text(),number.text()) for card,number in a.values]==[tuple(x) for x in c['counts']]
    assert a.count.text()==c['log_count'] and a.detail.toPlainText()==c['detail_initial']
    assert a.date.date().toString('yyyy-MM-dd')==c['date']
    assert a.state.text()==c['comment_state'] and a.comment.placeholderText()==c['comment_placeholder']
    assert '배차 확정 아님' in a.listing.item(1,2).text() and ports.comments=={}
    assert a.listing.editTriggers()==QAbstractItemView.EditTrigger.NoEditTriggers and a.detail.isReadOnly() and not a.comment.isReadOnly()


def test_log_selection_expand_collapse_and_keyboard_do_not_write(page,qapp):
    view,ports=page;a=view.activity;before=ports.rows
    a.listing.setCurrentCell(1,1);a.expand.click();qapp.processEvents()
    assert a.detail.toPlainText()==contract()['detail_selected'] and a.expand.text()==contract()['detail_button_open']
    assert a.detail.isVisible() and not view.comment_dirty and ports.comments=={}
    QTest.keyClick(a.listing,Qt.Key.Key_Down);assert ports.rows[2].detail in a.detail.toPlainText()
    a.expand.click();assert not a.detail.isVisible() and a.expand.text()=='선택 기록 상세 펼치기' and ports.rows==before


def test_explicit_comment_save_is_separate_from_auto_rows_and_can_be_blank(page):
    view,ports=page;a=view.activity;before=ports.rows
    text='  합성 코멘트 첫 줄\n둘째 줄 <b>원문 그대로</b>  '
    a.comment.setPlainText(text);assert view.comment_dirty and not ports.comments
    a.save.click();assert not view.comment_dirty and ports.comment('2026-11-19')==text and ports.rows==before
    assert a.state.text()==contract()['saved_state']
    a.comment.clear();a.save.click();assert ports.comment('2026-11-19')=='' and ports.rows==before


def test_comment_text_change_keeps_existing_dirty_semantics(page):
    view,_=page;a=view.activity;a.comment.setPlainText('합성');a.comment.clear()
    assert view.comment_dirty and a.state.text()=='미저장 코멘트 · 이동 전 확인'


@pytest.mark.parametrize('cancel',['continue','escape','x'])
def test_date_change_guard_cancel_keeps_date_input_selection_and_scroll(page,qapp,cancel):
    view,ports=page;a=view.activity;a.listing.setCurrentCell(7,1);a.listing.verticalScrollBar().setValue(a.listing.verticalScrollBar().maximum());scroll=a.listing.verticalScrollBar().value()
    a.comment.setPlainText('변경 전 보호');a.date.setDate(QDate(2026,11,18));qapp.processEvents();d=view.dialog
    prompt_contract(d,contract()['date_guard']);assert a.date.date()==QDate(2026,11,19)
    if cancel=='continue':d.buttons['continue'].click()
    elif cancel=='escape':QTest.keyClick(d,Qt.Key.Key_Escape)
    else:d.findChild(QPushButton,'closeDialog').click()
    qapp.processEvents();assert view.dialog is None and view.loaded=='2026-11-19' and a.comment.toPlainText()=='변경 전 보호'
    assert a.listing.currentRow()==7 and a.listing.verticalScrollBar().value()==scroll and not ports.comments


def test_date_save_and_move_then_return_restores_only_saved_comment(page,qapp):
    view,ports=page;a=view.activity;rows=ports.rows;a.comment.setPlainText('19일 합성 입력')
    a.date.setDate(QDate(2026,11,18));view.dialog.buttons['save'].click();qapp.processEvents()
    assert view.loaded=='2026-11-18' and a.listing.rowCount()==0 and a.comment.toPlainText()=='' and not view.comment_dirty
    assert all(number.text()=='0건' for _,number in a.values) and a.count.text().startswith('가상 이벤트 0건')
    assert a.detail.toPlainText()=='이 날짜의 가상 업무 기록이 없습니다.'
    a.comment.setPlainText('18일 입력');a.save.click();a.date.setDate(QDate(2026,11,19));qapp.processEvents()
    assert a.comment.toPlainText()=='19일 합성 입력' and a.listing.rowCount()==9 and ports.rows==rows
    assert a.listing.currentRow()==-1 and a.listing.verticalScrollBar().value()==0
    assert ports.comment('2026-11-18')=='18일 입력'


@pytest.mark.parametrize('operation',['direct','date','leave','close'])
def test_write_failure_keeps_input_and_does_not_execute_transition(page,qapp,monkeypatch,operation):
    view,ports=page;a=view.activity;a.comment.setPlainText('저장 실패 후 보존\n전체 본문');before=ports.rows;called=[]
    def fail(*_):raise OSError('Do not display internal paths or diagnostics')
    monkeypatch.setattr(ports,'save_comment',fail)
    if operation=='direct':a.save.click()
    else:
        if operation=='date':a.date.setDate(QDate(2026,11,18))
        elif operation=='leave':view.request_leave(lambda:called.append(True))
        else:view.request_close(lambda:called.append(True))
        view.dialog.buttons['save'].click()
    qapp.processEvents()
    assert view.dialog is None and view.comment_dirty and view.loaded=='2026-11-19' and a.date.date()==QDate(2026,11,19)
    assert a.comment.toPlainText()=='저장 실패 후 보존\n전체 본문' and ports.comments=={} and ports.rows==before and not called
    assert view.error.isVisible() and '입력 내용은 유지' in view.error.text() and 'internal' not in view.error.text()


def test_failed_write_can_retry_without_editing_text(page,qapp,monkeypatch):
    view,ports=page;a=view.activity;save=ports.save_comment;a.comment.setPlainText('재시도할 입력')
    def fail(*_):raise OSError('Synthetic failure')
    monkeypatch.setattr(ports,'save_comment',fail);a.save.click();assert view.comment_dirty
    monkeypatch.setattr(ports,'save_comment',save);a.save.click()
    assert ports.comment(view.loaded)=='재시도할 입력' and not view.comment_dirty and not view.error.isVisible()


@pytest.mark.parametrize('which',['snapshot','comment','different_day'])
def test_read_failure_restores_current_date_and_previous_ui(page,qapp,monkeypatch,which):
    view,ports=page;a=view.activity;a.comment.setPlainText('이미 보관한 입력');a.save.click();a.listing.setCurrentCell(2,1);original=values(a.listing)
    if which=='different_day':monkeypatch.setattr(ports,'snapshot',lambda day:replace(ports.__class__.snapshot(ports,day),day='2020-01-01'))
    else:
        def fail(*_):raise OSError('Do not reveal details')
        monkeypatch.setattr(ports,which,fail)
    a.date.setDate(QDate(2026,11,18));qapp.processEvents()
    assert view.loaded=='2026-11-19' and a.date.date()==QDate(2026,11,19) and a.comment.toPlainText()=='이미 보관한 입력'
    assert values(a.listing)==original and a.listing.currentRow()==2 and '현재 날짜와 입력 내용은 유지' in view.error.text()


def test_duplicate_transition_does_not_replace_existing_guard(page,qapp):
    view,ports=page;a=view.activity;a.comment.setPlainText('보호');called=[]
    view.request_leave(lambda:called.append('first'));d=view.dialog
    view.request_close(lambda:called.append('second'));a.date.setDate(QDate(2026,12,1))
    assert view.dialog is d and a.date.date()==QDate(2026,11,19)
    d.buttons['save'].click();qapp.processEvents();assert called==['first'] and ports.comment(view.loaded)=='보호'


def test_manual_preview_original_values_disabled_actions_independent_date_and_draft(page,qapp):
    view,ports=page;view.tabs.setCurrentIndex(1);qapp.processEvents();m=view.manual;c=contract()['manual']
    assert [(b.text(),b.isEnabled()) for b in m.findChildren(QPushButton)]==[tuple(x) for x in c['buttons']]
    assert values(m.listing)==c['table']['rows'] and m.body.toPlainText()==c['body'] and m.body.isReadOnly()==c['read_only']
    assert m.date.date().toString('yyyy-MM-dd')==c['date']
    m.body.setPlainText('직접 작성 시안의 임시 입력');m.date.setDate(QDate(2026,11,18));m.listing.setCurrentCell(1,0)
    view.tabs.setCurrentIndex(0);assert view.activity.date.date()==QDate(2026,11,19)
    view.tabs.setCurrentIndex(1);assert m.body.toPlainText()=='직접 작성 시안의 임시 입력' and not ports.comments
    assert not m.save.isEnabled() and not m.delete.isEnabled() and not m.new.isEnabled()


def test_internal_tabs_retain_comment_detail_and_selection_without_auto_save(page,qapp):
    view,ports=page;a=view.activity;a.comment.setPlainText('탭 사이 입력');a.listing.setCurrentCell(8,2);a.expand.click();qapp.processEvents()
    detail=a.detail.toPlainText();view.tabs.setCurrentIndex(1);view.tabs.setCurrentIndex(0);qapp.processEvents()
    assert a.comment.toPlainText()=='탭 사이 입력' and a.listing.currentRow()==8 and a.detail.toPlainText()==detail and a.detail.isVisible()
    assert not ports.comments and view.comment_dirty


def test_selection_weight_layout_fonts_and_fixed_controls(page,qapp):
    view,_=page;a=view.activity;a.expand.click();qapp.processEvents();before=[a.listing.columnWidth(i) for i in range(3)]
    a.listing.setCurrentCell(4,1);a.listing.viewport().update();qapp.processEvents()
    assert before==[a.listing.columnWidth(i) for i in range(3)] and isinstance(a.listing.itemDelegate(),RowDelegate)
    assert a.listing.itemDelegate().paint_font(QStyleOptionViewItem(),True).weight()==QFont.Weight.DemiBold
    for control in (a.date,a.save,a.expand,view.manual.date,view.manual.save,view.manual.delete):assert control.height()>=48
    assert a.comment.font().pixelSize()==18 and a.detail.font().pixelSize()==18
    assert a.save.geometry().bottom()<a.save.parentWidget().height() and a.expand.geometry().bottom()<a.expand.parentWidget().height()


def test_long_comments_and_details_scroll_without_truncating_caller_values(page,qapp):
    view,ports=page;a=view.activity;text='긴 합성 코멘트\n'*150;a.comment.setPlainText(text);a.save.click()
    ports.rows=(replace(ports.rows[0],summary='긴 제목 '*60,detail='긴 근거 본문\n'*150),)+ports.rows[1:]
    view.load_day(view.loaded);a.listing.setCurrentCell(0,1);a.expand.click();qapp.processEvents()
    assert a.comment.toPlainText()==text and ports.comment(view.loaded)==text
    assert a.listing.item(0,2).toolTip()==ports.rows[0].summary and ports.rows[0].detail in a.detail.toPlainText()
    assert a.comment.verticalScrollBar().maximum()>0 and a.detail.verticalScrollBar().maximum()>0
    assert a.save.isVisible() and a.expand.isVisible()


def test_repeated_date_load_does_not_create_extra_summary_cards(page,qapp):
    view,ports=page;a=view.activity
    for _ in range(6):a.date.setDate(QDate(2026,11,18));a.date.setDate(QDate(2026,11,19));qapp.processEvents()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    assert a.card_layout.count()==6 and len(a.values)==6 and len(a.rows)==9 and ports.comments=={}


def test_host_leave_return_and_window_close_guards(qapp):
    from app import PreviewWindow
    w=PreviewWindow();w.show();qapp.processEvents();v=w.page;a=v.activity
    try:
        a.comment.setPlainText('외부 이동 보호');w.leave.click();prompt_contract(v.dialog,contract()['leave_guard']);v.dialog.buttons['continue'].click();qapp.processEvents()
        assert w.pages.currentIndex()==0 and v.comment_dirty
        w.leave.click();v.dialog.buttons['save'].click();qapp.processEvents();assert w.pages.currentIndex()==1
        w.back.click();assert a.comment.toPlainText()=='외부 이동 보호' and not v.comment_dirty
        a.comment.setPlainText('종료 전 보존');w.close();prompt_contract(v.dialog,contract()['close_guard'])
        QTest.keyClick(v.dialog,Qt.Key.Key_Escape);qapp.processEvents();assert w.isVisible() and a.comment.toPlainText()=='종료 전 보존'
        w.close();v.dialog.buttons['save'].click();qapp.processEvents();assert not w.isVisible() and w.ports.comment(v.loaded)=='종료 전 보존'
    finally:
        if v.dialog is not None:v.dialog.done(0)
        v.comment_dirty=False;w.hide();w.deleteLater();qapp.processEvents()


def test_no_global_palette_font_change_or_persistence(qapp):
    from journal_ui import JournalWorkspace
    from memory_demo import MemoryJournalPorts
    palette=QPalette(qapp.palette());font=qapp.font().toString();ports=MemoryJournalPorts();v=JournalWorkspace(ports)
    try:
        ports.save_comment('2026-11-19','메모리 보관')
        assert MemoryJournalPorts().comment('2026-11-19')=='' and qapp.palette()==palette and qapp.font().toString()==font
    finally:v.deleteLater();qapp.processEvents()


def test_expanded_detail_and_failure_fit_native_client_height(qapp,monkeypatch):
    from app import PreviewWindow
    w=PreviewWindow();w.resize(1920,1009);w.show();qapp.processEvents();v=w.page;a=v.activity
    try:
        a.expand.click();a.comment.setPlainText('저장 실패 후 보존')
        def fail(*_):raise OSError('Synthetic failure')
        monkeypatch.setattr(w.ports,'save_comment',fail);a.save.click();qapp.processEvents()
        assert w.size().toTuple()==(1920,1009)
        assert v.error.isVisible() and a.comment.toPlainText()=='저장 실패 후 보존'
        for widget in (a.save,a.expand,v.error):
            bottom=widget.mapTo(w,widget.rect().bottomRight()).y()
            assert bottom<w.height() and widget.isVisible()
        v.tabs.setCurrentIndex(1);qapp.processEvents();assert w.size().toTuple()==(1920,1009)
    finally:v.comment_dirty=False;w.hide();w.deleteLater();qapp.processEvents()
