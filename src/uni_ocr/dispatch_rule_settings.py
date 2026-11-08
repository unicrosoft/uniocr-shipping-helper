"""One atomic settings key. Invalid rules never silently become live defaults."""
import json
from PySide6.QtCore import QSettings
from hotkey_settings import HotkeySettings,SettingsError
from dispatch_rules import defaults,encode,decode


class RuleSettings:
    KEY='shipping/dispatch_rules'
    def __init__(self,path=None):self.storage=HotkeySettings(path)

    def load(self):
        backend=self.storage.backend();backend.sync()
        if backend.status()!=QSettings.Status.NoError:return None,'배차 규칙 설정을 읽지 못해 자동 권장시각 계산을 보류합니다. 기존 출고와 직접 지정은 유지합니다.'
        if not backend.contains(self.KEY):return defaults(),''
        try:
            raw=backend.value(self.KEY)
            if not isinstance(raw,str):raise ValueError()
            return decode(json.loads(raw)),''
        except (ValueError,TypeError,KeyError):return None,'저장된 배차 규칙을 확인하지 못해 자동 권장시각 계산을 보류합니다. 규칙 설정에서 확인한 뒤 저장해 주세요. 기존 설정은 변경하지 않았습니다.'

    def save(self,rules):
        try:raw=json.dumps(encode(rules),ensure_ascii=False,separators=(',',':'))
        except ValueError as exc:raise SettingsError(str(exc)) from exc
        backend=self.storage.backend();backend.sync()
        if backend.status()!=QSettings.Status.NoError:raise SettingsError('배차 규칙 설정을 읽지 못했습니다. 기존 규칙과 출고는 유지합니다.')
        present=backend.contains(self.KEY);old=backend.value(self.KEY)
        backend.setValue(self.KEY,raw);backend.sync()
        if backend.status()==QSettings.Status.NoError:return
        if present:backend.setValue(self.KEY,old)
        else:backend.remove(self.KEY)
        backend.sync()
        raise SettingsError('배차 규칙을 저장하지 못했습니다. 기존 설정과 출고는 유지합니다. 저장 위치의 권한과 여유 공간을 확인해 주세요.')
