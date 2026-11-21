"""v1.2 font and SVG review, restricted to the same eight representative screens."""
import sys,importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'workdori-readable-light-v11'
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('readability_v11',OLD/'app.py')
base=importlib.util.module_from_spec(spec);sys.modules[spec.name]=base;spec.loader.exec_module(base)
from design_assets import load_fonts,tabular,icon
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QVBoxLayout
prior=base.prior;C=base.C;GRID=base.GRID;SCREENS=base.SCREENS



from workdori_ui.theme import stylesheet
from workdori_ui.tables import GridDelegate,font_plan
from workdori_ui.presentation import apply_typography as apply_shared_typography


class Surface(base.Surface):
    def __init__(self):
        self._type_ready=False;load_fonts();super().__init__();self._type_ready=True;self.apply_typography(self)
        for lab in self.findChildren(QLabel):
            if '고가시성 라이트 v1.1' in lab.text():lab.setText(lab.text().replace('v1.1','v1.2 · Pretendard / Lucide'))
    def set_theme(self,theme):self.theme='light';self.setStyleSheet(stylesheet())
    def apply_typography(self,root):
        if self._type_ready:apply_shared_typography(root,calendar_type=prior.CalendarCell)
    def apply_skin(self,root):
        super().apply_skin(root)
        if getattr(self,'_type_ready',False):self.apply_typography(root)
    def show_screen(self,code):super().show_screen(code);self.apply_typography(self)

class Window(base.Window):
    def __init__(self):
        base.base.QMainWindow.__init__(self);self.setWindowTitle('업무돌이 · 대표 8화면 디자인 시스템 v1.2')
        self.surface=Surface();container=QWidget();v=QVBoxLayout(container)
        choose=base.base.QComboBox();self.preview_selector=choose;choose.addItems([k+' · '+val[1] for k,val in SCREENS.items()]);choose.currentTextChanged.connect(lambda t:self.surface.show_screen(t.split(' · ')[0]))
        v.addWidget(choose);area=base.base.QScrollArea();area.setWidget(self.surface);v.addWidget(area,1);self.setCentralWidget(container);self.resize(1500,950)

def main():
    app=QApplication.instance() or QApplication([]);load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(tabular(f));w=Window();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
