"""Keep a Qt worker alive until its native thread has actually completed."""
import threading
import time
from types import SimpleNamespace
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QWidget, QLabel
from shiboken6 import isValid
from backup_ui import BackupController
from conftest import wait


def test_finished_signal_does_not_release_worker_before_thread_cleanup(qapp,tmp_path,monkeypatch):
    import backup_ui
    permit=threading.Event();cleanup_complete=threading.Event()
    page=QWidget()
    page.store=SimpleNamespace(path=tmp_path/'synthetic.db')
    page.workspace=SimpleNamespace(notice=QLabel(page),restore_action=QAction(page))
    controller=BackupController(page,tmp_path/'synthetic.ini')
    controller.start_timer.stop();controller.timer.stop()
    class Service:
        def daily(self,*args,**kwargs):
            assert permit.wait(5)
            return {'points':[],'created':False}
    monkeypatch.setattr(backup_ui,'DailyBackups',lambda *a,**k:Service())
    monkeypatch.setattr(controller.settings,'load',lambda:{'path':str(tmp_path/'backups'),'days':14})
    monkeypatch.setattr(controller.settings,'snapshot',lambda:(b'',False))
    notifications=[];destruction=[];gui=threading.get_ident()
    controller.start();job=controller.thread
    # A finished signal precedes native teardown. This test-only pause makes
    # that legal Qt interval easier to observe, without replacing controller slots.
    def cleanup():
        time.sleep(.08)
        cleanup_complete.set()
    job.finished.connect(cleanup,Qt.ConnectionType.DirectConnection)
    controller.worker.destroyed.connect(lambda *_:destruction.append(threading.get_ident()==gui),Qt.ConnectionType.DirectConnection)
    def observe():
        if not controller.busy:
            notifications.append({'cleanup_complete':cleanup_complete.is_set(),'job_running':job.isRunning()})
    controller.changed.connect(observe,Qt.ConnectionType.DirectConnection)
    try:
        permit.set();wait(qapp,lambda:not controller.busy,seconds=5)
        assert notifications==[{'cleanup_complete':True,'job_running':False}] and destruction==[False],{
            'completion_notifications':notifications,'worker_destroyed_on_gui':destruction}
        assert page.workspace.restore_action.isEnabled()
    finally:
        permit.set();controller.stop.set()
        if isValid(job):assert job.wait(5000)
        controller.shutdown();page.deleteLater();qapp.processEvents()
