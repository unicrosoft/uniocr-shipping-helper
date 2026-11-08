"""One targeted local list preference; capture shortcut and other settings stay intact."""
from PySide6.QtCore import QSettings
from hotkey_settings import HotkeySettings,SettingsError
from shipping_priority import SORT_MODES


class SortSettings:
    KEY='shipping/list_sort'
    def __init__(self,path=None):self.storage=HotkeySettings(path)

    def load(self):
        backend=self.storage.backend();backend.sync()
        if backend.status()!=QSettings.Status.NoError:return 'priority','목록 정렬 설정을 읽지 못해 기본 상차일순을 표시합니다. 기존 설정은 변경하지 않았습니다.'
        mode=backend.value(self.KEY,'priority')
        if not isinstance(mode,str) or mode not in SORT_MODES:return 'priority','저장된 목록 정렬을 확인하지 못해 기본 상차일순을 표시합니다. 정렬 메뉴에서 다시 선택할 수 있습니다.'
        return mode,''

    def save(self,mode):
        if not isinstance(mode,str) or mode not in SORT_MODES:raise SettingsError('정렬 메뉴에서 표시 순서를 선택해 주세요.')
        backend=self.storage.backend();backend.sync()
        if backend.status()!=QSettings.Status.NoError:raise SettingsError('정렬 설정을 읽지 못했습니다. 기존 정렬과 설정은 유지합니다.')
        present=backend.contains(self.KEY);previous=backend.value(self.KEY)
        backend.setValue(self.KEY,mode);backend.sync()
        if backend.status()==QSettings.Status.NoError:return
        if present:backend.setValue(self.KEY,previous)
        else:backend.remove(self.KEY)
        backend.sync()
        raise SettingsError('정렬 설정을 저장하지 못했습니다. 기존 표시 순서와 설정은 유지합니다. 저장 위치의 접근 권한과 여유 공간을 확인해 주세요.')
