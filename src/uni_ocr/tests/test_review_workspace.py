"""Approved balanced source layout keeps existing edit and persistence boundaries."""
from dataclasses import asdict
import pytest
from PySide6.QtCore import QPoint,Qt
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QMessageBox
from request_review import RequestReview,EvidencePane
from qa_company import selected_review
from input_probe import synthetic_packet
from test_request_review import window
from test_app import qapp


@pytest.fixture
def review(window,qapp):
    dialog=selected_review(RequestReview(window.store,synthetic_packet(),window))
    dialog.show();qapp.processEvents()
    yield dialog
    dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater();qapp.processEvents()


def test_balanced_layout_keeps_canvas_and_fixed_actions_at_compact_height(review,qapp):
    d=review;d.resize(936,468);qapp.processEvents()
    assert d.evidence.view.viewport().height()>=200
    actions=d.findChild(QDialogButtonBox)
    assert actions.parentWidget() is d and d.rect().contains(actions.geometry())
    assert d.evidence.fit_mode=='width'
    assert d.review_workspace.section.currentIndex()==d.tabs.currentIndex()
    assert not d.left_tabs.tabBar().isVisible() and not d.tabs.tabBar().isVisible()


def test_tools_and_source_focus_preserve_edits_source_and_unsaved_close(review,window,qapp,monkeypatch):
    d=review;d.tabs.setCurrentIndex(3);d.memo.setPlainText('저장 전 메모')
    initial=asdict(d.value());packet=d.packet;before=window.store.connection.total_changes
    memo=d.memo;workspace=d.review_workspace;view=d.evidence.view
    view.zoom(1.2);transform=view.transform();scroll=view.verticalScrollBar().value()
    d.review_tools.open();qapp.processEvents()
    assert workspace.stack.currentIndex()==1 and d.assign_button.isVisible()
    assert view.transform()==transform and view.verticalScrollBar().value()==scroll
    assert d.memo is memo and asdict(d.value())==initial
    workspace.back.click();workspace.focus_button.click();qapp.processEvents()
    assert workspace.source_only and not workspace.stack.isVisible()
    d.review_tools.open();qapp.processEvents()
    assert not workspace.source_only and workspace.stack.currentIndex()==1
    workspace.back.click();workspace.focus_button.click();qapp.processEvents()
    d.assistance.tab(1,d.items);qapp.processEvents()
    assert not workspace.source_only and workspace.stack.currentIndex()==0 and d.items.isVisible()
    assert asdict(d.value())==initial and d.memo is memo
    d.review_assistance.focus('recipient');qapp.processEvents()
    assert workspace.stack.currentIndex()==0 and d.inputs['recipient'].isVisible()
    assert asdict(d.value())==initial and d.memo is memo
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
    d.reject();assert d.isVisible() and d.memo.toPlainText()=='저장 전 메모'
    assert d.packet==packet and window.store.connection.total_changes==before


def test_existing_source_assignment_and_save_work_from_right_tools(review,window,qapp):
    d=review;packet=d.packet;d.review_tools.open();qapp.processEvents()
    index=next(i for i,w in enumerate(d.evidence.view.words) if w.text=='합성수신')
    d.evidence.view.select([index]);d.target.setCurrentIndex(d.target.findData('recipient'))
    d.assign_button.click();d.inputs['recipient'].setText('검수한 수신인');d.save_button.click()
    assert d.saved is not None and window.store.get(d.saved.id).recipient=='검수한 수신인'
    archive=window.store.request_evidence(d.saved.id)
    assert archive['packet']==packet and archive['assignments'][0]['word_indices']==[index]
    assert all(t.state=='pending' for t in d.saved.tasks)


def test_width_and_page_fit_do_not_change_source_selection_or_data(review,qapp):
    d=review;view=d.evidence.view;view.select([0]);before=asdict(d.value());packet=d.packet
    d.review_workspace.fit(1);assert d.evidence.fit_mode=='page'
    d.review_workspace.fit(0);assert d.evidence.fit_mode=='width' and view.selected=={0}
    assert d.packet==packet and asdict(d.value())==before


def test_archive_evidence_default_fit_and_toolbar_are_unchanged(window,qapp):
    from dispatch_rule_settings import RuleSettings
    assert RuleSettings().storage.path.parent==window.store.path.parent
    pane=EvidencePane(synthetic_packet(),window)
    try:
        assert pane.fit_mode=='page'
        assert pane.tabs.count()==2 and pane.mode.isHidden() is False
        assert pane.copy_button.text()=='선택 원문 복사'
    finally:pane.deleteLater();qapp.processEvents()
