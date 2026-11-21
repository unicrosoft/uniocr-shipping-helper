"""Shared date vertical alignment in the current v1.3 UI prototype only."""
from pathlib import Path
import sys,importlib.util
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'workdori-n01-clarity-v13'
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('n01_review_v13',OLD/'app.py')
base=importlib.util.module_from_spec(spec);sys.modules[spec.name]=base;spec.loader.exec_module(base)
sys.path.insert(0,str(HERE))
from date_alignment import align_dates
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QComboBox,QScrollArea
SCREENS=base.base.SCREENS;load_fonts=base.load_fonts;tabular=base.tabular

class Surface(base.Surface):
    def align_date_controls(self):
        if getattr(self,'_date_align_busy',False):return
        self._date_align_busy=True
        try:
            align_dates(self)
            # Remove the earlier compensating top margin from the adjacent
            # readonly month display. Both fields use native vertical centering.
            if hasattr(self,'month_display'):
                self.month_display.setTextMargins(0,0,0,0)
                self.month_display.setAlignment((self.month_display.alignment() & ~Qt.AlignmentFlag.AlignVertical_Mask)|Qt.AlignmentFlag.AlignVCenter)
        finally:self._date_align_busy=False
    def apply_skin(self,root):super().apply_skin(root);self.align_date_controls()
    def finish_views(self):super().finish_views();self.align_date_controls()
    def finish_expanded_view(self):super().finish_expanded_view();self.align_date_controls()
    def show_screen(self,code):super().show_screen(code);self.align_date_controls()

class Window(base.Window):
    def __init__(self):
        QMainWindow.__init__(self);self.setWindowTitle('업무돌이 · 날짜 입력 중앙 정렬 검토')
        self.surface=Surface();container=QWidget();layout=QVBoxLayout(container)
        self.preview_selector=QComboBox();self.preview_selector.addItems([k+' · '+value[1] for k,value in SCREENS.items()])
        self.preview_selector.currentTextChanged.connect(lambda value:self.surface.show_screen(value.split(' · ')[0]))
        layout.addWidget(self.preview_selector);area=QScrollArea();area.setWidget(self.surface);layout.addWidget(area,1)
        self.setCentralWidget(container);self.resize(1600,1000);self.preview_selector.setCurrentIndex(list(SCREENS).index('N11'))

def main():
    app=QApplication.instance() or QApplication([]);load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(tabular(font))
    w=Window();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
