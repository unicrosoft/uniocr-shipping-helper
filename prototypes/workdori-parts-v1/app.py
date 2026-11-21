"""Executable catalogue using the same parts consumed by the 29-screen prototype."""
from pathlib import Path
import sys,json,ctypes
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'prototypes'))
from workdori_ui import (module_button,button,label,box,row,column,text_input,multiline_input,fields,table,date_edit)
from workdori_ui.theme import COLORS,GRID,stylesheet
from workdori_ui.assets import load_fonts,tabular
from workdori_ui.layout import normalize_layout
from workdori_ui.dates import align_dates
from workdori_ui.presentation import apply_typography
from workdori_ui.tables import GridDelegate
from PySide6.QtCore import Qt,QDate
from PySide6.QtGui import QFont,QColor
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QButtonGroup,QHeaderView,QLineEdit
class Catalogue(QWidget):
 def __init__(self):
  super().__init__();self.setObjectName('surface');self.setWindowTitle('업무돌이 · 공통 UI 부품');self.resize(1500,960);self.setStyleSheet(stylesheet())
  outer=QVBoxLayout(self);outer.setContentsMargins(32,24,32,24);outer.setSpacing(24)
  outer.addWidget(label('업무돌이 · 공통 UI 부품','title'));outer.addWidget(label('시제품에서 실제 사용하는 부품 모음 · 합성 자료 · 실제 저장 및 업무 처리 없음','muted'))
  nav,n=box('모듈 메뉴');nav_group=QButtonGroup(self);nav_row=row()
  for i,title in enumerate(('홈','출고','문서 인식','파레트','마감·정산','일정·업무','기준정보','설정')):
   b=module_button(title,checked=i==1);b.setFixedHeight(56);nav_group.addButton(b);nav_row.layout().addWidget(b);b.clicked.connect(lambda:apply_typography(nav,calendar_type=()))
  n.addWidget(nav_row);outer.addWidget(nav)
  actions,a=box('버튼');self.note=label('부품 선택 시 이 안내만 바뀝니다.','muted')
  save=button('저장',lambda:self.note.setText('저장 버튼 신호 확인 · 실제 데이터 저장 없음'),primary=True)
  delete=button('삭제',lambda:self.note.setText('삭제 버튼 신호 확인 · 실제 데이터 삭제 없음'));delete.setProperty('danger',True)
  a.addWidget(row(save,button('취소'),delete,button('미연결 기능',enabled=False),button('도움말'),stretch=True));a.addWidget(self.note);outer.addWidget(actions)
  inputs,ip=box('입력 · 날짜 · 메모');display,controls=fields([('거래처','합성 거래처 ABC'),('장소','미정')],editable=True);ip.addWidget(display)
  self.search=text_input(placeholder='거래처·장소 검색');self.search.setMinimumHeight(48)
  self.day=date_edit(QDate(2026,11,30).toPython());self.day.setFixedSize(208,48)
  readonly=text_input('읽기 전용 · 원문 보존',read_only=True);readonly.setMinimumHeight(48)
  ip.addWidget(row(self.search,self.day,readonly));self.memo=multiline_input('원문과 메모는 입력한 그대로 유지합니다.\n공통 부품은 완료 여부나 날짜의 의미를 판단하지 않습니다.');self.memo.setMaximumHeight(112);ip.addWidget(self.memo)
  data,d=box('목록 · 표 · 선택 행');t=table(['거래처','날짜','수량','현재 상태'],[['합성 거래처 A','2026.11.30','864','확인 필요'],['합성 거래처 B','미정','미확인','대기'],['합성 거래처 C','2026.11.19','216','완료']],height=80,delegate_factory=GridDelegate)
  for c in range(4):t.item(0,c).setBackground(QColor('#fff3c4'));t.item(2,c).setBackground(QColor('#e7e9ee'))
  for r in range(3):t.item(r,2).setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
  t.horizontalHeaderItem(2).setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter);t.horizontalHeader().setFixedHeight(64);t.selectRow(0);d.addWidget(t,1)
  d.addWidget(label('선택: 파란 테두리 + 600 굵기 / 업무 상태 배경 유지 / 원본 값은 변경하지 않음','muted'))
  body=row(inputs,data);body.layout().setStretch(0,1);body.layout().setStretch(1,1);outer.addWidget(body,1)
  outer.addWidget(label('화면별 저장·검수·삭제 확인·미저장 입력 보호는 기존 화면이 담당합니다.','muted'))
  for field in controls.values():field.setMinimumHeight(48)
  for w in [nav,actions,inputs,data,body,*self.findChildren(QWidget)]:
   normalize_layout(w)
  apply_typography(self,calendar_type=());align_dates(self)

def main():
 app=QApplication([]);load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(tabular(f));w=Catalogue()
 if '--capture' not in sys.argv:w.show();return app.exec()
 def audit(event,args):
  if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('No DB/network')
 sys.addaudithook(audit)
 from PySide6.QtTest import QTest
 out=ROOT/'output/design/workdori-parts-v1-20261120';w.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint);w.show();w.setFixedSize(1920,1080)
 for _ in range(3):app.processEvents();QTest.qWait(25)
 apply_typography(w,calendar_type=());align_dates(w);w.setFocus();app.processEvents();w.grab().save(str(out/'parts.png'));w.close();w.deleteLater();app.processEvents()
 sys.path.insert(0,str(ROOT/'prototypes/workdori-date-center-v13'));import app as current
 dest=out/'native';dest.mkdir(exist_ok=True)
 for code in ('N01','N02','N05','N08','N10','N11','N12','N16'):
  s=current.Surface();s.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint);s.show();s.setFixedSize(1920,1080);s.show_screen(code)
  for _ in range(3):app.processEvents();QTest.qWait(25)
  s.setFocus();s.grab().save(str(dest/(code+'.png')));s.editor_dirty=s.comment_dirty=False;s.close();s.deleteLater();app.processEvents()
 print('native catalogue + 8 screens captured');return 0
if __name__=='__main__':raise SystemExit(main())
