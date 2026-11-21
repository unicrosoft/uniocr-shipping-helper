"""Inquiry controls; existing workspace owns lists, details and editors."""
from PySide6.QtCore import Signal,QDate,QTimer,Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QDateEdit,
    QPushButton,QButtonGroup,QCheckBox,QToolButton,QMenu,QGridLayout,QDialog,QScrollArea,QFrame)
from ui_layout import FlowLayout,ElidingLabel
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

class WorkspaceNotice(QLabel):
    """Keep the existing daily notice; mirror it into the compact inquiry footer."""
    text_changed=Signal(str)
    def __init__(self,text):
        super().__init__(text);self.setWordWrap(True);self.setTextFormat(Qt.TextFormat.PlainText)
    def setText(self,text):
        super().setText(text);self.text_changed.emit(text)

class InquiryControls(QWidget):
    changed=Signal()
    page_changed=Signal()
    def __init__(self,parent=None):
        super().__init__(parent);self.setObjectName('inquiryHeader');self.workspace=parent;self.view='all';self.page=0;self.count=0;self.dialog=None
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(4)
        self.summary_row=QHBoxLayout();self.summary=ElidingLabel('조회 조건');self.summary.setObjectName('muted')
        self.summary.setAccessibleName('현재 적용된 통합 조회 조건')
        self.conditions_button=QPushButton('조회 조건…');self.conditions_button.clicked.connect(self.open_conditions)
        self.conditions_button.setAccessibleName('통합 조회 조건 열기')
        self.summary_row.addWidget(self.summary,1);self.summary_row.addWidget(self.conditions_button);outer.addLayout(self.summary_row)
        self.form=QWidget(self);self.form.setObjectName('ownedDialogForm')
        form=QVBoxLayout(self.form);form.setContentsMargins(8,8,8,8);form.setSpacing(8)
        filters=QWidget();self.filters=filters;grid=QGridLayout(filters);grid.setContentsMargins(0,0,0,0)
        self.basis=choose(DATE_BASES,'조회 날짜 기준');self.period=choose(PERIODS,'조회 기간')
        self.company=choose({'all':'회사 전체',**parent.store.company_choices()},'조회 출고 회사')
        self.method=choose({'all':'배차 수단 전체',**METHODS,'na':'해당 없음'},'조회 배차 수단')
        self.kind=choose({'all':'출고 유형 전체','general':'일반 출고','visit':'방문출고'},'조회 출고 유형')
        self.sort=choose(SORTS,'통합 조회 정렬')
        for i,(caption,control) in enumerate((('날짜 기준',self.basis),('기간',self.period),('회사',self.company),
                ('배차 수단',self.method),('출고 유형',self.kind),('정렬',self.sort))):
            field=QWidget();column=QVBoxLayout(field);column.setContentsMargins(0,0,0,0);column.setSpacing(3)
            column.addWidget(QLabel(caption));column.addWidget(control);grid.addWidget(field,i//2,i%2)
            control.setMinimumWidth(0);control.currentIndexChanged.connect(self.reset)
        self.proof_only=QCheckBox('증빙 확인 필요');self.proof_only.setAccessibleName('증빙 확인 필요만 조회')
        self.proof_only.toggled.connect(self.reset)
        form.addWidget(filters)
        self.range_box=QWidget();row=QHBoxLayout(self.range_box);row.setContentsMargins(0,0,0,0)
        self.start=QDateEdit(QDate.currentDate());self.end=QDateEdit(QDate.currentDate())
        for control,title in ((self.start,'조회 시작일'),(self.end,'조회 종료일')):
            control.setCalendarPopup(True);control.setDisplayFormat('yyyy.MM.dd');control.setMinimumWidth(130)
            control.setAccessibleName(title);control.dateChanged.connect(self.reset)
        row.addWidget(QLabel('기간'));row.addWidget(self.start);row.addWidget(QLabel('~'));row.addWidget(self.end);row.addStretch()
        form.addWidget(self.range_box);self.range_box.hide()
        self.period.currentIndexChanged.connect(lambda:self.range_box.setVisible(self.period.currentData()=='custom'))
        form.addWidget(self.proof_only)
        self.form_layout=form
        self.form.hide()
        self.pager=QWidget(self);self.pager.setObjectName('inquiryPager');row=QHBoxLayout(self.pager);row.setContentsMargins(0,0,0,0);row.setSpacing(4)
        self.previous=QPushButton('‹');self.next=QPushButton('›');self.caption=ElidingLabel()
        for control,title in ((self.previous,'이전 100건'),(self.next,'다음 100건')):
            control.setAccessibleName(title);control.setToolTip(title);control.setMaximumWidth(40)
        self.previous.clicked.connect(lambda:self.turn(-1));self.next.clicked.connect(lambda:self.turn(1))
        row.addWidget(self.caption,1);row.addWidget(self.previous);row.addWidget(self.next)
        self.basis.setToolTip('확인된 날짜만 기간 조회합니다. 날짜 미정·연도 확인 필요는 임의 분류하지 않습니다.\n배차 접수일: 현재 접수 업무 완료일. 배차 완료일: 입력한 확정일 우선, 없으면 최초 저장일. 배송 완료일: 완료 확인 처리일.')
    @property
    def active_dialog(self):
        return self.dialog if self.dialog is not None and self.dialog.isVisible() else None

    def add_unreviewed(self,control):self.form_layout.addWidget(control)

    def refresh_companies(self):
        current=self.company.currentData()
        self.company.blockSignals(True)
        self.company.clear()
        for key,title in {'all':'회사 전체',**self.workspace.store.company_choices()}.items():self.company.addItem(title,key)
        self.company.setCurrentIndex(max(0,self.company.findData(current)))
        self.company.blockSignals(False)

    def open_conditions(self):
        workspace=self.workspace
        if workspace.browsing_blocked():return
        if self.dialog is None:
            self.dialog=QDialog(workspace);self.dialog.setWindowTitle('통합 조회 조건')
            self.dialog.setWindowModality(Qt.WindowModality.WindowModal)
            self.dialog.setMinimumSize(360,260)
            layout=QVBoxLayout(self.dialog)
            area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidget(self.form);self.form.show();layout.addWidget(area,1)
            self.form_layout.addStretch()
            hint=QLabel('선택 즉시 조회에 반영됩니다. 닫아도 조회 조건은 유지합니다.')
            hint.setWordWrap(True);layout.addWidget(hint)
            self.close_button=QPushButton('닫기');self.close_button.clicked.connect(self.dialog.accept)
            layout.addWidget(self.close_button,0,Qt.AlignmentFlag.AlignRight)
        from uni_ui.widgets import inherit_workspace_palette
        inherit_workspace_palette(self.dialog,workspace)
        area=workspace.screen().availableGeometry()
        self.dialog.resize(min(680,area.width()-32),min(480,area.height()-48))
        if workspace.property('shippingDesignEnabled'):
            from shipping_design import style_dialog
            style_dialog(self.dialog)
            self.dialog.resize(min(840,area.width()-48),min(700,area.height()-48))
        self.dialog.open()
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
        self.caption.setText(f'{first}~{last} / {self.count}건')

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
