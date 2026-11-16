"""QA readiness must not bypass a real backup or send keys to a blocked editor."""
from types import SimpleNamespace as State
import pytest
from PySide6.QtCore import Qt
import input_probe


def backup(*,busy=False,failed=False,valid=True):
    return State(start_timer=State(isActive=lambda:busy),busy=busy,last_failed=failed,points=[{'valid':valid}])


def test_readiness_waits_for_actual_backup_completion_without_disabling_it(monkeypatch):
    b=backup(busy=True);calls=[]
    def events():
        calls.append('events')
        if len(calls)==2:b.start_timer=State(isActive=lambda:False);b.busy=False
    app=State(processEvents=events)
    monkeypatch.setattr(input_probe.QApplication,'activeModalWidget',lambda:None)
    input_probe.wait_startup_backup(app,State(shipping=State(backups=b)))
    assert len(calls)==2 and b.points==[{'valid':True}] and not b.last_failed


@pytest.mark.parametrize('b,modal,match',[
    (backup(failed=True),None,'failed'),(backup(valid=False),None,'failed'),
    (backup(busy=True),None,'not ready'),(backup(),object(),'competing modal'),
])
def test_backup_failure_timeout_or_other_modal_cannot_become_ready(monkeypatch,b,modal,match):
    monkeypatch.setattr(input_probe.QApplication,'activeModalWidget',lambda:modal)
    before=(b.busy,b.last_failed,list(b.points))
    with pytest.raises(AssertionError,match=match):
        input_probe.wait_startup_backup(State(processEvents=lambda:None),State(shipping=State(backups=b)),timeout=0)
    assert (b.busy,b.last_failed,b.points)==before


@pytest.mark.parametrize('blocked',['inactive','other_focus','modal','hidden','disabled','ready'])
def test_keyboard_requires_global_focus_and_no_competing_modal(monkeypatch,blocked):
    dialog=object();other=object();sent=[];observations=[]
    control=State(window=lambda:dialog,isVisible=lambda:blocked!='hidden',isEnabled=lambda:blocked!='disabled')
    app=State(processEvents=lambda:None,activeWindow=lambda:other if blocked=='inactive' else dialog,
              focusWidget=lambda:other if blocked=='other_focus' else control,activeModalWidget=lambda:other if blocked=='modal' else None)
    monkeypatch.setattr(input_probe.QTest,'keyClick',lambda *args:sent.append(args))
    def check(ok,label):assert ok,label
    def send():input_probe.send_ready_key(app,control,Qt.Key.Key_2,Qt.KeyboardModifier.AltModifier,check,observations)
    if blocked=='ready':send();assert len(sent)==1 and observations[0]['ready']
    else:
        with pytest.raises(AssertionError,match='unobstructed'):send()
        assert sent==[] and not observations[0]['ready']
