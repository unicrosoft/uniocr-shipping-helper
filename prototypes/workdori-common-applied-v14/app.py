"""Full 29-screen prototype with approved common popup and prompt presentation."""
from pathlib import Path
import sys,importlib.util
HERE=Path(__file__).resolve().parent;OLD=HERE.parent/'workdori-date-center-v13'
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('date_center_full_base',OLD/'app.py');base=importlib.util.module_from_spec(spec);sys.modules[spec.name]=base;spec.loader.exec_module(base)
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parent))
from workdori_ui_v14 import install_calendar,CalendarPopup
from workdori_prompt_compact.presentation import adopt_prompt
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QComboBox,QScrollArea,QDateEdit,QSpinBox
SCREENS=base.SCREENS;load_fonts=base.load_fonts;tabular=base.tabular
class Surface(base.Surface):
    def __init__(self):
        self._common_ready=False;self._common_busy=False;super().__init__();self._common_ready=True;self.apply_common(self)
    def apply_common(self,root):
        if not self._common_ready or self._common_busy or root is None:return
        self._common_busy=True
        try:
            for editor in ([root] if isinstance(root,QDateEdit) else [])+root.findChildren(QDateEdit):
                popup=install_calendar(editor)
                # The older generic skin gives every private QLineEdit a 48px
                # minimum. Keep the popup's native year editor inside its box.
                year=popup.findChild(QSpinBox,'qt_calendar_yearedit')
                if year is not None:
                    reset=year.lineEdit().minimumHeight()!=0
                    year.lineEdit().setMinimumHeight(0)
                    rule='QSpinBox QLineEdit {min-height:0;padding:0;border:none;background:transparent;}'
                    if reset or year.styleSheet()!=rule:year.setStyleSheet(rule)
            adopt_prompt(root)
        finally:self._common_busy=False
    def apply_skin(self,root):
        super().apply_skin(root)
        if getattr(self,'_common_ready',False):self.apply_common(root)
    def show_screen(self,code):super().show_screen(code);self.apply_common(self)
class Window(base.Window):
    def __init__(self):
        QMainWindow.__init__(self);self.setWindowTitle('업무돌이 · 공통 UI 적용 전체 시제품')
        self.surface=Surface();container=QWidget();layout=QVBoxLayout(container)
        self.preview_selector=QComboBox();self.preview_selector.addItems([code+' · '+value[1] for code,value in SCREENS.items()]);self.preview_selector.currentTextChanged.connect(lambda value:self.surface.show_screen(value.split(' · ')[0]));layout.addWidget(self.preview_selector)
        area=QScrollArea();area.setWidget(self.surface);layout.addWidget(area,1);self.setCentralWidget(container);self.resize(1600,1000)
def main():
    app=QApplication.instance() or QApplication([]);load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(tabular(font));w=Window();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
