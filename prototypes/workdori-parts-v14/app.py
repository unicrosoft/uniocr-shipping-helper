"""Interactive preview of only the calendar popup and prompt v1.4."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'prototypes'))
from PySide6.QtCore import QDate,Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QComboBox
from workdori_ui import label,date_edit as old_date_edit
from workdori_ui.theme import stylesheet
from workdori_ui.assets import load_fonts,tabular
from workdori_ui.dates import align_dates
from workdori_ui.dialogs import Prompt as OldPrompt
from workdori_ui_v14 import CalendarPopup,install_calendar,Prompt
class Review(QWidget):
    def __init__(self):
        super().__init__();self.setObjectName('surface');self.setStyleSheet(stylesheet());self.setWindowTitle('업무돌이 · 공통 부품 v1.4 검토');self.resize(1280,900);self.dialog=None
        v=QVBoxLayout(self);v.setContentsMargins(32,24,32,24);v.setSpacing(24);v.addWidget(label('날짜 팝업 · 확인창 v1.4','title'));v.addWidget(label('합성 자료 전용 · 실제 저장 없음 · 오늘 표시의 기준은 2026.11.20입니다.','muted'))
        r=QHBoxLayout()
        for name,new in [('변경 전 날짜 입력',False),('v1.4 날짜 입력',True)]:
            panel=QVBoxLayout();panel.setSpacing(16);panel.addWidget(label(name,'section'));d=old_date_edit(QDate(2026,11,30).toPython());d.setFixedSize(240,48)
            if new:install_calendar(d,today_provider=lambda:QDate(2026,11,20))
            panel.addWidget(d);r.addLayout(panel)
        v.addLayout(r);align_dates(self)
        self.calendar=CalendarPopup(today_provider=lambda:QDate(2026,11,20));self.calendar.setSelectedDate(QDate(2026,11,30));self.calendar.setCurrentPage(2026,11);v.addWidget(self.calendar)
        v.addWidget(label('파란 테두리: 오늘 / 파란 채움: 선택 날짜 / 둘 다 해당하면 안쪽 흰 테두리','muted'))
        row=QHBoxLayout();self.state=QComboBox();self.state.addItems(('기본','키보드 초점','저장 비활성','오류 안내'));row.addWidget(self.state)
        for title,cls in [('변경 전 확인창',OldPrompt),('v1.4 확인창',Prompt)]:
            b=QPushButton(title);b.setMinimumHeight(48);b.clicked.connect(lambda checked=False,c=cls:self.open_prompt(c));row.addWidget(b)
        v.addLayout(row)
    def open_prompt(self,cls):
        if self.dialog is not None:return
        state=self.state.currentIndex();body='저장하지 않은 변경 사항이 있습니다.\n변경 내용을 저장하고 이동할까요?';title='변경 사항 확인'
        if state==3:title='저장하지 못했습니다';body='저장 실패 안내 예시\n저장할 폴더에 쓸 수 없습니다. 입력 내용은 유지됩니다.\n폴더의 쓰기 가능 여부를 확인한 후 다시 시도해 주세요.'
        p=cls(self,title,body,(('계속 편집','continue'),('저장하고 이동','save')));self.dialog=p;p.buttons['save'].setEnabled(state!=2);p.finished.connect(lambda *_:setattr(self,'dialog',None));p.open()
        if state==1:p.buttons['save'].setFocus(Qt.FocusReason.TabFocusReason)
def main():
    app=QApplication([]);load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(tabular(f));w=Review();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
