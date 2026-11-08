"""Checked native input for explicit capture QA only; never used by normal capture."""
import ctypes


class CaptureInputFailure(RuntimeError):
    def __init__(self, details):
        self.details=dict(details)
        super().__init__('Capture QA input failed at '+details['phase']+': '+details['reason']+
                         ' (Windows error '+str(details.get('native_error',0))+').')


class CaptureTestInput:
    def __init__(self,user,cursor,process_events,wait):
        self.user=user;self.cursor=cursor;self.process_events=process_events;self.wait=wait
        self.events=[]

    def move(self,point,phase):
        ctypes.set_last_error(0)
        accepted=bool(self.user.SetPhysicalCursorPos(*point))
        error=ctypes.get_last_error()
        event={'phase':phase,'target':list(point),'move_accepted':accepted,'native_error':error}
        self.events.append(event)
        try:event['actual']=list(self.cursor())
        except Exception as exc:
            event.update(reason='cursor_read_failed',error_type=type(exc).__name__)
            raise CaptureInputFailure(event) from exc
        if not accepted or event['actual']!=list(point):
            event['reason']='cursor_move_failed' if not accepted else 'cursor_position_mismatch'
            raise CaptureInputFailure(event)
        event['status']='passed'

    def wait_for(self,predicate,phase):
        event={'phase':phase,'status':'waiting'};self.events.append(event)
        try:self.wait(predicate)
        except Exception as exc:
            event.update(status='failed',error_type=type(exc).__name__)
            raise
        event['status']='passed'

    def drag(self,session,start,end):
        self.move(start,'drag_start')
        self.process_events()
        pressed=False
        try:
            pressed=True;self.user.mouse_event(0x0002,0,0,0,0)
            self.wait_for(lambda:session.start==start,'pointer_press')
            self.move(end,'drag_end')
            if start!=end:self.wait_for(lambda:session.end==end,'pointer_move')
            self.user.mouse_event(0x0004,0,0,0,0);pressed=False
            self.wait_for(lambda:session.finished,'pointer_release')
        finally:
            if pressed:self.user.mouse_event(0x0004,0,0,0,0)

    def click(self,point):
        self.move(point,'fixture_activation')
        try:self.user.mouse_event(0x0002,0,0,0,0)
        finally:self.user.mouse_event(0x0004,0,0,0,0)
