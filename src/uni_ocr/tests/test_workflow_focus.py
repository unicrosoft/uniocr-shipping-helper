from qa_company import synthetic_company,selected_review
from dataclasses import asdict
import pytest
from PySide6.QtWidgets import QDialog
from shipping_store import Shipment,Item
from shipping_summary import next_work,work_signals
from trash_ui import TrashDialog
from request_review import RequestReview
from test_daily_intake import window
from test_app import qapp
from test_request_document import packet

@pytest.fixture(autouse=True)
def visible(window,qapp):
    window.show();qapp.processEvents()


def test_card_exposes_action_names_arrival_and_independent_flags(window,qapp):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    r=window.store.save(synthetic_company(Shipment(customer='합성 업무',request_date=day,urgent=True,unloading_date=day,arrival_request='11시전 도착')))
    w.refresh();qapp.processEvents();row=w.rows[0];text=w.daily_list.item(0).text()
    assert r.tasks[0].title in text and '11시전 도착' in text
    assert work_signals(row)==('★ 긴급','배차 확인 필요','일정 미확인')
    assert w.total_card.value.text()=='1' and w.pending_card.value.text()=='1' and '미처리 1건' in w.counts.text()
    assert not w.detail.dispatch_edit.isVisible()
    w.detail.show_section('tasks');qapp.processEvents()
    assert w.detail.task_page.isVisible()
    w.workbench.detail_tab.click();qapp.processEvents()
    w.detail.sections['dispatch'].toggle.click();assert w.detail.dispatch_edit.isVisible()
    w.change_task(r.tasks[0].id,'done')
    assert r.tasks[0].title not in next_work(w.rows[0]) and r.tasks[1].title in next_work(w.rows[0])


def test_context_cancel_then_trash_restore_updates_all_counts_and_keeps_data(window,qapp):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    r=window.store.save(synthetic_company(Shipment(customer='합성 휴지통',request_date=day,loading_date=day,items=[Item('가상품','2')])))
    w.refresh();qapp.processEvents();row=w.rows[0];before=asdict(window.store.get(r.id))
    from classification_verification import context_move
    context_move(qapp,w,False);assert asdict(window.store.get(r.id))==before and len(w.rows)==1
    context_move(qapp,w,True)
    assert not w.rows and w.total_card.value.text()=='0'
    d=TrashDialog(window.store,w)
    try:
        d.show();d.list.setCurrentRow(0);assert d.restore_button.isEnabled()
        d.restore_button.click();assert d.list.count()==0
        w.refresh();assert w.total_card.value.text()=='1' and w.current.id==r.id
        assert asdict(w.current)['tasks']==before['tasks'] and w.current.items==r.items
    finally:d.close();d.deleteLater()


def test_review_missing_dates_are_visible_as_unconfirmed_without_saving_today(window,qapp):
    d=selected_review(RequestReview(window.store,packet(['거래처: 합성상사']),window))
    try:
        d.show();qapp.processEvents()
        assert d.loading.value()==d.unloading.value()==d.request_date.value()==''
        assert d.loading.day.isHidden() and d.loading.time.isHidden() and d.unloading.day.isHidden()
        assert '필수 확인 4항목' in d.review_summary.text()
        assert '확인 필요' in d.review_labels['unloading_date'].text()
        assert not d.review_optional.toggle.isChecked()
        d.review_optional.toggle.click();assert d.review_optional.content.isVisible()
        assert not window.store.list()
    finally:d.done(QDialog.DialogCode.Rejected);d.deleteLater()


def test_review_initial_classification_fills_and_marks_date_without_refill(window,qapp):
    source=packet(['2030-06-01','거래처: 합성상사','상차일: 6/4 09:00','하차일: 6/5','도착요청시간: 오전 중'])
    d=selected_review(RequestReview(window.store,source,window))
    try:
        d.show();qapp.processEvents()
        assert d.loading.value()=='2030-06-04' and d.unloading.value()=='2030-06-05'
        assert '자동 입력' in d.review_labels['loading_date'].text() and '필수 정보 확인됨' in d.review_summary.text()
        assert d.loading.day.isVisible() and d.loading.time.isVisible()
        before=source.sources[0].pages[0].words
        d.inputs['arrival_request'].clear();assert '확인 필요' in d.review_labels['arrival_request'].text()
        assert before==source.sources[0].pages[0].words
    finally:d.done(QDialog.DialogCode.Rejected);d.deleteLater()


@pytest.mark.parametrize('native_success',[False,True])
def test_input_copy_failure_uses_existing_writer_and_newer_copy_cancels_old_retry(window,qapp,monkeypatch,native_success):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    import shipping_input
    field=window.workspace.search;field.setText('synthetic selection');field.setFocus();field.selectAll()
    recorded=[];generation=window.copy_generation
    class Clipboard:
        def text(self):return 'synthetic selection' if native_success else ''
    class Application:
        @staticmethod
        def clipboard():return Clipboard()
    monkeypatch.setattr(shipping_input,'QApplication',Application)
    monkeypatch.setattr(window,'copy_text',lambda text:recorded.append(text))
    QTest.keyClick(field,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    assert recorded==([] if native_success else ['synthetic selection'])
    assert window.copy_generation==generation+1 and field.selectedText()=='synthetic selection'
    window._write_clipboard('outdated synthetic OCR',generation,1)
    assert qapp.clipboard().text()!='outdated synthetic OCR'


def test_password_echo_never_uses_plaintext_copy_recovery(window,qapp,monkeypatch):
    from PySide6.QtWidgets import QLineEdit
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    field=window.workspace.search;field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setText('synthetic secret');field.setFocus();field.selectAll()
    qapp.clipboard().setText('previous synthetic value');recorded=[]
    monkeypatch.setattr(window,'copy_text',lambda text:recorded.append(text))
    QTest.keyClick(field,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    assert not recorded and qapp.clipboard().text()=='previous synthetic value'


def test_compact_window_preserves_counts_information_first_and_scrolls_to_checklist(window,qapp):
    from PySide6.QtCore import QRect,QPoint
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    window.store.save(synthetic_company(Shipment(customer='합성 확인 출고',request_date=day,loading_date=day)));w.refresh()
    window.resize(640,480);qapp.processEvents()
    assert w.detail.basic_info.isVisible() and w.detail.special_text.isVisible()
    w.detail.show_section('tasks');qapp.processEvents()
    first=next(iter(w.detail.task_toggles.values()))
    viewport=w.workbench.work_scroll.viewport()
    assert viewport.isAncestorOf(first) and viewport.rect().contains(QRect(first.mapTo(viewport,QPoint()),first.size()))
    assert w.dashboard.cards['all'].isVisible() and w.dashboard.cards['schedule'].isVisible()
    assert w.total_card.value.text()==w.pending_card.value.text()=='1'
    assert w.dashboard.cards['all'].value.text()=='1건' and w.dashboard.cards['all'].height()<=56
    window.resize(1120,820);qapp.processEvents()
    assert w.dashboard.cards['all'].isVisible() and w.dashboard.cards['all'].value.text()=='1건'
    assert w.dashboard.cards['all'].height()<=56
