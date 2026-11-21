"""Standalone N26-N28 UI review. Real settings and backup services are absent."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect') or event.startswith(('winreg.CreateKey','winreg.SetValue','winreg.Delete')):
        raise PermissionError('Settings UI preview does not access databases, networks or registry writes')
sys.addaudithook(audit)
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QComboBox
from uni_ui.design import apply_design
from settings_preview_ui import SettingsPreviewWorkspace
from settings_preview_ui.workspace import SCREENS
from fixtures import synthetic_values


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 10번 설정 백업 UI 단독 검토');self.resize(1920,1009)
        root=QWidget();layout=QVBoxLayout(root);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        selector=QWidget();top=QVBoxLayout(selector);top.setContentsMargins(32,16,32,0)
        self.selector=QComboBox();self.selector.setMinimumHeight(48)
        for code,title in SCREENS.items():self.selector.addItem(code+' · '+title,code)
        top.addWidget(self.selector);apply_design(selector);layout.addWidget(selector)
        self.page=SettingsPreviewWorkspace(synthetic_values());layout.addWidget(self.page,1);self.setCentralWidget(root)
        self.selector.currentIndexChanged.connect(self.select);self.page.screen_changed.connect(self.sync)

    def select(self):
        if not self.page.show_screen(self.selector.currentData()):self.sync(self.page.current_code)
    def sync(self,code):
        with QSignalBlocker(self.selector):self.selector.setCurrentIndex(self.selector.findData(code))
    def closeEvent(self,event):
        if self.page.dialog is not None:event.ignore()
        else:event.accept()


def main():
    app=QApplication([]);window=PreviewWindow();window.showMaximized();return app.exec()
if __name__=='__main__':raise SystemExit(main())
