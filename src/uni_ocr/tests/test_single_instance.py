import sys
from pathlib import Path
import pytest
from PySide6.QtWidgets import QApplication
sys.path.insert(0,str(Path(__file__).parents[1]))
from single_instance import SingleInstance,InstanceError,WindowsInstanceAPI
from test_app import qapp,pump,samples


class FakeAPI:
    WAIT_OBJECT=0
    WAIT_ABANDONED=0x80
    WAIT_TIMEOUT=0x102
    def __init__(self,mutex_result=0,ready=True,found=True):
        self.mutex_result=mutex_result
        self.ready=ready
        self.found=found
        self.closed=[]
        self.signals=[]
        self.resets=[]
        self.released=[]
        self.names=[]
    def user_sid(self):
        return 'S-1-5-21-Test'
    def create_mutex(self,name):
        self.names.append(name)
        return 1
    def create_event(self,name,manual=False):
        self.names.append(name)
        return 2 if manual else 3
    def wait(self,handle):
        if handle==1:
            return self.mutex_result
        return self.WAIT_OBJECT if self.ready else self.WAIT_TIMEOUT
    def signal(self,handle):
        self.signals.append(handle)
        return True
    def reset(self,handle):
        self.resets.append(handle)
        return True
    def close(self,handle):
        self.closed.append(handle)
    def release(self,handle):
        self.released.append(handle)
    def mark(self,window,name):
        return True
    def unmark(self,window,name):
        pass
    def allow_foreground(self,name):
        return self.found


@pytest.mark.parametrize('wait_result',[0,0x80])
def test_primary_and_abandoned_acquire_cleanup(wait_result):
    api=FakeAPI(wait_result)
    guard=SingleInstance('verify-unit',api=api)
    assert guard.enter() and guard.owner
    assert guard.enter()  # Do not recursively acquire the Windows mutex.
    assert all(name.startswith('Local\\UniOCR.Instance.S-1-5-21-Test.') for name in api.names)
    guard.close()
    guard.close()
    assert api.released==[1] and sorted(api.closed)==[1,2,3]


def test_secondary_handoff_does_not_release_primary_lock():
    api=FakeAPI(0x102)
    guard=SingleInstance('verify-unit',api=api)
    assert not guard.enter()
    assert api.signals==[3] and not guard.owner
    guard.close()
    assert not api.released and not api.resets


def test_duplicate_startup_is_quiet():
    api=FakeAPI(0x102,ready=False,found=False)
    guard=SingleInstance('verify-unit',api=api)
    assert not guard.enter(startup=True)
    assert not api.signals
    guard.close()


@pytest.mark.parametrize('ready,found',[(False,False),(True,False)])
def test_unready_or_unidentified_primary_fails_closed(ready,found):
    api=FakeAPI(0x102,ready=ready,found=found)
    guard=SingleInstance('verify-unit',api=api)
    with pytest.raises(InstanceError):
        guard.enter(timeout=0)
    assert not guard.owner and not api.signals
    guard.close()


def test_wait_error_fails_closed():
    guard=SingleInstance('verify-unit',api=FakeAPI(0xFFFFFFFF))
    with pytest.raises(InstanceError):
        guard.enter()
    guard.close()


def test_partial_creation_and_signal_error_release_handles():
    class Denied(FakeAPI):
        def create_event(self,name,manual=False):
            return None if manual else 3
    api=Denied()
    with pytest.raises(InstanceError):
        SingleInstance('verify-unit',api=api)
    assert sorted(api.closed)==[1,3]
    class SignalDenied(FakeAPI):
        def signal(self,handle):
            return False
    guard=SingleInstance('verify-unit',api=SignalDenied(0x102))
    with pytest.raises(InstanceError):
        guard.enter()
    guard.close()


@pytest.mark.parametrize('namespace',['','../Main','Global\\Main','x'*49])
def test_namespace_cannot_select_arbitrary_kernel_object(namespace):
    with pytest.raises(ValueError):
        SingleInstance(namespace,api=FakeAPI())


def test_poll_only_dispatches_while_accepting():
    api=FakeAPI()
    guard=SingleInstance('verify-unit',api=api)
    guard.enter()
    calls=[]
    guard.poll(lambda:calls.append(True))
    assert not calls
    guard.accepting=True
    guard.poll(lambda:calls.append(True))
    assert calls==[True]
    guard.stop_accepting()
    guard.poll(lambda:calls.append(True))
    assert calls==[True]
    guard.close()


