"""Standalone UI-only preview; do not import production OCR/runtime/settings."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise PermissionError('OCR UI preview does not open databases or networks')
sys.addaudithook(audit)
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QComboBox
from uni_ui.design import apply_design
from ocr_preview_ui import OcrPreviewWorkspace
from ocr_preview_ui.workspace import SCREENS
from fixtures import synthetic_content


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 9번 OCR UI 단독 검토');self.resize(1920,1009)
        root=QWidget();layout=QVBoxLayout(root);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        selector=QWidget();top=QVBoxLayout(selector);top.setContentsMargins(32,16,32,0)
        self.selector=QComboBox();self.selector.setMinimumHeight(48)
        for code,title in SCREENS.items():self.selector.addItem(code+' · '+title,code)
        top.addWidget(self.selector);apply_design(selector);layout.addWidget(selector)
        self.page=OcrPreviewWorkspace(synthetic_content());layout.addWidget(self.page,1);self.setCentralWidget(root)
        self.selector.currentIndexChanged.connect(lambda:self.page.show_screen(self.selector.currentData()))
        self.page.screen_changed.connect(self.sync)

    def sync(self,code):
        with QSignalBlocker(self.selector):self.selector.setCurrentIndex(self.selector.findData(code))


def main():
    app=QApplication([]);window=PreviewWindow();window.showMaximized();return app.exec()
if __name__=='__main__':raise SystemExit(main())
