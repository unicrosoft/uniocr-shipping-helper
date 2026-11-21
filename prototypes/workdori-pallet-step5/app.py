"""Standalone UI preview. Never imported by the product application."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))

def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise PermissionError('UI-only preview: no database or network')
sys.addaudithook(audit)

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QComboBox
from uni_ui.design import apply_design
from pallet_ui import PalletWorkspace
from pallet_ui.workspace import SCREENS
from memory_demo import MemoryPalletPorts


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 5번 AJ·KPP UI 단독 검토');self.resize(1920,1009)
        root=QWidget();layout=QVBoxLayout(root);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        selector=QWidget();top=QVBoxLayout(selector);top.setContentsMargins(32,16,32,0)
        self.selector=QComboBox();self.selector.setMinimumHeight(48)
        for code,title in SCREENS.items():self.selector.addItem(code+' · '+title,code)
        top.addWidget(self.selector);apply_design(selector);layout.addWidget(selector)
        self.ports=MemoryPalletPorts();self.page=PalletWorkspace(self.ports);layout.addWidget(self.page,1);self.setCentralWidget(root)
        self.selector.currentIndexChanged.connect(self.select);self.page.screen_changed.connect(self.sync)

    def select(self):
        if not self.page.show_screen(self.selector.currentData()):self.sync(self.page.current_screen)

    def sync(self,code):
        with QSignalBlocker(self.selector):self.selector.setCurrentIndex(self.selector.findData(code))

    def closeEvent(self,event):
        if self.page.dialog is not None:event.ignore()
        elif self.page.dirty:event.ignore();self.page.request_leave(self.close)
        else:event.accept()


def main():
    app=QApplication([]);window=PreviewWindow();window.showMaximized();return app.exec()
if __name__=='__main__':raise SystemExit(main())
