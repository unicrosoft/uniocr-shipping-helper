"""Opt-in per-user Windows logon registration. Never touch unrelated Run values."""
import ctypes
from ctypes import wintypes as W
from dataclasses import dataclass
from pathlib import Path
import winreg

STARTUP_FLAG='--uniocr-startup'
RUN_KEY=r'Software\Microsoft\Windows\CurrentVersion\Run'
VALUE_NAME='UniOCR'
MODULES=('menu','ocr','shipping')


class StartupError(Exception):
    pass


@dataclass(frozen=True)
class RunValue:
    data: object
    kind: int


@dataclass(frozen=True)
class StartupState:
    value: RunValue | None
    enabled: bool


@dataclass(frozen=True)
class StartupChange:
    before: RunValue | None
    after: RunValue | None


class WindowsRunValue:
    def __init__(self,key=RUN_KEY,name=VALUE_NAME):
        self.key,self.name=key,name

    def read(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,self.key,0,winreg.KEY_QUERY_VALUE) as key:
                data,kind=winreg.QueryValueEx(key,self.name)
                return RunValue(data,kind)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise StartupError('Windows 자동 실행 설정을 읽지 못했습니다. 기존 등록은 변경하지 않았습니다.') from exc

    def write(self,value):
        try:
            if value is None:
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,self.key,0,winreg.KEY_SET_VALUE) as key:
                        winreg.DeleteValue(key,self.name)
                except FileNotFoundError:
                    pass
            else:
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,self.key,0,winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key,self.name,0,value.kind,value.data)
        except OSError as exc:
            raise StartupError('Windows 자동 실행 설정을 변경하지 못했습니다. 접근 권한이나 회사 정책을 확인해 주세요.') from exc


def command_arguments(command):
    if not isinstance(command,str) or not command.strip() or '\x00' in command:
        return []
    shell=ctypes.WinDLL('shell32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    shell.CommandLineToArgvW.argtypes=[W.LPCWSTR,ctypes.POINTER(ctypes.c_int)]
    shell.CommandLineToArgvW.restype=ctypes.POINTER(W.LPWSTR)
    kernel.LocalFree.argtypes=[W.HLOCAL]
    kernel.LocalFree.restype=W.HLOCAL
    count=ctypes.c_int()
    pointer=shell.CommandLineToArgvW(command,ctypes.byref(count))
    if not pointer:
        return []
    try:
        return [pointer[i] for i in range(count.value)]
    finally:
        kernel.LocalFree(pointer)


def owns_value(value):
    if value is None or value.kind!=winreg.REG_SZ:
        return False
    args=command_arguments(value.data)
    shape=(len(args)==2 or len(args)==4 and args[2]=='--module' and args[3] in MODULES)
    return (shape and args[1]==STARTUP_FLAG and Path(args[0]).is_absolute()
            and Path(args[0]).suffix.lower()=='.exe')


class WindowsStartup:
    def __init__(self,executable=None,backend=None,*,module=None):
        if module is not None and module not in MODULES:raise ValueError('Unsupported startup module')
        self.executable=Path(executable).absolute() if executable is not None else None
        self.backend=backend if backend is not None else WindowsRunValue()
        self.module=module

    @property
    def can_enable(self):
        return self.executable is not None

    def desired_value(self):
        if self.executable is None or not self.executable.is_file() or self.executable.suffix.lower()!='.exe':
            raise StartupError('자동 실행은 배포 EXE에서 설정해 주세요. 실행 파일이 이동되거나 삭제되지 않았는지 확인해 주세요.')
        path=str(self.executable)
        if '"' in path or '\x00' in path:
            raise StartupError('실행 파일 위치를 등록할 수 없습니다. 다른 폴더에서 다시 시도해 주세요.')
        command=f'"{path}" {STARTUP_FLAG}'
        if self.module is not None:command+=' --module '+self.module
        # Windows documents a 260-character Run command limit.
        if len(command.encode('utf-16-le'))//2>260:
            raise StartupError('실행 파일 경로가 너무 깁니다. 더 짧은 폴더로 옮긴 뒤 자동 실행을 설정해 주세요.')
        return RunValue(command,winreg.REG_SZ)

    def load(self):
        value=self.backend.read()
        if value is not None and not owns_value(value):
            raise StartupError('UniOCR 이름의 다른 자동 실행 등록이 있어 변경하지 않습니다. 기존 등록은 보존됩니다.')
        return StartupState(value,value is not None)

    def apply(self,enabled,expected):
        current=self.load()
        if current!=expected:
            raise StartupError('Windows 자동 실행 상태가 다른 곳에서 변경되었습니다. 설정 창을 다시 열어 확인해 주세요.')
        after=self.desired_value() if enabled else None
        if current.value==after:
            return None
        self.backend.write(after)
        return StartupChange(current.value,after)

    def rollback(self,change):
        if change is None:
            return
        if self.backend.read()!=change.after:
            raise StartupError('자동 실행 상태가 다른 곳에서 변경되어 이전 값으로 되돌리지 않았습니다. 설정을 다시 확인해 주세요.')
        self.backend.write(change.before)
