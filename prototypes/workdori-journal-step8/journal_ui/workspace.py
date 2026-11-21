"""UI-only N15 controller; callers own all records and explicit comment writes."""
from PySide6.QtCore import Qt,QDate,QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTabWidget
from uni_ui.design import apply_design,label,Prompt
from .views import ActivityView,ManualView

FAIL='코멘트를 보관하지 못했습니다. 입력 내용은 유지됩니다. 잠시 후 다시 시도해 주세요.'
READ_FAIL='선택한 날짜의 기록을 불러오지 못했습니다. 현재 날짜와 입력 내용은 유지됩니다. 잠시 후 다시 시도해 주세요.'
LEAVE_BODY='코멘트를 저장하고 이동할까요? × 또는 계속 편집을 누르면 입력을 유지합니다.'
DATE_BODY='현재 날짜의 코멘트를 저장한 뒤 날짜를 바꿀까요?'
CLOSE_BODY='코멘트를 저장하고 닫을까요? × 또는 계속 편집은 입력을 유지합니다.'
SAVED='코멘트를 시제품 안에 보관했습니다. 실제 업무일지는 변경하지 않았습니다.'


class JournalWorkspace(QWidget):
    def __init__(self,ports):
        super().__init__();self.ports=ports;self.dialog=None;self.loaded='2026-11-19';self.comment_dirty=False
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        layout=QVBoxLayout(self);layout.setContentsMargins(32,32,32,24);layout.setSpacing(0)
        layout.addWidget(label('업무일지','title'));layout.addSpacing(24)
        layout.addWidget(label('N15 UI 단독 검토 · 합성 자료 · 자동 기록 수집·실제 업무일지 저장은 연결하지 않았습니다.','muted'));layout.addSpacing(24)
        self.tabs=QTabWidget();self.activity=ActivityView(QDate(2026,11,19));self.manual=ManualView(ports.manual_preview())
        self.tabs.addTab(self.activity,'업무 모아보기 · 제안');self.tabs.addTab(self.manual,'직접 작성 기록 · 기존');layout.addWidget(self.tabs,1)
        self.error_area=QWidget();error_layout=QVBoxLayout(self.error_area);error_layout.setContentsMargins(0,4,0,0);error_layout.setSpacing(0)
        self.error=label('','warning');error_layout.addWidget(self.error);self.error_area.hide();layout.addWidget(self.error_area)
        apply_design(self)
        self.load_day(self.loaded,initial=True)
        self.activity.comment.textChanged.connect(self.comment_changed);self.activity.date.dateChanged.connect(self.change_date)
        self.activity.save.clicked.connect(self.save_comment)

    def comment_changed(self):
        self.comment_dirty=True;self.activity.state.setText('미저장 코멘트 · 이동 전 확인')

    def fail(self,message):self.error.setText(message);self.error_area.show()

    def load_day(self,day,*,initial=False):
        try:
            snapshot=self.ports.snapshot(day);comment=self.ports.comment(day)
            if snapshot.day!=day:raise ValueError('Caller returned a different day')
        except Exception:self.fail(READ_FAIL);return False
        self.loaded=day
        with QSignalBlocker(self.activity.date):self.activity.date.setDate(QDate.fromString(day,'yyyy-MM-dd'))
        with QSignalBlocker(self.activity.comment):self.activity.comment.setPlainText(comment)
        self.comment_dirty=False;self.activity.state.setText('코멘트 변경 없음');self.activity.fill(snapshot)
        if initial and snapshot.rows:self.activity.detail.setPlainText(snapshot.rows[0].detail)
        self.error_area.hide();return True

    def save_comment(self):
        try:self.ports.save_comment(self.loaded,self.activity.comment.toPlainText())
        except Exception:self.fail(FAIL);return False
        self.comment_dirty=False;self.activity.state.setText(SAVED);self.error_area.hide();return True

    def change_date(self,value):
        day=value.toString('yyyy-MM-dd')
        if day==self.loaded:return
        with QSignalBlocker(self.activity.date):self.activity.date.setDate(QDate.fromString(self.loaded,'yyyy-MM-dd'))
        if self.dialog is not None:return
        self.request_leave(lambda:self.load_day(day),body=DATE_BODY)

    def request_leave(self,after,*,body=LEAVE_BODY,closing=False):
        if self.dialog is not None:return
        if not self.comment_dirty:after();return
        d=Prompt(self,'미저장 코멘트',body,(('계속 편집','continue'),('저장하고 닫기' if closing else '저장하고 이동','save')))
        self.dialog=d
        def finished(*_):
            choice=d.choice;self.dialog=None;d.deleteLater()
            if choice=='save' and self.save_comment():after()
        d.finished.connect(finished);d.open()

    def request_close(self,after):self.request_leave(after,body=CLOSE_BODY,closing=True)
