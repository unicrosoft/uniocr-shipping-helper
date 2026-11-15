"""Windows tray lifecycle. No startup registration, persistence or document IO."""
from pathlib import Path
import sys
from PySide6.QtCore import QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QSystemTrayIcon,QMenu
from .tray_notice import TrayNotice


def application_icon():
    root=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))
    return QIcon(str(root/'assets/uniocr.ico'))


class SystemTrayController(QObject):
    def __init__(self,window,enabled=True, *, actions=None, font_family='Malgun Gothic'):
        super().__init__(window)
        actions = window if actions is None else actions
        self.available=bool(enabled and QSystemTrayIcon.isSystemTrayAvailable())
        self.icon=None
        self.notice_shown=False
        self.notice=None
        self.product_name=getattr(actions,'product_name','유니 OCR')
        self.font_family = font_family
        if not self.available:
            return
        self.menu=QMenu(window)
        self.open_action=self.menu.addAction('다시 열기')
        self.open_action.triggered.connect(actions.reopen_window)
        self.menu.addSeparator()
        self.quit_action=self.menu.addAction('완전 종료')
        self.quit_action.triggered.connect(actions.request_exit)
        icon=window.windowIcon()
        self.icon=QSystemTrayIcon(application_icon() if icon.isNull() else icon,window)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.activated)
        self.window=actions
        self.update_shortcut(actions.capture_sequence,actions.capture_hotkey.registered)
        self.icon.show()

    def activated(self,reason):
        if reason==QSystemTrayIcon.ActivationReason.DoubleClick:
            self.window.reopen_window()

    def update_shortcut(self,sequence,registered):
        if self.icon is not None:
            state=f'화면 캡처 {sequence}' if registered else '단축키 등록 실패 · 설정에서 변경'
            self.icon.setToolTip(self.product_name+' · '+state)

    def notify_background(self):
        if self.icon is not None and not self.notice_shown:
            self.notice_shown=True
            self.notice=TrayNotice(self.icon.geometry(),registered=self.window.capture_hotkey.registered,product_name=self.product_name,font_family=self.font_family)
            self.notice.destroyed.connect(self.notice_closed)
            self.notice.show_notice()

    def notice_closed(self,*args):
        self.notice=None

    def dismiss_notice(self):
        if self.notice is not None:
            self.notice.close()

    def preparing_exit(self):
        self.dismiss_notice()
        if self.icon is not None:
            self.open_action.setEnabled(False)
            self.quit_action.setEnabled(False)
            self.icon.setToolTip(self.product_name+' · 작업을 정리하고 종료하는 중')

    def close(self):
        self.dismiss_notice()
        if self.icon is not None:
            self.icon.hide()
