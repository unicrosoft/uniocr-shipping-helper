from qa_company import synthetic_company
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox,QFileDialog
from shipping_store import Shipment
from shipping_widgets import TaskCheckBox
from shipping_summary import card_arrival,card_status
from menu_verification import choose_action,click_review,drive_editor
from request_review import RequestReview
from test_daily_intake import window,intake
from test_request_document import packet
from test_app import qapp


@pytest.mark.parametrize('actual,selected,expected',[
    ('2034-07-20','2034-06-21','7/20'),
    ('2034-07-20','2026-10-30','2034-07-20'),
    ('2034-07-20','','2034-07-20'),
    ('','2034-06-21','날짜 미확인'),
    ('2034-07-20','잘못된 날짜','2034-07-20'),
    ('2034-02-29','2034-06-21','2034-02-29')])
def test_display_only_abbreviates_an_explicit_same_year(actual,selected,expected):
    row={'unloading_date':actual,'arrival_request':'11:00 도착','display_day':selected};before=dict(row)
    assert card_arrival(row)==expected+' · 11:00 도착' and row==before


@pytest.mark.parametrize('state,urgent,missing,pending,kind',[
    ('active',True,True,True,'urgent'),('active',False,True,True,'attention'),
    ('active',False,False,True,'dispatch'),('active',False,False,False,'active'),
    ('completed',True,True,True,'completed'),('cancelled',True,True,True,'cancelled')])
def test_representative_badge_never_changes_business_status(state,urgent,missing,pending,kind):
    row=asdict(Shipment(customer='가상',status=state,urgent=urgent,loading_date='' if missing else '2034-06-01',
        loading_time='09:00',unloading_date='2034-07-20',arrival_request='11:00'))
    row['pending_titles']=['배차 접수'] if pending else [];before=dict(row)
    assert card_status(row)[1]==kind and row==before


def test_circle_has_three_visible_states_and_full_hit_area_with_keyboard(qapp):
    box=TaskCheckBox();box.setFixedSize(24,24);box.setTristate(True);box.show();QTest.qWait(20)
    try:
        images=[]
        for state in (Qt.CheckState.Unchecked,Qt.CheckState.Checked,Qt.CheckState.PartiallyChecked):
            box.setCheckState(state);qapp.processEvents();images.append(box.grab().toImage())
        assert images[0]!=images[1] and images[1]!=images[2] and images[0]!=images[2]
        assert isinstance(box,QCheckBox)
        QTest.mouseClick(box,Qt.MouseButton.LeftButton,pos=box.rect().bottomRight())
        assert box.checkState()==Qt.CheckState.Checked
        box.setFocus();QTest.keyClick(box,Qt.Key.Key_Space)
        assert box.checkState()==Qt.CheckState.Unchecked
    finally:box.close();box.deleteLater()


def test_registration_arrow_opens_manual_editor_without_starting_ocr(window,qapp,monkeypatch):
    w=window.workspace;picker=[];errors=[]
    monkeypatch.setattr(QFileDialog,'getOpenFileNames',lambda *a:(picker.append(True) or [],''))
    def fill():
        try:
            assert w.editor is not None
            w.editor.shipping_company.setCurrentIndex(w.editor.shipping_company.findData('jiwoo'))
            w.editor.inputs['customer'].setText('가상 수동 등록');w.editor.save_button.click()
        except Exception as exc:
            errors.append(exc)
            if w.editor:w.editor.done(0)
    QTimer.singleShot(80,fill)
    choose_action(qapp,w.request_button,w.new_action)
    assert not errors and w.current is None and '조건 밖' in w.notice.text()
    window.search_button.click()
    assert not errors and not picker and w.current.customer=='가상 수동 등록'
    assert w.current.loading_date==w.current.unloading_date==''
    assert len(w.current.tasks)==5 and window.worker.ocr is None


