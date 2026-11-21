"""QA-only OS mutex: GUI suites share input/clipboard even with isolated DBs."""
import ctypes
from contextlib import contextmanager
NAME='Local\\Workdori.StabilityStep1.20261120.GuiChecks'
class NativeVerificationBusy(RuntimeError):pass
@contextmanager
def exclusive_native_run():
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p];api.CreateMutexW.restype=ctypes.c_void_p
    api.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_ulong];api.WaitForSingleObject.restype=ctypes.c_ulong
    api.ReleaseMutex.argtypes=[ctypes.c_void_p];api.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=api.CreateMutexW(None,False,NAME)
    if not handle:raise OSError(ctypes.get_last_error(),'Cannot reserve native QA resources')
    acquired=False
    try:
        state=api.WaitForSingleObject(handle,0)
        if state==0x102:raise NativeVerificationBusy('Another native GUI verification is already running')
        if state not in (0,0x80):raise OSError(ctypes.get_last_error(),'Cannot reserve native QA resources')
        acquired=True
        yield
    finally:
        if acquired:api.ReleaseMutex(handle)
        api.CloseHandle(handle)
