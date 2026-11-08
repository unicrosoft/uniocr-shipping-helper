"""Per-user/session single instance via Windows kernel objects. No sockets or files."""
import ctypes
from ctypes import wintypes as W
import re
import time
from PySide6.QtCore import QTimer


class InstanceError(Exception):
    pass


class WindowsInstanceAPI:
    WAIT_OBJECT=0
    WAIT_ABANDONED=0x80
    WAIT_TIMEOUT=0x102

    def __init__(self):
        self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        self.user=ctypes.WinDLL('user32',use_last_error=True)
        self.advapi=ctypes.WinDLL('advapi32',use_last_error=True)
        self.enum_callback=ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
        signatures=[
            (self.kernel,'CreateMutexExW',[W.LPVOID,W.LPCWSTR,W.DWORD,W.DWORD],W.HANDLE),
            (self.kernel,'CreateEventExW',[W.LPVOID,W.LPCWSTR,W.DWORD,W.DWORD],W.HANDLE),
            (self.kernel,'WaitForSingleObject',[W.HANDLE,W.DWORD],W.DWORD),
            (self.kernel,'ReleaseMutex',[W.HANDLE],W.BOOL),
            (self.kernel,'SetEvent',[W.HANDLE],W.BOOL),(self.kernel,'ResetEvent',[W.HANDLE],W.BOOL),
            (self.kernel,'CloseHandle',[W.HANDLE],W.BOOL),(self.kernel,'GetCurrentProcess',[],W.HANDLE),
            (self.kernel,'LocalFree',[W.HLOCAL],W.HLOCAL),
            (self.advapi,'OpenProcessToken',[W.HANDLE,W.DWORD,ctypes.POINTER(W.HANDLE)],W.BOOL),
            (self.advapi,'GetTokenInformation',[W.HANDLE,ctypes.c_int,W.LPVOID,W.DWORD,ctypes.POINTER(W.DWORD)],W.BOOL),
            (self.advapi,'ConvertSidToStringSidW',[W.LPVOID,ctypes.POINTER(W.LPWSTR)],W.BOOL),
            (self.user,'SetPropW',[W.HWND,W.LPCWSTR,W.HANDLE],W.BOOL),
            (self.user,'GetPropW',[W.HWND,W.LPCWSTR],W.HANDLE),
            (self.user,'RemovePropW',[W.HWND,W.LPCWSTR],W.HANDLE),
            (self.user,'EnumWindows',[self.enum_callback,W.LPARAM],W.BOOL),
            (self.user,'GetWindowThreadProcessId',[W.HWND,ctypes.POINTER(W.DWORD)],W.DWORD),
            (self.user,'AllowSetForegroundWindow',[W.DWORD],W.BOOL)]
        for library,name,args,result in signatures:
            function=getattr(library,name)
            function.argtypes=args
            function.restype=result

    def user_sid(self):
        token=W.HANDLE()
        if not self.advapi.OpenProcessToken(self.kernel.GetCurrentProcess(),0x0008,ctypes.byref(token)):
            raise InstanceError('현재 Windows 사용자 정보를 확인하지 못했습니다.')
        try:
            size=W.DWORD()
            self.advapi.GetTokenInformation(token,1,None,0,ctypes.byref(size))
            if size.value==0:
                raise InstanceError('현재 Windows 사용자 정보를 읽지 못했습니다.')
            data=ctypes.create_string_buffer(size.value)
            if not self.advapi.GetTokenInformation(token,1,data,size,ctypes.byref(size)):
                raise InstanceError('현재 Windows 사용자 정보를 읽지 못했습니다.')
            # TOKEN_USER begins with SID_AND_ATTRIBUTES; its first member is PSID.
            sid=ctypes.cast(data,ctypes.POINTER(W.LPVOID))[0]
            text=W.LPWSTR()
            if not self.advapi.ConvertSidToStringSidW(sid,ctypes.byref(text)):
                raise InstanceError('현재 Windows 사용자 정보를 해석하지 못했습니다.')
            try:
                return text.value
            finally:
                self.kernel.LocalFree(text)
        finally:
            self.kernel.CloseHandle(token)

    def create_mutex(self,name):
        return self.kernel.CreateMutexExW(None,name,0,0x100001)

    def create_event(self,name,manual=False):
        return self.kernel.CreateEventExW(None,name,int(manual),0x100002)

    def wait(self,handle):
        return self.kernel.WaitForSingleObject(handle,0)

    def signal(self,handle):
        return bool(self.kernel.SetEvent(handle))

    def reset(self,handle):
        return bool(self.kernel.ResetEvent(handle))

    def close(self,handle):
        self.kernel.CloseHandle(handle)

    def release(self,handle):
        self.kernel.ReleaseMutex(handle)

    def mark(self,window,name):
        return bool(self.user.SetPropW(window,name,1))

    def unmark(self,window,name):
        self.user.RemovePropW(window,name)

    def allow_foreground(self,name):
        found=[]
        def visit(window,data):
            if self.user.GetPropW(window,name):
                pid=W.DWORD()
                self.user.GetWindowThreadProcessId(window,ctypes.byref(pid))
                if pid.value:
                    found.append(pid.value)
                    return False
            return True
        callback=self.enum_callback(visit)
        self.user.EnumWindows(callback,0)
        if len(found)==1:
            # Grant only this process, never ASFW_ANY; Windows may still deny focus.
            self.user.AllowSetForegroundWindow(found[0])
            return True
        return False


