from copy import deepcopy
from datetime import date
import sys
import pytest
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QPushButton
from preview import PreviewWindow,MovementEditor,SourcePicker,AJForm,Prompt
from model import PreviewState,ProposalError,integer


def respond(text):
    timer=QTimer();timer.setInterval(10)
    def click():
        d=QApplication.activeModalWidget()
        if isinstance(d,Prompt):
            b=next((b for b in d.findChildren(QPushButton) if b.text()==text),None)
            if b is not None:QTest.mouseClick(b,Qt.MouseButton.LeftButton)
    timer.timeout.connect(click);timer.start();return timer


def test_scope_and_unknown_are_not_cross_company_or_cross_size_totals():
    s=PreviewState();assert s.totals('a')['balance']==12 and s.totals('b')['balance']==18
    assert s.summary()==dict(known=30,unknown=1)
    assert s.summary(size='1200×1000')==dict(known=8,unknown=0)
    assert s.summary(company='합성 우리 업체 B')==dict(known=7,unknown=0)


def test_explicit_zero_opening_is_different_from_unregistered():
    s=PreviewState();assert s.totals('c')['balance'] is None
    s.save('c','2026-11-01','opening','0')
    assert s.totals('c')['balance']==0 and s.summary()==dict(known=30,unknown=0)
    with pytest.raises(ProposalError):s.save('c','2026-11-02','opening','2')


def test_unknown_opening_blocks_movements_without_creating_zero():
    s=PreviewState();before=deepcopy(s.events)
    with pytest.raises(ProposalError,match='미등록'):s.save('c','2026-11-19','out','5')
    assert s.events==before and s.totals('c')['balance'] is None


@pytest.mark.parametrize('raw',['','미정','2.5','2박스+3','-1','１２','1,000'])
def test_unclear_count_never_becomes_zero_or_parsed_guess(raw):
    with pytest.raises(ProposalError):integer(raw)


def test_negative_and_retroactive_negative_block_without_mutation():
    s=PreviewState();before=deepcopy(s.events)
    with pytest.raises(ProposalError,match='음수'):s.save('a','2026-11-19','return','20')
    with pytest.raises(ProposalError,match='2026.11.10'):s.save('a','2026-11-10','return','12')
    assert s.events==before and s.history==[]


def test_same_day_projection_uses_day_end_and_correction_keeps_old_history():
    s=PreviewState();s.save('a','2026-11-19','out','3');s.save('a','2026-11-19','return','15')
    assert s.totals('a')['balance']==0
    s.events.reverse();assert s.totals('a')['balance']==0
    baseline=next(e for e in s.events if e['account']=='b' and e['kind']=='opening')
    s.save('b','2026-11-01','opening','21',note='합성 정정',replace_id=baseline['id'])
    assert s.totals('b')['balance']==19
    assert s.history[-1]['before']['quantity']==20 and s.history[-1]['after']['quantity']==21


def test_reducing_opening_checks_future_days_and_keeps_previous_version():
    s=PreviewState();baseline=next(e for e in s.events if e['account']=='b' and e['kind']=='opening');before=deepcopy(s.events)
    with pytest.raises(ProposalError,match='2026.11.18'):s.save('b','2026-11-01','opening','0',replace_id=baseline['id'])
    assert s.events==before


def test_aj_review_and_actual_confirmation_never_post_kpp_or_rewrite_ocr():
    s=PreviewState();before=deepcopy(s.events);s.confirm_aj('11');s.confirm_aj('11',actual=True)
    assert s.aj['written']==12 and s.aj['ocr']==10 and s.aj['reviewed']==11 and s.aj['actual']==11
    assert s.events==before and s.summary()['known']==30


def test_db_and_network_are_denied_without_opening_a_real_resource():
    for name,args in [('sqlite3.connect',('synthetic-denied',)),('socket.connect',(None,None)),('winreg.SetValue',(None,None))]:
        with pytest.raises(PermissionError):sys.audit(name,*args)


def test_ui_has_four_tabs_distinct_columns_and_no_automatic_aj_movement(qapp):
    w=PreviewWindow();w.show();qapp.processEvents()
    assert w.kpp.tabs.count()==4 and w.kpp.total.text()=='30장'
    assert [w.kpp.tables[0].horizontalHeaderItem(i).text() for i in range(6)]==['납품 장소','기초','출고 (+)','회수 (−)','조정 (±)','마감 잔량']
    assert w.aj.quantity.item(0,3).text()=='미확인'
    w.tabs.setCurrentIndex(1);w.kpp.size.setCurrentIndex(1);assert w.kpp.total.text()=='8장'
    assert not w.kpp.record.isEnabled();w.hide();w.deleteLater()


