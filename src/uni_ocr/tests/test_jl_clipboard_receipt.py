"""A JL receipt follows its bounded writer, including a slow Windows retry."""
from types import SimpleNamespace
import pytest
from PySide6.QtCore import QObject,QTimer,Signal
from test_app import qapp
import jl_ui
import uni_ui.clipboard as clipboard


class Writer(clipboard.TextClipboardMixin,QObject):
    copy_status=Signal(str)

    def __init__(self):
        super().__init__();self.copy_generation=0;self.closing=False;self.message=''
        self.status=SimpleNamespace(setText=lambda value:setattr(self,'message',value),text=lambda:self.message)
        self.toast_timer=QTimer(self)


@pytest.fixture
def writer(qapp,monkeypatch):
    class Clipboard:
        stored='previous';busy=True
        def setMimeData(self,data):
            if not self.busy:self.stored=data.text()
        def text(self):return self.stored
    target=Clipboard();application=SimpleNamespace(clipboard=lambda:target)
    monkeypatch.setattr(clipboard,'QApplication',application)
    monkeypatch.setattr(jl_ui,'QApplication',application)
    callbacks=[]
    monkeypatch.setattr(clipboard.QTimer,'singleShot',lambda delay,callback:callbacks.append(callback))
    owner=Writer()
    yield owner,target,callbacks
    owner.deleteLater()


def test_slow_bounded_retry_does_not_report_failure_before_writer_finishes(writer):
    owner,target,callbacks=writer;results=[]
    receipt=jl_ui.CopyReceipt(owner,'synthetic request',results.append,owner);receipt.start()
    assert len(callbacks)==1 and results==[]
    # Windows consumed the receipt deadline while the native write was blocked.
    receipt.timer.timeout.emit()
    assert results==[] and receipt.timer.isActive()
    target.busy=False;callbacks.pop(0)()
    assert results==[True] and target.stored=='synthetic request'
    assert owner.copy_pending_generation is None and not receipt.timer.isActive()


def test_terminal_failure_keeps_existing_retry_limit_and_reports_once(writer):
    owner,target,callbacks=writer;results=[]
    receipt=jl_ui.CopyReceipt(owner,'synthetic request',results.append,owner);receipt.start()
    attempts=1
    while callbacks:
        callbacks.pop(0)();attempts+=1
    receipt.timer.timeout.emit()
    assert attempts==4 and results==[False] and target.stored=='previous'
    assert owner.copy_pending_generation is None


@pytest.mark.parametrize('change',['superseded','closing'])
def test_superseded_or_closing_writer_cannot_complete_old_receipt(writer,change):
    owner,target,callbacks=writer;results=[]
    receipt=jl_ui.CopyReceipt(owner,'synthetic request',results.append,owner);receipt.start()
    if change=='superseded':owner.prepare_native_copy()
    else:owner.closing=True
    receipt.timer.timeout.emit();target.busy=False;callbacks.pop(0)()
    assert results==[False] and target.stored=='previous'
    assert owner.copy_pending_generation is None


def test_native_exception_releases_pending_writer_and_fails_receipt(writer):
    owner,target,callbacks=writer;results=[]
    def fail(data):raise OSError('synthetic clipboard unavailable')
    target.setMimeData=fail
    receipt=jl_ui.CopyReceipt(owner,'synthetic request',results.append,owner);receipt.start()
    assert results==[False] and owner.copy_pending_generation is None and not callbacks


def test_non_signalling_owner_still_has_a_bounded_timeout(qapp):
    class Owner(QObject):
        copy_status=Signal(str)
        copy_generation=0
        def copy_text(self,text):self.copy_generation+=1
    owner=Owner();results=[]
    receipt=jl_ui.CopyReceipt(owner,'synthetic request',results.append,owner);receipt.start()
    receipt.timer.timeout.emit()
    assert results==[False] and not receipt.timer.isActive()
    owner.deleteLater()