def test_windows_user_identity_is_stable_and_handles_are_released():
    api=WindowsInstanceAPI()
    assert api.user_sid()==api.user_sid() and api.user_sid().startswith('S-1-')
    import uuid
    name='verify-'+uuid.uuid4().hex
    for _ in range(2):
        guard=SingleInstance(name)
        assert guard.enter(timeout=0)
        guard.close()


def test_real_process_duplicate_restore_startup_burst_and_crash(qapp,tmp_path):
    from app import MainWindow
    from instance_verification import instance_checks
    window=MainWindow(enable_tray=False)
    try:
        checks=[]
        def check(condition,name):
            assert condition,name
            checks.append(name)
        result=instance_checks(window,qapp,lambda predicate:pump(qapp,predicate,timeout=45),check,tmp_path)
        assert result['passed'] and len(checks)>=15
    finally:
        window.request_exit()
        pump(qapp,lambda:not window.thread.isRunning())

@pytest.mark.parametrize('startup',[False,True])
def test_application_secondary_never_constructs_window(qapp,monkeypatch,startup):
    import app
    class Secondary:
        closed=False
        def enter(self,**kwargs):
            return False
        def close(self):
            self.closed=True
    guard=Secondary()
    monkeypatch.setattr(app,'SingleInstance',lambda namespace:guard)
    created=[]
    assert app.run_application(qapp,startup=startup,window_factory=lambda:created.append(True),show_errors=False)==0
    assert not created and guard.closed


def test_initialization_failure_stops_worker_before_releasing_lock(qapp,monkeypatch):
    import app
    import uuid
    guard=SingleInstance('verify-'+uuid.uuid4().hex)
    monkeypatch.setattr(guard.api,'mark',lambda window,name:False)
    monkeypatch.setattr(app,'SingleInstance',lambda namespace:guard)
    windows=[]
    def create():
        window=app.MainWindow(enable_tray=False)
        windows.append(window)
        return window
    with pytest.raises(InstanceError):
        app.run_application(qapp,window_factory=create,show_errors=False)
    assert not windows[0].thread.isRunning() and not windows[0].capture_hotkey.registered
    assert not guard.owner and guard.mutex is None


def test_owner_reset_failure_releases_execution_right():
    class ResetDenied(FakeAPI):
        def reset(self,handle):
            return False
    api=ResetDenied()
    guard=SingleInstance('verify-unit',api=api)
    with pytest.raises(InstanceError):
        guard.enter()
    guard.close()
    assert api.released==[1] and sorted(api.closed)==[1,2,3]

def test_activation_preserves_in_flight_ocr(qapp,samples):
    import threading,uuid
    from PIL import Image
    from app import MainWindow
    window=MainWindow(enable_tray=True)
    guard=SingleInstance('verify-'+uuid.uuid4().hex)
    released=threading.Event()
    started=threading.Event()
    try:
        assert guard.enter()
        guard.attach(window)
        window.show()
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        previous=tuple(window.view.words)
        class Paused:
            def recognize(self,image,enhance=False):
                started.set()
                released.wait(10)
                return []
        window.worker.ocr=Paused()
        window.start(None,0,image=Image.new('RGB',(100,80),'white'))
        pump(qapp,started.is_set)
        window.close()
        guard.api.signal(guard.activation)
        pump(qapp,window.isVisible)
        assert window.busy and not window.worker.cancelled.is_set()
        assert tuple(window.view.words)==previous
        released.set()
        pump(qapp,lambda:not window.busy)
    finally:
        released.set()
        window.request_exit()
        pump(qapp,lambda:not window.thread.isRunning() and not window.tray.icon.isVisible())
        guard.close()


def test_observer_failure_cleans_up_before_releasing_lock(qapp,monkeypatch):
    import app,uuid
    guard=SingleInstance('verify-'+uuid.uuid4().hex)
    monkeypatch.setattr(app,'SingleInstance',lambda namespace:guard)
    windows=[]
    def create():
        window=app.MainWindow(enable_tray=False)
        windows.append(window)
        return window
    def fail(window,gate):
        raise RuntimeError('controlled observer failure')
    with pytest.raises(RuntimeError,match='controlled observer'):
        app.run_application(qapp,window_factory=create,observer=fail,show_errors=False)
    assert not windows[0].thread.isRunning() and not windows[0].capture_hotkey.registered
    assert guard.mutex is None and not guard.owner
