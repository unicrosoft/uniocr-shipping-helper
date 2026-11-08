"""Regression for the Qt layout reference map seen in the 3.34 native crash."""
import gc
import os
from pathlib import Path
import subprocess
import sys
import weakref
import pytest
from PySide6.QtCore import QObject,Signal,QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication,QWidget,QPushButton
from request_review import EvidencePane
from test_request_document import packet


class Owner(QObject):
    copy_status=Signal(str)
    def copy_text(self,text):self.copied=text


def toolbar(pane):
    return next(pane.layout().itemAt(i).layout() for i in range(pane.layout().count())
                if pane.layout().itemAt(i).layout() is not None
                and pane.layout().itemAt(i).layout().indexOf(pane.mode)>=0)


@pytest.fixture
def pane():
    app=QApplication.instance() or QApplication([])
    owner=Owner();view=EvidencePane(packet(['합성 원문']),owner)
    yield view,owner
    view.deleteLater();QCoreApplication.sendPostedEvents(view,QEvent.Type.DeferredDelete)


def test_review_toolbar_does_not_keep_temporary_widget_references_in_native_layout(pane):
    view,_=pane
    row=toolbar(view)
    # Late parent assignment leaves a Shiboken reference map with the combo and
    # three anonymous buttons. The real failing EXE traversed that map after its
    # buttons were released. Assert the native ownership invariant, not a delay.
    assert not any(isinstance(ref,QWidget) for ref in gc.get_referents(row))
    assert row.parentWidget() is view
    assert row.count()==4 and row.itemAt(0).widget() is view.mode
    assert [row.itemAt(i).widget().text() for i in range(1,4)]==['−','+','맞춤']


def test_toolbar_controls_stay_owned_and_gc_policy_is_unchanged(pane):
    view,owner=pane
    before=(gc.isenabled(),gc.get_threshold(),tuple(gc.callbacks))
    row=toolbar(view)
    buttons=[row.itemAt(i).widget() for i in range(1,4)]
    refs=[weakref.ref(widget) for widget in buttons]
    del buttons
    for _ in range(3):
        gc.collect()
        assert all(ref() is not None and ref().parentWidget() is view for ref in refs)
        view.mode.setCurrentIndex(1-view.mode.currentIndex())
        view.show_page()
    view.copy_text('합성 원문')
    assert owner.copied=='합성 원문'
    assert (gc.isenabled(),gc.get_threshold(),tuple(gc.callbacks))==before


@pytest.mark.parametrize('factor',['1','2'])
def test_review_toolbar_cleanup_with_worker_gc_in_isolated_process(tmp_path,factor):
    source=Path(__file__).parents[1]
    program='''
import gc,threading
from PySide6.QtCore import QObject,Signal,QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication
from core import install_offline_guard
install_offline_guard()
from request_review import EvidencePane
from test_request_document import packet
class Owner(QObject):
    copy_status=Signal(str)
    def copy_text(self,text):pass
app=QApplication([]);owner=Owner();stop=threading.Event();counts=[]
def collect():
    while not stop.is_set():
        garbage=[{str(i):[i]*4} for i in range(100)]
        del garbage
        gc.collect();counts.append(1);stop.wait(.001)
worker=threading.Thread(target=collect);worker.start()
try:
    for i in range(30):
        view=EvidencePane(packet(['합성 원문']),owner)
        view.mode.setCurrentIndex(1)
        view.deleteLater();del view
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        app.processEvents()
finally:stop.set();worker.join(5)
assert not worker.is_alive() and counts
print('passed 30')
'''
    environment={**os.environ,'PYTHONPATH':os.pathsep.join((str(source),str(source/'tests'))),'QT_SCALE_FACTOR':factor}
    result=subprocess.run([sys.executable,'-c',program],env=environment,cwd=tmp_path,
                          capture_output=True,text=True,timeout=90)
    assert result.returncode==0,result.stderr[-1500:]
    assert result.stdout.strip()=='passed 30'
