"""Keep every GUI regression independent of the user's real saved preferences."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]))


@pytest.fixture(autouse=True)
def isolated_preferences(tmp_path,monkeypatch):
    import app
    from hotkey_settings import HotkeySettings
    from dispatch_rule_settings import RuleSettings
    from startup_verification import isolated_startup
    monkeypatch.setattr(app,'WindowsStartup',lambda executable=None:isolated_startup())
    monkeypatch.setattr(app,'HotkeySettings',lambda:HotkeySettings(tmp_path/'settings.ini'))
    # Parentless legacy editor fixtures otherwise read the user's default rules.
    rules_initialize=RuleSettings.__init__
    def isolated_rules(self,path=None):
        rules_initialize(self,tmp_path/'dispatch-rules.ini' if path is None else path)
    monkeypatch.setattr(RuleSettings,'__init__',isolated_rules)
    initialize=app.MainWindow.__init__
    def foreground_window(self,*args,**kwargs):
        kwargs.setdefault('enable_tray',False)
        initialize(self,*args,**kwargs)
    monkeypatch.setattr(app.MainWindow,'__init__',foreground_window)
    from PySide6.QtWidgets import QApplication
    application=QApplication.instance()
    quit_mode=application.quitOnLastWindowClosed() if application is not None else True
    yield
    application=QApplication.instance()
    if application is not None:
        application.setQuitOnLastWindowClosed(quit_mode)
