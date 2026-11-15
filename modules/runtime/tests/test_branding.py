"""Brand ownership across modules; synthetic repositories, no real settings."""
from pathlib import Path
import pytest
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QDialog


def pixels(icon,size=32):
    image=icon.pixmap(size,size).toImage()
    assert not image.isNull()
    return image.convertToFormat(image.Format.Format_RGBA8888)


@pytest.mark.parametrize('mode',['menu','ocr','shipping'])
def test_module_and_owned_dialog_keep_their_brand(qapp,assembled,mode):
    from tray_controller import application_icon
    composition=assembled(mode);host=composition.host
    assets=Path(__file__).resolve().parents[3]/'src/uni_ocr/assets'
    expected=QIcon(str(assets/'workdori.ico')) if mode=='menu' else application_icon()
    assert not expected.isNull()
    before=composition.store.connection.serialize() if composition.store is not None else None
    assert pixels(host.windowIcon())==pixels(expected)
    dialog=QDialog(host);dialog.show();qapp.processEvents()
    try:assert pixels(dialog.windowIcon())==pixels(expected)
    finally:dialog.close();dialog.deleteLater();qapp.processEvents()
    if composition.store is not None:assert composition.store.connection.serialize()==before


def test_tray_uses_owner_icon_and_preserves_default_fallback(qapp,monkeypatch):
    import tray_controller as tray
    from PySide6.QtWidgets import QMainWindow
    from PySide6.QtCore import QObject,Signal
    class FakeIcon(QObject):
        activated=Signal(object)
        @staticmethod
        def isSystemTrayAvailable():return True
        def __init__(self,icon,window):super().__init__(window);self.value=icon
        def setContextMenu(self,value):pass
        def setToolTip(self,value):pass
        def show(self):pass
        def hide(self):pass
    class Actions:
        product_name='합성 아이콘 검사'
        capture_sequence='Ctrl+F2'
        capture_hotkey=type('Hotkey',(),{'registered':True})()
        def reopen_window(self):pass
        def request_exit(self):pass
    monkeypatch.setattr(tray,'QSystemTrayIcon',FakeIcon)
    window=QMainWindow()
    expected=QIcon(str(Path(__file__).resolve().parents[3]/'src/uni_ocr/assets/workdori.ico'))
    assert not expected.isNull()
    window.setWindowIcon(expected)
    controller=tray.SystemTrayController(window,actions=Actions())
    try:assert pixels(controller.icon.value)==pixels(expected)
    finally:controller.close()
    window.setWindowIcon(QIcon())
    controller=tray.SystemTrayController(window,actions=Actions())
    try:assert pixels(controller.icon.value)==pixels(tray.application_icon())
    finally:controller.close();window.deleteLater()
