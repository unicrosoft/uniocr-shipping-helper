from types import SimpleNamespace
import pytest
from qa_capture_input import CaptureTestInput,CaptureInputFailure


class Native:
    def __init__(self,*,accepted=True,wrong=False):
        self.accepted=accepted;self.wrong=wrong;self.position=(7,8);self.buttons=[];self.moves=[]
        self.session=SimpleNamespace(start=None,end=None,finished=False)
    def SetPhysicalCursorPos(self,x,y):
        self.moves.append((x,y))
        if self.accepted and not self.wrong:self.position=(x,y)
        self.session.end=self.position
        return int(self.accepted)
    def mouse_event(self,flag,*_):
        self.buttons.append(flag)
        if flag==2:self.session.start=self.position
        else:self.session.finished=True


def driver(native,*,fail_wait=False):
    calls=[]
    def wait(predicate):
        calls.append('wait')
        if fail_wait or not predicate():raise TimeoutError('synthetic input event timeout')
    return CaptureTestInput(native,lambda:native.position,lambda:calls.append('pump'),wait),calls


@pytest.mark.parametrize('same_position',[False,True])
def test_rejected_move_fails_before_click_or_wait_even_with_zero_windows_error(same_position):
    native=Native(accepted=False);qa,calls=driver(native)
    point=native.position if same_position else (100,100)
    with pytest.raises(CaptureInputFailure) as failure:qa.drag(native.session,point,point)
    assert failure.value.details['phase']=='drag_start' and failure.value.details['native_error']==0
    assert failure.value.details['reason']=='cursor_move_failed'
    assert not native.buttons and not calls and native.session.start is None


def test_successful_api_with_wrong_physical_position_never_clicks():
    native=Native(wrong=True);qa,calls=driver(native)
    with pytest.raises(CaptureInputFailure,match='cursor_position_mismatch'):qa.drag(native.session,(100,100),(120,120))
    assert native.buttons==[] and not calls


def test_read_failure_is_specific_and_never_injects_click():
    native=Native();qa,calls=driver(native)
    def unreadable():raise OSError('private synthetic content')
    qa.cursor=unreadable
    with pytest.raises(CaptureInputFailure) as failure:qa.drag(native.session,(1,1),(2,2))
    assert failure.value.details['reason']=='cursor_read_failed'
    assert failure.value.details['error_type']=='OSError' and 'private synthetic content' not in str(qa.events)
    assert not native.buttons


@pytest.mark.parametrize('end',[(100,100),(130,140),(-200,140)])
def test_actual_pointer_states_are_still_required_including_empty_and_negative_coordinates(end):
    native=Native();qa,calls=driver(native)
    qa.drag(native.session,(100,100),end)
    assert native.buttons==[2,4] and native.moves==[(100,100),end]
    assert native.session.finished and native.session.end==end
    assert all(event.get('status')=='passed' for event in qa.events)


def test_pointer_timeout_stays_failure_and_releases_mouse_without_retrying():
    native=Native();qa,calls=driver(native,fail_wait=True)
    with pytest.raises(TimeoutError):qa.drag(native.session,(100,100),(120,120))
    assert native.buttons==[2,4] and native.moves==[(100,100)]
    assert qa.events[-1]=={'phase':'pointer_press','status':'failed','error_type':'TimeoutError'}


def test_end_move_failure_releases_mouse_and_keeps_native_failure():
    native=Native();qa,calls=driver(native)
    original=native.SetPhysicalCursorPos
    def move(x,y):
        if native.moves:native.accepted=False
        return original(x,y)
    native.SetPhysicalCursorPos=move
    with pytest.raises(CaptureInputFailure) as failure:qa.drag(native.session,(100,100),(120,120))
    assert failure.value.details['phase']=='drag_end' and native.buttons==[2,4]
    assert len(native.moves)==2


def test_foreground_fixture_click_uses_checked_native_position():
    native=Native();qa,calls=driver(native)
    qa.click((100,500));assert native.buttons==[2,4] and native.moves==[(100,500)]
    refused=Native(accepted=False);qa,calls=driver(refused)
    with pytest.raises(CaptureInputFailure):qa.click((100,500))
    assert refused.buttons==[] and not calls


def test_parent_tray_check_preserves_child_input_failure_reason(tmp_path,monkeypatch):
    import json
    import tray_verification
    def child(command,**_):
        from pathlib import Path
        destination=Path(command[-1]);(destination/'tray-probe.json').write_text(json.dumps({
            'passed':False,'checks':[],'error':'CaptureInputFailure: drag_start cursor_move_failed (Windows error 0)'}),encoding='utf-8')
        return SimpleNamespace(returncode=1,poll=lambda:1)
    monkeypatch.setattr(tray_verification.subprocess,'Popen',child)
    window=SimpleNamespace(capture_hotkey=SimpleNamespace(close=lambda:None))
    def check(value,message):assert value,message
    with pytest.raises(AssertionError,match='CaptureInputFailure: drag_start cursor_move_failed'):
        tray_verification.tray_checks(window,None,lambda predicate:check(predicate(),'child did not finish'),check,tmp_path)


def test_capture_preparation_failure_is_not_hidden_as_an_overlay_timeout():
    from capture_verification import capture_overlay
    session=SimpleNamespace(overlays=[])
    window=SimpleNamespace(capture_session=session,status=SimpleNamespace(text=lambda:'synthetic monitor mismatch'))
    def wait(predicate):
        assert not predicate()
        window.capture_session=None
        assert predicate()
    with pytest.raises(AssertionError,match='Capture preparation ended before overlays: synthetic monitor mismatch'):
        capture_overlay(window,wait)


def test_capture_overlay_requires_a_started_request_and_real_overlays():
    from capture_verification import capture_overlay
    window=SimpleNamespace(capture_session=None)
    with pytest.raises(AssertionError,match='request did not start'):
        capture_overlay(window,lambda _:pytest.fail('must fail before waiting'))
    session=SimpleNamespace(overlays=[]);window.capture_session=session
    def wait(predicate):
        assert not predicate();session.overlays.append(object());assert predicate()
    assert capture_overlay(window,wait) is session
