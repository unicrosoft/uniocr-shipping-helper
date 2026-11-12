from copy import deepcopy
import pytest
from PySide6.QtWidgets import QMessageBox
from test_app import qapp
from test_daily_intake import window
from test_jl_ui import ready
from jl_ui import RequestDialog
import jl_storage as storage
from uni_data import jl_review as review


def test_unsaved_manual_inputs_survive_switching_and_guard_close(qapp,window,monkeypatch):
    r,d=ready(window)
    d.version.setCurrentIndex(1)
    original=d.body.toPlainText()
    d.inputs['boxes'].setText('48')
    d.version.setCurrentIndex(0)
    assert d.inputs['boxes'].text()=='40'
    calls=[]
    monkeypatch.setattr(QMessageBox,'question',lambda *a:(calls.append(a),QMessageBox.StandardButton.Cancel)[1])
    d.reject();assert calls and d.isVisible()
    d.version.setCurrentIndex(1)
    assert d.inputs['boxes'].text()=='48' and d.body.toPlainText()==original
    d.done(0);d.deleteLater()


def test_manual_inputs_and_body_reopen_separately_from_generated(qapp,window):
    r,d=ready(window)
    generated=storage.read(window.store,r.id)[0]
    d.version.setCurrentIndex(1);d.inputs['reference_fare'].setText('170000')
    d.body.setPlainText(d.body.toPlainText().replace('150,000원','170,000원')+'\n추가 문구')
    d.save_manual();manual=d.body.toPlainText()
    assert storage.read(window.store,r.id)[0]==generated
    d.version.setCurrentIndex(0);assert d.inputs['reference_fare'].text()=='150,000원'
    d.done(0);d.deleteLater()
    reopened=RequestDialog(window.store,r,window.workspace)
    reopened.version.setCurrentIndex(1)
    assert reopened.inputs['reference_fare'].text()=='170000' and reopened.body.toPlainText()==manual
    reopened.generate();assert reopened.body.toPlainText()==manual
    reopened.done(0);reopened.deleteLater()


def test_invalid_quantity_typing_does_not_crash_and_no_receipt_is_completed(qapp,window):
    r,d=ready(window);d.version.setCurrentIndex(1)
    d.inputs['boxes'].setText('4+')
    d.refresh_review()
    assert review.body_report(d.value())[1]
    assert storage.dispatch_task(window.store.get(r.id)).state=='pending'
    d.done(0);d.deleteLater()
