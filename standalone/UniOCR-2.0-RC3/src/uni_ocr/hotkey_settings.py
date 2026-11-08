"""Capture shortcut validation and one local, per-user preference."""
import ctypes
from ctypes import wintypes as W
from dataclasses import dataclass
from pathlib import Path
from PySide6.QtCore import Qt, QSettings, QStandardPaths
from PySide6.QtGui import QKeySequence

DEFAULT_CAPTURE_SHORTCUT='Ctrl+F2'


@dataclass(frozen=True)
class HotkeySpec:
    sequence: str
    modifiers: int
    virtual_key: int

    @property
    def signature(self):
        return self.modifiers,self.virtual_key


def hotkey_spec(sequence):
    keys=QKeySequence(sequence)
    if keys.count()!=1:
        raise ValueError('단축키 입력 칸을 선택하고 한 가지 키 조합을 눌러 주세요.')
    combination=keys[0]
    key=int(combination.key())
    modifiers=combination.keyboardModifiers()
    supported=(Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.AltModifier|
               Qt.KeyboardModifier.ShiftModifier|Qt.KeyboardModifier.MetaModifier|Qt.KeyboardModifier.KeypadModifier)
    if modifiers.value & ~supported.value:
        raise ValueError('이 키 조합은 전역 단축키로 사용할 수 없습니다. 다른 조합을 선택해 주세요.')
    native=0
    for flag,value in [(Qt.KeyboardModifier.ControlModifier,2),(Qt.KeyboardModifier.AltModifier,1),
                       (Qt.KeyboardModifier.ShiftModifier,4),(Qt.KeyboardModifier.MetaModifier,8)]:
        if modifiers & flag:
            native|=value
    special={int(k):v for k,v in [
        (Qt.Key.Key_Backspace,0x08),(Qt.Key.Key_Tab,0x09),(Qt.Key.Key_Return,0x0D),
        (Qt.Key.Key_Enter,0x0D),(Qt.Key.Key_Pause,0x13),(Qt.Key.Key_CapsLock,0x14),
        (Qt.Key.Key_Escape,0x1B),(Qt.Key.Key_Space,0x20),(Qt.Key.Key_PageUp,0x21),
        (Qt.Key.Key_PageDown,0x22),(Qt.Key.Key_End,0x23),(Qt.Key.Key_Home,0x24),
        (Qt.Key.Key_Left,0x25),(Qt.Key.Key_Up,0x26),(Qt.Key.Key_Right,0x27),
        (Qt.Key.Key_Down,0x28),(Qt.Key.Key_Print,0x2C),(Qt.Key.Key_Insert,0x2D),
        (Qt.Key.Key_Delete,0x2E),(Qt.Key.Key_Help,0x2F),(Qt.Key.Key_Menu,0x5D),
        (Qt.Key.Key_NumLock,0x90),(Qt.Key.Key_ScrollLock,0x91)]}
    if modifiers & Qt.KeyboardModifier.KeypadModifier and ord('0')<=key<=ord('9'):
        virtual=0x60+key-ord('0')
    elif modifiers & Qt.KeyboardModifier.KeypadModifier and key in map(ord,'*+-./'):
        virtual={ord('*'):0x6A,ord('+'):0x6B,ord('-'):0x6D,ord('.'):0x6E,ord('/'):0x6F}[key]
    elif int(Qt.Key.Key_F1)<=key<=int(Qt.Key.Key_F24):
        virtual=0x70+key-int(Qt.Key.Key_F1)
    elif ord('A')<=key<=ord('Z') or ord('0')<=key<=ord('9'):
        virtual=key
    elif key in special:
        virtual=special[key]
    elif 0x21<=key<=0x7E:
        # OEM punctuation depends on the active Windows keyboard layout.
        user=ctypes.WinDLL('user32',use_last_error=True)
        user.GetKeyboardLayout.argtypes=[W.DWORD]
        user.GetKeyboardLayout.restype=W.HANDLE
        user.VkKeyScanExW.argtypes=[W.WCHAR,W.HANDLE]
        user.VkKeyScanExW.restype=ctypes.c_short
        mapped=user.VkKeyScanExW(chr(key),user.GetKeyboardLayout(0))
        shift=(mapped>>8)&0xFF
        if mapped==-1 or shift & ~7:
            raise ValueError('현재 키보드에서 이 키를 전역 단축키로 사용할 수 없습니다. 다른 키를 선택해 주세요.')
        virtual=mapped&0xFF
        for flag,value in [(1,4),(2,2),(4,1)]:
            if shift & flag:
                native|=value
    else:
        raise ValueError('이 키를 전역 단축키로 사용할 수 없습니다. 다른 키 조합을 선택해 주세요.')
    return HotkeySpec(keys.toString(QKeySequence.SequenceFormat.PortableText),native,virtual)


class SettingsError(Exception):
    pass


class HotkeySettings:
    KEY='capture/shortcut'

    def __init__(self,path=None):
        # Stable across EXE folders and versions; never next to a company document.
        self.path=Path(path) if path is not None else Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.GenericConfigLocation))/'UniOCR'/'settings.ini'

    def backend(self):
        settings=QSettings(str(self.path),QSettings.Format.IniFormat)
        settings.setFallbacksEnabled(False)
        settings.setAtomicSyncRequired(True)
        return settings

    def load(self):
        settings=self.backend()
        settings.sync()
        if settings.status()!=QSettings.Status.NoError:
            return DEFAULT_CAPTURE_SHORTCUT,'단축키 설정 파일이 손상되었거나 접근할 수 없어 기본 Ctrl+F2를 사용합니다. 기존 설정 파일은 변경하지 않습니다.'
        value=settings.value(self.KEY,DEFAULT_CAPTURE_SHORTCUT)
        try:
            if not isinstance(value,str):
                raise ValueError('invalid setting')
            return hotkey_spec(value).sequence,''
        except (ValueError,TypeError):
            return DEFAULT_CAPTURE_SHORTCUT,'저장된 단축키를 사용할 수 없어 기본 Ctrl+F2를 사용합니다. 설정 화면에서 다시 선택해 주세요.'

    def save(self,sequence):
        sequence=hotkey_spec(sequence).sequence
        settings=self.backend()
        settings.sync()
        if settings.status()!=QSettings.Status.NoError:
            raise SettingsError('설정 파일을 읽지 못해 저장하지 않았습니다. 기존 단축키를 유지합니다. 저장 위치의 접근 권한을 확인해 주세요.')
        present=settings.contains(self.KEY)
        previous=settings.value(self.KEY)
        settings.setValue(self.KEY,sequence)
        settings.sync()
        if settings.status()!=QSettings.Status.NoError:
            # Undo Qt's pending in-memory value as well as any partial sync, so a
            # later event-loop flush cannot silently apply a rejected setting.
            if present:
                settings.setValue(self.KEY,previous)
            else:
                settings.remove(self.KEY)
            settings.sync()
            raise SettingsError('설정을 저장하지 못했습니다. 기존 단축키를 유지합니다. 저장 위치의 접근 권한과 여유 공간을 확인한 뒤 다시 시도해 주세요.')
