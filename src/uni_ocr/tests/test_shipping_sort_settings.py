import subprocess
import sys
from pathlib import Path
import pytest
from PySide6.QtCore import QSettings
from hotkey_settings import HotkeySettings,SettingsError
from shipping_sort_settings import SortSettings


@pytest.mark.parametrize('mode',('priority','arrival','registered'))
def test_sort_preference_targeted_save_and_fresh_process(tmp_path,mode):
    path=tmp_path/'preferences.ini';hotkey=HotkeySettings(path);hotkey.save('Ctrl+F2')
    backend=hotkey.backend();backend.setValue('future/keep','unchanged');backend.sync()
    settings=SortSettings(path);settings.save(mode)
    code='from shipping_sort_settings import SortSettings;import sys;print(SortSettings(sys.argv[1]).load()[0])'
    result=subprocess.run([sys.executable,'-c',code,str(path)],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True)
    assert result.returncode==0 and result.stdout.strip()==mode
    assert hotkey.load()==('Ctrl+F2','') and hotkey.backend().value('future/keep')=='unchanged'


def test_default_and_invalid_sort_never_rewrite_settings(tmp_path):
    settings=SortSettings(tmp_path/'preferences.ini')
    assert settings.load()==('priority','') and not settings.storage.path.exists()
    backend=settings.storage.backend();backend.setValue(settings.KEY,'unrecognized');backend.sync()
    before=settings.storage.path.read_bytes()
    value,warning=settings.load();assert value=='priority' and warning
    assert settings.storage.path.read_bytes()==before


@pytest.mark.parametrize('present',(False,True))
def test_failed_sort_save_restores_pending_key_and_preserves_other_preferences(tmp_path,monkeypatch,present):
    settings=SortSettings(tmp_path/'unused.ini')
    class Backend:
        def __init__(self):self.values={'capture/shortcut':'Ctrl+F2',**({settings.KEY:'registered'} if present else {})};self.failed=False
        def sync(self):pass
        def status(self):return QSettings.Status.AccessError if self.failed else QSettings.Status.NoError
        def contains(self,key):return key in self.values
        def value(self,key):return self.values.get(key)
        def setValue(self,key,value):self.values[key]=value;self.failed=True
        def remove(self,key):self.values.pop(key,None)
    backend=Backend();before=dict(backend.values);monkeypatch.setattr(settings.storage,'backend',lambda:backend)
    with pytest.raises(SettingsError,match='기존 표시 순서'):settings.save('arrival')
    assert backend.values==before