def test_disabled_negative_save_and_zero_opening_buttons(qapp):
    s=PreviewState();d=MovementEditor(s,kind='return');d.show();d.quantity.setText('20');qapp.processEvents()
    assert not d.save.isEnabled() and '음수' in d.message.text()
    d.hide();d.deleteLater();d=MovementEditor(s,kind='opening',account='c');d.quantity.setText('0')
    assert d.save.isEnabled() and d.after.text()=='0장';d.hide();d.deleteLater()


def test_source_picker_has_no_auto_selection_and_never_infers_actual_count(qapp):
    d=SourcePicker('a');d.show();qapp.processEvents();assert not d.apply.isEnabled()
    d.list.selectRow(0);assert d.apply.isEnabled();QTest.mouseClick(d.apply,Qt.MouseButton.LeftButton)
    assert d.chosen['prepared']=='12판 · 준비값' and 'actual' not in d.chosen
    d.deleteLater()
    proof=SourcePicker('a',proof=True);proof.list.selectRow(0);proof.take()
    assert proof.chosen['file_name']=='합성_파레트전표.png'
    assert '실제' not in proof.chosen['prepared'];proof.deleteLater()


def test_actual_confirmation_save_failure_and_unsaved_cancel_protect_input(qapp):
    s=PreviewState();d=MovementEditor(s);d.show();d.quantity.setText('5');before=deepcopy(s.events)
    timer=respond('계속 편집')
    try:d.reject()
    finally:timer.stop()
    assert d.isVisible() and d.quantity.text()=='5'
    s.fail_save=True;timer=respond('저장')
    try:QTest.mouseClick(d.save,Qt.MouseButton.LeftButton)
    finally:timer.stop()
    assert d.isVisible() and d.quantity.text()=='5' and s.events==before and '저장 오류' in d.message.text()
    s.fail_save=False;timer=respond('저장')
    try:QTest.mouseClick(d.save,Qt.MouseButton.LeftButton)
    finally:timer.stop()
    assert d.saved and s.totals('a')['balance']==17
    d.deleteLater();assert PreviewState().totals('a')['balance']==12  # Memory demo resets; not persistence.


def test_sixteen_aj_fields_and_fixed_footer_remain_accessible(qapp):
    d=AJForm();d.show();qapp.processEvents();assert len(d.inputs)==16
    save=next(b for b in d.findChildren(QPushButton) if b.text()=='저장')
    assert save.isVisible() and save.height()>=48 and save.mapTo(d,save.rect().bottomRight()).y()<d.height()
    d.hide();d.deleteLater()


def test_aj_selection_keeps_document_scope_orange_and_source_separate(qapp):
    w=PreviewWindow();w.show();qapp.processEvents()
    assert w.aj.list.item(0,0).data(Qt.ItemDataRole.UserRole)=='aj-adjusted'
    w.aj.list.selectRow(1);assert w.aj.quantity.item(0,0).text()=='3판'
    assert w.aj.quantity.item(0,2).text()=='미검수' and 'AJ-합성-002' in w.aj.original.toPlainText()
    w.state.confirm_aj('4');w.aj.refresh();assert w.state.aj_documents[0]['reviewed']==12
    d=AJForm(document=w.state.aj);assert d.inputs['전표 번호'].text()=='AJ-합성-002'
    assert d.inputs['수량'].text()=='3' and w.state.aj['written']==3
    d.hide();d.deleteLater();w.hide();w.deleteLater()


def test_existing_opening_has_a_gui_correction_entry_and_preserves_before(qapp):
    w=PreviewWindow();w.show();w.tabs.setCurrentIndex(1);qapp.processEvents()
    def edit():
        d=w.kpp.last_editor
        assert d.replace_id is not None and d.quantity.text()=='10'
        d.quantity.setText('11');QTest.mouseClick(d.save,Qt.MouseButton.LeftButton)
    timer=respond('저장');QTimer.singleShot(0,edit)
    try:QTest.mouseClick(w.kpp.opening,Qt.MouseButton.LeftButton)
    finally:timer.stop()
    assert w.state.totals('a')['balance']==13 and w.state.history[-1]['before']['quantity']==10
    assert w.kpp.total.text()=='31장'
    w.kpp.tabs.setCurrentIndex(3);w.kpp.tables[3].selectRow(0);assert w.kpp.correct.isEnabled()
    w.hide();w.deleteLater()
