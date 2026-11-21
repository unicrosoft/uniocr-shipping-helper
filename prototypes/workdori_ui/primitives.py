"""Qt presentation primitives. Callbacks and business decisions belong to screens."""
from PySide6.QtCore import Qt,QDate
from PySide6.QtWidgets import (QWidget,QFrame,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QGridLayout,
 QScrollArea,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QStyledItemDelegate,QLineEdit,QPlainTextEdit,QDateEdit)

def label(text,role=None):
    w=QLabel(text);w.setWordWrap(True);w.setTextFormat(Qt.TextFormat.PlainText)
    if role:w.setProperty('role',role)
    return w

def button(text,callback=None,*,primary=False,enabled=True):
    b=QPushButton(text);b.setEnabled(enabled)
    if primary:b.setProperty('role','primary')
    if callback:b.clicked.connect(callback)
    if not enabled:b.setToolTip('UI 검토 단계입니다. 실제 업무 처리는 연결하지 않았습니다.')
    return b

def row(*widgets,stretch=False):
    w=QWidget();layout=QHBoxLayout(w);layout.setContentsMargins(0,0,0,0);layout.setSpacing(12)
    for item in widgets:layout.addWidget(item)
    if stretch:layout.addStretch()
    return w

def box(title=None):
    w=QFrame();w.setObjectName('panel');layout=QVBoxLayout(w);layout.setContentsMargins(18,18,18,18);layout.setSpacing(12)
    if title:layout.addWidget(label(title,'section'))
    return w,layout

def column(*widgets):
    w=QWidget();layout=QVBoxLayout(w);layout.setContentsMargins(0,0,0,0);layout.setSpacing(14)
    for child in widgets:layout.addWidget(child)
    return w,layout

def scroll(content):
    content.setObjectName('scrollContent')
    area=QScrollArea();area.setWidgetResizable(True);area.setWidget(content);area.setMinimumSize(0,0)
    return area

def table(headers,values,*,height=62,delegate_factory=QStyledItemDelegate):
    w=QTableWidget(len(values),len(headers));w.setHorizontalHeaderLabels(headers)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    w.verticalHeader().hide();w.verticalHeader().setDefaultSectionSize(height)
    w.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    w.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    w.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    w.setWordWrap(True);w.setAlternatingRowColors(False);w.setShowGrid(False)
    w.setItemDelegate(delegate_factory(w))
    for r,items in enumerate(values):
        for c,value in enumerate(items):
            item=QTableWidgetItem(str(value));item.setToolTip(str(value));w.setItem(r,c,item)
    return w

def date_edit(value):
    w=QDateEdit(QDate(value.year,value.month,value.day));w.setCalendarPopup(True);w.setDisplayFormat('yyyy.MM.dd');w.setMinimumWidth(170)
    return w

def fields(pairs,*,editable=False):
    w=QWidget();g=QGridLayout(w);g.setContentsMargins(0,0,0,0);g.setHorizontalSpacing(28);g.setVerticalSpacing(10)
    controls={}
    for i,(caption,value) in enumerate(pairs):
        x=i%2;y=(i//2)*2;g.addWidget(label(caption,'muted'),y,x)
        control=text_input(value) if editable else label(value)
        control.setMinimumHeight(35);g.addWidget(control,y+1,x);controls[caption]=control
    for i in (0,1):g.setColumnStretch(i,1)
    return w,controls


def text_input(text='',*,read_only=False,placeholder=''):
    w=QLineEdit(text);w.setReadOnly(read_only);w.setPlaceholderText(placeholder);return w

def multiline_input(text='',*,read_only=False):
    w=QPlainTextEdit(text);w.setReadOnly(read_only);return w

def module_button(text,callback=None,*,checked=False,enabled=True):
    w=button(text,callback,enabled=enabled);w.setCheckable(True);w.setChecked(checked);w.setProperty('role','navigation');return w