def test_primary_registration_keeps_request_file_picker(window,qapp,monkeypatch):
    picker=[]
    monkeypatch.setattr(QFileDialog,'getOpenFileNames',lambda *a:(picker.append(True) or [],''))
    QTest.mouseClick(window.workspace.request_button,Qt.MouseButton.LeftButton)
    assert picker==[True] and not window.store.list() and window.workspace.editor is None


def test_verification_waits_for_registration_menu_before_filling_actual_editor(window,qapp):
    w=window.workspace;filled=[]
    def delayed_menu():
        QTest.qWait(120)  # The former 30ms input timer fired before this menu opened.
        choose_action(qapp,w.request_button,w.new_action)
    def fill(dialog):
        filled.append(True);dialog.inputs['customer'].setText('가상 지연 메뉴')
    drive_editor(qapp,w,delayed_menu,fill)
    assert w.current is None and '조건 밖' in w.notice.text()
    window.search_button.click()
    assert filled==[True] and w.editor is None and w.current.customer=='가상 지연 메뉴'
    assert len(window.store.list())==1


def test_verification_missing_editor_fails_with_bounded_timeout(window,qapp):
    with pytest.raises(AssertionError,match='verification timeout'):
        drive_editor(qapp,window.workspace,lambda:None,lambda d:None,timeout_ms=60)
    assert window.workspace.editor is None and not window.store.list()


def test_filter_menu_keeps_original_day_rules_and_does_not_write(window,qapp):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd');tomorrow=w.day.date().addDays(1).toString('yyyy-MM-dd')
    a=window.store.save(synthetic_company(Shipment(customer='가상 준비',request_date=day,loading_date=tomorrow,loading_time='09:00')))
    b=window.store.save(synthetic_company(Shipment(customer='가상 일반',request_date=day,loading_date=day,loading_time='14:00')))
    before={r.id:asdict(r) for r in (a,b)};w.refresh()
    choose_action(qapp,w.filter_button,w.preparation_only)
    assert w.preparation_only.isChecked() and [r['id'] for r in w.rows]==[a.id] and '준비' in w.filter_button.text()
    choose_action(qapp,w.filter_button,w.preparation_only)
    assert not w.preparation_only.isChecked() and [r['id'] for r in w.rows]==[b.id] and w.filter_button.text()=='필터'
    window.search_button.click();assert {r['id'] for r in w.rows}=={a.id,b.id}
    assert {r.id:asdict(window.store.get(r.id)) for r in (a,b)}==before


def test_single_extra_fold_preserves_inner_state_and_stays_closed_on_save(window,qapp):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    r=window.store.save(synthetic_company(Shipment(customer='가상 접기',request_date=day,loading_date=day,memo='가상 메모')));w.refresh();qapp.processEvents()
    assert not w.detail.extra_section.toggle.isChecked() and not w.review_button.isVisible()
    w.detail.show_section('memo');assert w.memo.isVisible() and w.detail.extra_section.toggle.isChecked()
    w.change_task(r.tasks[0].id,'done');qapp.processEvents()
    assert w.detail.extra_section.toggle.isChecked() and w.memo.isVisible()
    w.detail.extra_section.toggle.click();assert not w.detail.extra_section.toggle.isChecked()
    w.change_task(r.tasks[1].id,'done')
    qapp.processEvents()
    assert not w.detail.extra_section.toggle.isChecked() and w.detail.sections['memo'].toggle.isChecked()
    w.detail.show_section('memo');qapp.processEvents();assert w.memo.isVisible()


def test_review_remains_reachable_from_fold_and_cancel_preserves_archive(window,qapp):
    r=intake(window.store,packet(['거래처: 가상 검토']));window.reveal_intake(r);w=window.workspace
    before=asdict(window.store.get(r.id));archive=window.store.request_evidence(r.id);errors=[]
    def cancel():
        try:
            assert isinstance(window.request_dialog,RequestReview)
            window.request_dialog.reject()
        except Exception as exc:errors.append(exc)
    QTimer.singleShot(100,cancel);click_review(qapp,w)
    assert not errors and asdict(window.store.get(r.id))==before and window.store.request_evidence(r.id)==archive
