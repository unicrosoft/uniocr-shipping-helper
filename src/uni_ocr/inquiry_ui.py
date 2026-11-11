"""Inquiry controls; existing workspace owns lists, details and editors."""
from PySide6.QtCore import Signal,QDate,QTimer
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QDateEdit,QPushButton,QButtonGroup,QCheckBox,QToolButton,QMenu
from ui_layout import FlowLayout
from shipping_query import Inquiry,VIEWS,DATE_BASES,PERIODS,SORTS,period_range
from jl_dispatch import COMPANIES,METHODS

class WrappingPanel(QWidget):
    """Reserve every wrapped row even inside the shared stacked desktop pages."""
    def __init__(self):
        super().__init__();FlowLayout(self,spacing=4)
    def fit(self):
        height=max(1,self.layout().heightForWidth(self.width()))
        if self.minimumHeight()!=height:self.setFixedHeight(height)
    def resizeEvent(self,event):
        super().resizeEvent(event);self.fit()
    def showEvent(self,event):
        super().showEvent(event);QTimer.singleShot(0,self.fit)

def choose(values,caption):
    control=QComboBox();control.setAccessibleName(caption)
    for key,text in values.items():control.addItem(text,key)
    return control

class InquiryControls(QWidget):
    changed=Signal()
    page_changed=Signal()
    def __init__(self,parent=None):
        super().__init__(parent);self.view='all';self.page=0;self.count=0
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(4)
        filters=WrappingPanel();self.filters=filters;flow=filters.layout()
        self.basis=choose(DATE_BASES,'조회 날짜 기준');self.period=choose(PERIODS,'조회 기간')
        self.company=choose({'all':'회사 전체',**COMPANIES},'조회 출고 회사')
        self.method=choose({'all':'배차 수단 전체',**METHODS,'na':'해당 없음'},'조회 배차 수단')
        self.kind=choose({'all':'출고 유형 전체','general':'일반 출고','visit':'방문출고'},'조회 출고 유형')
        self.sort=choose(SORTS,'통합 조회 정렬')
        for control in (self.basis,self.period,self.company,self.method,self.kind,self.sort):
            control.setMinimumWidth(0);flow.addWidget(control);control.currentIndexChanged.connect(self.reset)
        self.proof_only=QCheckBox('증빙 확인 필요');self.proof_only.setAccessibleName('증빙 확인 필요만 조회')
        self.proof_only.toggled.connect(self.reset);flow.addWidget(self.proof_only)
        outer.addWidget(filters)
        self.range_box=QWidget();row=QHBoxLayout(self.range_box);row.setContentsMargins(0,0,0,0)
        self.start=QDateEdit(QDate.currentDate());self.end=QDateEdit(QDate.currentDate())
        for control,title in ((self.start,'조회 시작일'),(self.end,'조회 종료일')):
            control.setCalendarPopup(True);control.setDisplayFormat('yyyy.MM.dd');control.setMinimumWidth(130)
            control.setAccessibleName(title);control.dateChanged.connect(self.reset)
        row.addWidget(QLabel('기간'));row.addWidget(self.start);row.addWidget(QLabel('~'));row.addWidget(self.end);row.addStretch()
        outer.addWidget(self.range_box);self.range_box.hide()
        self.period.currentIndexChanged.connect(lambda:self.range_box.setVisible(self.period.currentData()=='custom'))
        pager=QWidget();row=QHBoxLayout(pager);row.setContentsMargins(0,0,0,0)
        self.previous=QPushButton('이전 100건');self.next=QPushButton('다음 100건');self.caption=QLabel();self.caption.setWordWrap(True)
        self.previous.clicked.connect(lambda:self.turn(-1));self.next.clicked.connect(lambda:self.turn(1))
        row.addWidget(self.caption,1);row.addWidget(self.previous);row.addWidget(self.next);outer.addWidget(pager)
        self.basis.setToolTip('확인된 날짜만 기간 조회합니다. 날짜 미정·연도 확인 필요는 임의 분류하지 않습니다.\n배차 접수일: 현재 접수 업무 완료일. 배차 완료일: 입력한 확정일 우선, 없으면 최초 저장일. 배송 완료일: 완료 확인 처리일.')
    def reset(self,*_):self.page=0;self.changed.emit()
    def turn(self,delta):self.page=max(0,self.page+delta);self.page_changed.emit()
    def specification(self,w):
        start,end=(self.start.date().toString('yyyy-MM-dd'),self.end.date().toString('yyyy-MM-dd')) if self.period.currentData()=='custom' else period_range(self.period.currentData(),w.clock().date())
        return Inquiry(view=self.view,query=w.search.text(),company=self.company.currentData(),method=self.method.currentData(),
            shipment_type=self.kind.currentData(),status=w.status_value,date_basis=self.basis.currentData(),start=start,end=end,
            sort=self.sort.currentData(),page=self.page,proof_only=self.proof_only.isChecked(),unreviewed=w.unreviewed_only.isChecked(),scope=w.scope.currentData(),day=w.day.date().toString('yyyy-MM-dd'))
    def loaded(self,result):
        self.page=result['page'];self.count=result['count'];size=result['page_size']
        self.previous.setEnabled(self.page>0);self.next.setEnabled((self.page+1)*size<self.count)
        first=self.page*size+1 if self.count else 0;last=min((self.page+1)*size,self.count)
        self.caption.setText(f'{first}~{last} / {self.count}건 · 기준: '+self.basis.currentText())

def navigation(w):
    bar=QWidget();layout=QHBoxLayout(bar);layout.setContentsMargins(0,0,0,0);layout.setSpacing(4)
    w.inquiry_buttons={};group=QButtonGroup(bar);group.setExclusive(True);w.inquiry_group=group
    owner=w.window()
    more=QToolButton();more.setText('세부 조회 ▾');more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    more.setAccessibleName('배차·배송 세부 조회');menu=QMenu(more);more.setMenu(menu)
    for key,title in {'day':'일력',**VIEWS}.items():
        button=getattr(owner,'shipping_button' if key=='day' else 'search_button' if key=='all' else '_missing_inquiry_control',None)
        if button is None:button=QPushButton(title)
        button.setText(title);button.setCheckable(True);group.addButton(button)
        if key in ('day','all'):layout.addWidget(button)
        else:
            button.setParent(bar);button.hide()
            action=menu.addAction(title);action.triggered.connect(button.click)
        button.setChecked(key=='day');button.clicked.connect(lambda checked=False,view=key:w.show_inquiry(view));w.inquiry_buttons[key]=button
    layout.addWidget(more);layout.addStretch()
    return bar
