"""Step 1 design components only. No modules, DB, settings or real documents."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('Design gallery: no DB/network')
sys.addaudithook(audit)
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QTabWidget,QCheckBox,QRadioButton,QComboBox
from uni_ui.design import apply_design,button,module_button,label,line_edit,panel,row,column,table,date_edit,CalendarPopup,Prompt,STATUS_ROLE,scroll

class Gallery(QWidget):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 1번 공통 디자인 부품');self.resize(1920,1009);self.actions=0;self.dialog=None
        layout=QVBoxLayout(self);layout.setContentsMargins(32,32,32,24);layout.setSpacing(24)
        layout.addWidget(label('1번 · 공통 디자인 부품','title'))
        layout.addWidget(label('고가시성 라이트 · Pretendard 1.3.9 / Lucide 1.75.0 · 합성 자료 · 실제 업무 화면 적용 전','muted'))
        self.tabs=QTabWidget();self.tabs.addTab(scroll(self.controls()),'버튼·입력·글자');self.tabs.addTab(scroll(self.dates()),'날짜·확인창');self.tabs.addTab(self.tables(),'표·선택·상태');layout.addWidget(self.tabs,1)
        self.notice=label('공통 부품만 점검합니다. 업무 DB·설정·OCR·실제 저장은 연결하지 않았습니다.','muted');layout.addWidget(self.notice);apply_design(self)
    def controls(self):
        page,v=column();v.setContentsMargins(24,24,24,24);v.setSpacing(24)
        card,body=panel('버튼 · 기본 / 선택 / 비활성 / 위험')
        body.addWidget(row(button('기본 버튼',icon_name='pencil'),button('동작 확인',self.clicked,primary=True,icon_name='circle-check'),button('저장 불가',enabled=False,icon_name='save'),button('삭제',role='danger',icon_name='trash-2'),stretch=True))
        body.addWidget(row(module_button('일반 메뉴',icon_name='house'),module_button('선택 메뉴',checked=True,icon_name='truck'),module_button('비활성 메뉴',enabled=False,icon_name='settings'),stretch=True));v.addWidget(card)
        form,body=panel('입력 · 편집 가능 / 읽기 전용 / 비활성 / 오류')
        self.input=line_edit('한글·English·숫자 0123456789 · 수정해 보세요');read=line_edit('읽기 전용 합성 자료',read_only=True);disabled=line_edit('비활성 입력 예시');disabled.setEnabled(False)
        invalid=line_edit('');invalid.setProperty('invalid',True);invalid.setPlaceholderText('필수값 누락 표시 예시 · 업무 판정 없음')
        body.addWidget(row(self.input,read));body.addWidget(row(disabled,invalid));combo=QComboBox();combo.addItems(('미정','사용자가 확인한 선택값'));cb=QCheckBox('선택 상태');cb.setChecked(True);rb=QRadioButton('선택 옵션');rb.setChecked(True)
        body.addWidget(row(combo,cb,rb,stretch=True));v.addWidget(form)
        fonts,body=panel('글자 · 중요도와 숫자 정렬')
        body.addWidget(label('화면 제목 28px / Bold 700','title'));body.addWidget(label('영역 제목 22px / Semibold 600','section'));body.addWidget(label('본문 18px / Regular 400 · 선택 행 600 · 날짜 2026.11.30 · 금액 1,250,000원'))
        body.addWidget(label('보조 설명 16px · 색상만으로 상태를 전달하지 않습니다.','muted'));v.addWidget(fonts);v.addStretch();return page
    def dates(self):
        page,v=column();v.setContentsMargins(24,24,24,24);v.setSpacing(24)
        card,body=panel('날짜 입력 · 기존 값과 형식 유지')
        self.date=date_edit(QDate(2026,11,30));self.date.setDateRange(QDate(2026,1,1),QDate(2027,12,31))
        self.disabled_date=date_edit(QDate(2026,11,30));self.disabled_date.setEnabled(False)
        body.addWidget(row(label('직접 선택'),self.date,label('비활성'),self.disabled_date,stretch=True));body.addWidget(label('입력 높이 48px · 날짜 글자와 화살표는 세로 중앙 · 미정 날짜를 오늘로 채우지 않습니다.','muted'));v.addWidget(card)
        bodyrow=row();bodyrow.layout().setSpacing(24)
        calendar,body=panel('달력 · 오늘 / 선택 / 일반')
        self.calendar=CalendarPopup(today_provider=lambda:QDate(2026,11,20));self.calendar.setSelectedDate(QDate(2026,11,30));self.calendar.setCurrentPage(2026,11);body.addWidget(self.calendar)
        self.calendar_note=label('이 부품 화면의 오늘 표시는 2026.11.20으로 고정한 합성 예시입니다.','muted');body.addWidget(self.calendar_note);bodyrow.layout().addWidget(calendar,1)
        dialogs,body=panel('콘텐츠 맞춤 확인창')
        body.addWidget(label('제목 24px / 700 · 본문 20px / 400\n버튼 18px / 600 · 최소 높이 48px'))
        body.addWidget(button('짧은 확인창',lambda:self.prompt('short'),icon_name='circle-help'))
        body.addWidget(button('긴 확인창',lambda:self.prompt('long'),icon_name='file-text'))
        body.addWidget(button('오류 안내 확인창',lambda:self.prompt('error'),icon_name='triangle-alert'))
        body.addWidget(label('문구·버튼·확인 결과는 호출 화면이 결정합니다. 이 화면의 버튼은 실제 저장·삭제를 수행하지 않습니다.','muted'));body.addStretch();bodyrow.layout().addWidget(dialogs,1);v.addWidget(bodyrow,1);return page
    def tables(self):
        page,v=column();v.setContentsMargins(24,24,24,24);v.setSpacing(24)
        v.addWidget(label('행을 선택해도 값·행 높이·열 너비·텍스트 위치는 바뀌지 않습니다. 선택은 600 굵기와 파란 테두리로 구분합니다.','muted'))
        rows=[('합성 거래처 A · 매우 긴 이름과 납품 장소를 확인하는 예시','2026.11.30','1,024','1,250,000','주의 · 확인 필요'),('합성 거래처 B','2026.11.30','24','150,000','완료'),('합성 거래처 C','2026.11.30','216','240,000','진행'),('합성 거래처 D','미정','미정','미정','오류 · 확인 필요'),('합성 거래처 E','2026.11.30','12','미정','대기'),('합성 거래처 F','2026.11.30','8','미정','취소'),('합성 거래처 G','미정','미정','미정','일반')]
        self.table=table(('거래처','날짜','수량','금액','상태'),rows,numeric_columns=(2,3))
        for rowindex,role in enumerate(('warning','complete','info','danger','waiting','cancelled')):
            for col in range(self.table.columnCount()):self.table.item(rowindex,col).setData(STATUS_ROLE,role)
        self.table.selectRow(0);v.addWidget(self.table,1);v.addWidget(label('업무 상태는 호출자가 지정한 표시 예시입니다. 공통 부품은 완료·긴급·증빙 여부를 판단하지 않습니다.','muted'));return page
    def clicked(self):
        self.actions+=1;self.notice.setText(f'공통 버튼 동작 확인 {self.actions}회 · 실제 저장 없음')
    def prompt(self,kind):
        if self.dialog is not None:return
        body='변경 내용을 저장할까요?' if kind=='short' else '긴 합성 안내 문구입니다. 입력한 값과 대상을 다시 확인해 주세요. '*10 if kind=='long' else '합성 저장 실패 안내입니다. 입력 내용은 유지했습니다. 이 화면은 실제 파일에 쓰지 않습니다.'
        self.dialog=Prompt(self,'저장하지 않은 변경 사항' if kind!='error' else '저장 실패',body,(('계속 편집','continue'),('저장하고 이동','save')))
        self.dialog.finished.connect(self.finished);self.dialog.open()
    def finished(self,*_):
        dialog=self.dialog;self.dialog=None;self.notice.setText('확인창 결과: '+str(dialog.choice)+' · 실제 저장·이동 없음');dialog.deleteLater()

def main():
    q=QApplication([]);w=Gallery();w.showMaximized();return q.exec()
if __name__=='__main__':raise SystemExit(main())
