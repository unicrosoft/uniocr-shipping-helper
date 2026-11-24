from qa_company import synthetic_company,selected_review
from dataclasses import asdict
from pathlib import Path
from PySide6.QtWidgets import QDialog
from shipping_store import Shipment
from request_storage import RegistrationEvidence
from request_review import RequestReview
from test_daily_intake import window
from test_app import qapp
from test_request_layout import form
from test_request_document import packet
import pytest


@pytest.mark.parametrize('kind',('general','visit','missing'))
def test_grouped_review_preserves_source_assignment_status_and_save(window,qapp,tmp_path,kind):
    from review_layout_verification import exercise
    lines=['거래처: 합성상사','수신인: 가상담당','품목: 합성컵 수량: 12 단위: 박스']
    if kind=='general':lines+=['상차일: 2026-11-10 13:00','하차일: 2026-11-11','도착요청시간: 오전 중']
    if kind=='visit':lines+=['요청일: 2026-11-06','특이사항: 가상창고에서 11/10 오후 1시~2시 사이 방문출고 입니다.']
    source=packet(lines,extra=(['특이사항: 원문 그대로 보존'],))
    def check(value,label):assert value,label
    exercise(qapp,window,tmp_path,source,check)


def test_destination_candidate_is_inside_grouped_scroll_and_still_requires_approval(window,qapp):
    from test_destination_suggestions import notes
    source=notes('* 가상산업 가상시 시험로12','000-000-0000')
    d=selected_review(RequestReview(window.store,source,window))
    try:
        d.show();qapp.processEvents()
        assert d.editor_layout.scroll.isAncestorOf(d.destination_box)
        assert d.inputs['customer'].text()==d.inputs['loading_place'].text()==d.inputs['unloading_place'].text()==''
        d.destination_apply.click();qapp.processEvents()
        assert d.inputs['unloading_place'].text()=='가상산업 가상시 시험로12'
        assert not d.inputs['customer'].text() and not d.inputs['loading_place'].text()
        assert d.evidence.view.selected and '입력됨' in d.review_labels['unloading_place'].text()
        assert not window.store.list()
    finally:d.done(QDialog.DialogCode.Rejected);d.deleteLater()


def test_old_unreviewed_case_can_fill_only_empty_fields_without_changing_archive(window,qapp):
    source=form([('거래처',30,100),('자동합성',250,100),('수신인',800,100),('자동담당',1050,100),
                 ('상차일',30,180),('2026-10-30',250,180)])
    initial=Shipment(customer='사람이 입력한 거래처')
    evidence={'proposed':asdict(Shipment()),'candidates':{},'warnings':[],'dictionary':[]}
    saved=window.store.register_request(synthetic_company(initial),RegistrationEvidence(source,evidence),automatic=True)
    archive=window.store.request_evidence(saved.id)
    dialog=selected_review(RequestReview(window.store,source,window,record=saved,archive=archive))
    try:
        dialog.show();qapp.processEvents()
        assert '최초 자동 입력 0항목' in dialog.intro.text()
        dialog.inputs['recipient'].setText('수동 보호 값')
        dialog.autofill_button.click()
        assert dialog.inputs['customer'].text()=='사람이 입력한 거래처'
        assert dialog.inputs['recipient'].text()=='수동 보호 값' and dialog.loading.value()=='2026-10-30'
        assert window.store.get(saved.id).loading_date=='' and window.store.request_evidence(saved.id)==archive
        dialog.save()
        assert window.store.get(saved.id).loading_date=='2026-10-30'
        assert window.store.request_evidence(saved.id)==archive
        assert 'reclassification' in window.store.intake(saved.id)['assignments_json']
    finally:dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater()


def test_visible_version_and_windows_resource_are_consistent(window):
    from product_version import VERSION,DISPLAY_NAME,EXECUTABLE_NAME
    assert DISPLAY_NAME in window.windowTitle() and VERSION in window.product_name
    assert EXECUTABLE_NAME==f'출고도우미-{VERSION}.exe'
    content=(Path(__file__).resolve().parents[1]/'assets/ShippingHelper.version').read_text(encoding='utf-8')
    major,minor=map(int,VERSION.split('.'))
    assert f'filevers=({major}, {minor}, 0, 0)' in content and f"StringStruct('ProductVersion', '{VERSION}')" in content
    assert EXECUTABLE_NAME in content


def test_refill_does_not_apply_source_time_to_a_manually_changed_date(window):
    source=packet(['거래처: 합성A','상차일: 2026-11-02 09:30'])
    initial=Shipment(customer='수동 거래처',loading_date='2026-12-25')
    evidence={'proposed':asdict(Shipment()),'candidates':{},'warnings':[],'dictionary':[]}
    saved=window.store.register_request(synthetic_company(initial),RegistrationEvidence(source,evidence),automatic=True)
    dialog=selected_review(RequestReview(window.store,source,window,record=saved,archive=window.store.request_evidence(saved.id)))
    try:
        dialog.autofill_button.click()
        assert dialog.loading.value()=='2026-12-25' and dialog.loading.time_value()==''
        assert window.store.get(saved.id).loading_time==''
    finally:dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater()