class SingleInstance:
    def __init__(self,namespace='Main',api=None):
        if not re.fullmatch(r'[A-Za-z0-9-]{1,48}',namespace):
            raise ValueError('Invalid instance namespace')
        self.api=api if api is not None else WindowsInstanceAPI()
        self.name='Local\\UniOCR.Instance.'+self.api.user_sid()+'.'+namespace
        self.mutex=self.ready=self.activation=None
        self.owner=False
        self.window=None
        self.timer=None
        self.accepting=False
        try:
            self.mutex=self.api.create_mutex(self.name+'.Mutex')
            self.ready=self.api.create_event(self.name+'.Ready',manual=True)
            self.activation=self.api.create_event(self.name+'.Open')
            if not all((self.mutex,self.ready,self.activation)):
                raise InstanceError('실행 상태를 확인하지 못했습니다. 기존 작업 보호를 위해 새 창을 열지 않았습니다.')
        except Exception:
            self.close()
            raise

    def enter(self, *, startup=False,timeout=10):
        if self.owner:
            return True
        deadline=time.monotonic()+timeout
        while True:
            result=self.api.wait(self.mutex)
            if result in (self.api.WAIT_OBJECT,self.api.WAIT_ABANDONED):
                self.owner=True
                if not self.api.reset(self.ready) or not self.api.reset(self.activation):
                    raise InstanceError('실행 준비 상태를 초기화하지 못했습니다.')
                return True
            if result!=self.api.WAIT_TIMEOUT:
                raise InstanceError('실행 중인 UniOCR 상태를 확인하지 못했습니다. 새 창은 열지 않았습니다.')
            if startup:
                return False
            if self.api.wait(self.ready)==self.api.WAIT_OBJECT and self.api.allow_foreground(self.name):
                if not self.api.signal(self.activation):
                    raise InstanceError('기존 UniOCR에 다시 열기를 요청하지 못했습니다. 트레이에서 다시 열어 주세요.')
                return False
            if time.monotonic()>=deadline:
                raise InstanceError('기존 UniOCR가 시작 또는 종료를 정리 중이거나 응답하지 않습니다. 잠시 뒤 다시 실행해 주세요. 새 창은 열지 않았습니다.')
            time.sleep(.05)

    def attach(self,window):
        if not self.owner:
            raise InstanceError('실행권을 확인하지 못했습니다.')
        self.window=int(window.winId())
        if not self.api.mark(self.window,self.name):
            raise InstanceError('기존 창을 찾기 위한 정보를 등록하지 못했습니다.')
        self.timer=QTimer(window)
        self.timer.setInterval(80)
        self.timer.timeout.connect(lambda:self.poll(window.reopen_window))
        window.instance_guard=self
        self.accepting=True
        if not self.api.signal(self.ready):
            self.stop_accepting()
            raise InstanceError('실행 준비 완료를 알리지 못했습니다.')
        self.timer.start()

    def poll(self,reopen):
        if self.accepting and self.api.wait(self.activation)==self.api.WAIT_OBJECT:
            reopen()

    def stop_accepting(self):
        self.accepting=False
        if self.timer is not None:
            self.timer.stop()
        if self.owner and self.ready:
            self.api.reset(self.ready)
        if self.window is not None:
            self.api.unmark(self.window,self.name)
            self.window=None

    def close(self):
        self.stop_accepting()
        if self.owner and self.mutex:
            self.api.release(self.mutex)
            self.owner=False
        for name in ('activation','ready','mutex'):
            handle=getattr(self,name,None)
            if handle:
                self.api.close(handle)
                setattr(self,name,None)
