"""Prompt-only comparison preview; no real save or workflow connection."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'prototypes'))
from workdori_ui_v14 import Prompt as BeforePrompt
from workdori_prompt_compact import Prompt
from workdori_ui.assets import load_fonts,tabular
from workdori_ui.theme import stylesheet
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel
from fixtures import TITLE,ACTIONS,SHORT,LONG
class Review(QWidget):
    def __init__(self):
        super().__init__();self.dialog=None;self.setWindowTitle('업무돌이 · 콘텐츠 맞춤 확인창 검토');self.setObjectName('surface');self.setStyleSheet(stylesheet());self.resize(1056,360)
        v=QVBoxLayout(self);v.setContentsMargins(32,24,32,24);v.setSpacing(24);v.addWidget(QLabel('공통 확인창 · 콘텐츠에 맞춘 높이'));v.addWidget(QLabel('합성 자료만 표시합니다. 버튼을 눌러도 실제 업무 저장은 실행하지 않습니다.'))
        for caption,body in [('짧은 문구',SHORT),('긴 합성 문구',LONG)]:
            row=QHBoxLayout();row.setSpacing(16)
            for version,cls in [('v1.4 변경 전',BeforePrompt),('콘텐츠 맞춤 변경 후',Prompt)]:
                b=QPushButton(caption+' · '+version);b.setMinimumHeight(48);b.clicked.connect(lambda checked=False,c=cls,t=body:self.open_prompt(c,t));row.addWidget(b)
            v.addLayout(row)
    def open_prompt(self,cls,body):
        if self.dialog is not None:return
        self.dialog=cls(self,TITLE,body,ACTIONS);self.dialog.finished.connect(lambda *_:setattr(self,'dialog',None));self.dialog.open()
def main():
    app=QApplication([]);load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(tabular(f));w=Review();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
