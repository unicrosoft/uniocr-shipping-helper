"""Opt-in QA protocol must acknowledge completed work, including nested Qt events."""
import json,time
import pytest
from types import SimpleNamespace
from PySide6.QtCore import QObject
from test_app import qapp


def test_probe_never_reports_reopen_complete_during_nested_restore(qapp,tmp_path,monkeypatch):
    import app,instance_verification as probe
    (tmp_path/'config.json').write_text(json.dumps({'namespace':'verify-'+'a'*32}),encoding='utf-8')
    state_path=tmp_path/'state.json';observed=[];created=[]
    def pump_until(predicate):
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            qapp.processEvents()
            if predicate():return
            time.sleep(.005)
        raise AssertionError('synthetic timer observation timed out')
    class Window(QObject):
        def __init__(self,*args,**kwargs):
            super().__init__();created.append(self)
            self.busy=False;self.path=None;self.closing=False
            self.capture_sequence='Ctrl+F2';self.capture_hotkey=SimpleNamespace(registered=True)
            self.settings_dialog=None;self.capture_session=None
            self.view=SimpleNamespace(selected=set(),words=[],select=lambda ids:None,zoom=lambda value:None,
                transform=lambda:SimpleNamespace(m11=lambda:1.0),sceneRect=lambda:SimpleNamespace(width=lambda:900.0))
        def start(self,*args,**kwargs):self.path='synthetic'
        def isVisible(self):return True
        def isMinimized(self):return False
        def devicePixelRatioF(self):return 1.0
        def request_exit(self):pass
        def reopen_window(self):
            # A window restore can process Qt events before returning to its caller.
            prior=state_path.stat().st_mtime_ns
            pump_until(lambda:state_path.stat().st_mtime_ns!=prior)
            observed.append(json.loads(state_path.read_text(encoding='utf-8'))['activations'])
    def run(application,*,window_factory,observer,**kwargs):
        window=window_factory();observer(window,None)
        pump_until(state_path.exists)
        window.reopen_window()
        pump_until(lambda:json.loads(state_path.read_text(encoding='utf-8'))['activations']==1)
        return 0
    monkeypatch.setattr(app,'MainWindow',Window);monkeypatch.setattr(app,'run_application',run)
    monkeypatch.setattr(probe,'QApplication',lambda args:qapp)
    try:
        assert probe.instance_probe(tmp_path)==0
        assert observed==[0], 'a restore still running must not be reported as completed'
        events=[json.loads(line) for line in (tmp_path/'observations-owner.jsonl').read_text(encoding='utf-8').splitlines()]
        assert [(event['phase'],event['state']['activations']) for event in events]==[
            ('restore-started',0),('restore-completed',1)]
    finally:
        for window in created:window.deleteLater()
        qapp.processEvents()


@pytest.mark.parametrize('fail',[False,True])
def test_request_ack_follows_action_and_reentrant_poll_cannot_repeat_it(fail):
    from instance_verification import complete_probe_request
    runtime={'last_request':0};request={'id':1,'action':'settings'};calls=[]
    def action(name):
        calls.append(name)
        assert runtime['last_request']==0 and runtime['pending_request']==1
        assert not complete_probe_request(runtime,request,lambda action:pytest.fail('request repeated during nested event'))
        if fail:raise RuntimeError('synthetic setup failure')
    assert complete_probe_request(runtime,request,action)
    assert calls==['settings'] and runtime['last_request']==1 and runtime['pending_request'] is None
    assert runtime['request_error']==({'action':'settings','type':'RuntimeError'} if fail else None)
    assert not complete_probe_request(runtime,request,lambda name:pytest.fail('completed request repeated'))


@pytest.mark.parametrize('key,value',[
    ('settings_open',False),('settings_visible',False),('settings_token',2),('settings_edit','Ctrl+F2'),
    ('startup_edit',False),('shortcut','Ctrl+Shift+F7'),('pid',2)])
def test_unsaved_comparison_rejects_each_real_state_loss(key,value):
    from instance_verification import settings_preserved
    before=dict(settings_open=True,settings_visible=True,settings_token=1,settings_edit='Ctrl+Shift+F7',
        startup_edit=True,shortcut='Ctrl+F2',pid=1)
    assert settings_preserved(before,dict(before))
    after={**before,key:value}
    assert not settings_preserved(before,after)
