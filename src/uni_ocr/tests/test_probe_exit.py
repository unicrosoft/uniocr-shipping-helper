"""QA shutdown must respect the real capture guard, including failed checks."""
from types import SimpleNamespace as State

from work_calendar import probe


def test_probe_exit_waits_for_capture_without_bypassing_shutdown(monkeypatch):
    events=[]
    backups=State(capture_dialog=object())
    def process_events():
        events.append('events')
        backups.capture_dialog=None
    def request_exit():
        assert backups.capture_dialog is None
        events.append('exit')
    backups.shutdown=lambda:events.append('forced-shutdown')
    composition=State(backups=backups,request_exit=request_exit)
    monkeypatch.setattr(probe.QTest,'qWait',lambda *_:None)
    report={'errors':['original failed assertion']}
    probe.finish_verification(State(processEvents=process_events),composition,report)
    assert events==['events','exit']
    assert report['errors']==['original failed assertion']


def test_probe_exit_timeout_keeps_failure_and_cleans_only_owned_backup():
    events=[]
    backups=State(capture_dialog=object(),shutdown=lambda:events.append('owned-shutdown'))
    composition=State(backups=backups,request_exit=lambda:events.append('exit'))
    report={'errors':['original failed assertion']}
    probe.finish_verification(State(processEvents=lambda:None),composition,report,timeout=0)
    assert events==['owned-shutdown','exit']
    assert report['errors']==['original failed assertion','Synthetic QA backup did not finish before exit']


def test_probe_exit_without_capture_needs_no_extra_delay():
    events=[]
    composition=State(backups=None,request_exit=lambda:events.append('exit'))
    report={'errors':[]}
    probe.finish_verification(State(processEvents=lambda:events.append('unneeded-events')),composition,report)
    assert events==['exit'] and report['errors']==[]
