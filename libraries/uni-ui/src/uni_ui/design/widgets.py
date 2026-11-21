"""Presentation primitives; all values, choices and callbacks belong to callers."""
from datetime import date
from PySide6.QtCore import Qt,QDate,QSize
from PySide6.QtWidgets import (QWidget,QFrame,QLabel,QPushButton,QLineEdit,QPlainTextEdit,QDateEdit,
    QHBoxLayout,QVBoxLayout,QGridLayout,QScrollArea,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView)
from .assets import icon
from .tables import RowDelegate

def label(text='',role=None):
    result=QLabel(text);result.setTextFormat(Qt.TextFormat.PlainText);result.setWordWrap(True)
    if role:result.setProperty('role',role)
    return result

def button(text,callback=None,*,primary=False,role=None,enabled=True,icon_name=None):
    result=QPushButton(text);result.setMinimumHeight(48);result.setEnabled(enabled)
    role='primary' if primary else role
    if role:
        if role not in ('primary','navigation','danger'):raise ValueError('Unknown button presentation role')
        result.setProperty('role',role)
        if role=='danger':result.setProperty('danger',True)
        if role=='navigation':result.setCheckable(True)
    if icon_name:
        result.setIcon(icon(icon_name,'#FFFFFF' if role=='primary' else '#B42318' if role=='danger' else '#182230'));result.setIconSize(QSize(24,24))
    if callback is not None:result.clicked.connect(callback)
    return result

def module_button(text,callback=None,*,checked=False,enabled=True,icon_name=None):
    result=button(text,callback,role='navigation',enabled=enabled,icon_name=icon_name);result.setChecked(checked);return result

def line_edit(text='',*,read_only=False,placeholder=''):
    result=QLineEdit(text);result.setMinimumHeight(48);result.setReadOnly(read_only);result.setPlaceholderText(placeholder);return result

def multiline_edit(text='',*,read_only=False):
    result=QPlainTextEdit(text);result.setReadOnly(read_only);return result

def row(*widgets,stretch=False):
    result=QWidget();layout=QHBoxLayout(result);layout.setContentsMargins(0,0,0,0);layout.setSpacing(16)
    for widget in widgets:layout.addWidget(widget)
    if stretch:layout.addStretch()
    return result

def column(*widgets):
    result=QWidget();layout=QVBoxLayout(result);layout.setContentsMargins(0,0,0,0);layout.setSpacing(16)
    for widget in widgets:layout.addWidget(widget)
    return result,layout

def panel(title=None):
    result=QFrame();result.setObjectName('panel');layout=QVBoxLayout(result);layout.setContentsMargins(24,24,24,24);layout.setSpacing(16)
    if title:layout.addWidget(label(title,'section'))
    return result,layout

def scroll(content):
    content.setProperty('uniDesignScrollContent',True)
    result=QScrollArea();result.setWidgetResizable(True);result.setWidget(content);result.setMinimumSize(0,0);return result

def fields(pairs):
    result=QWidget();layout=QGridLayout(result);layout.setContentsMargins(0,0,0,0);layout.setHorizontalSpacing(24);layout.setVerticalSpacing(8);controls={}
    for i,(caption,value) in enumerate(pairs):
        x=i%2;y=i//2*2;layout.addWidget(label(caption,'muted'),y,x);control=line_edit(value);layout.addWidget(control,y+1,x);controls[caption]=control
    for i in (0,1):layout.setColumnStretch(i,1)
    return result,controls

def table(headers,rows,*,numeric_columns=(),selection_mode=QAbstractItemView.SelectionMode.SingleSelection):
    result=QTableWidget(len(rows),len(headers));result.setHorizontalHeaderLabels(headers);result.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    result.horizontalHeader().setMinimumHeight(64);result.verticalHeader().hide();result.verticalHeader().setDefaultSectionSize(80)
    result.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);result.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);result.setSelectionMode(selection_mode)
    result.setWordWrap(True);result.setShowGrid(False);result.setItemDelegate(RowDelegate(result));result.setMouseTracking(True);result.viewport().setMouseTracking(True)
    for col in range(len(headers)):
        alignment=Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if col in numeric_columns else Qt.AlignmentFlag.AlignLeft)
        result.horizontalHeaderItem(col).setTextAlignment(alignment)
        for row,values in enumerate(rows):
            item=QTableWidgetItem(str(values[col]));item.setToolTip(str(values[col]));item.setTextAlignment(alignment);result.setItem(row,col,item)
    from .tables import TableHover
    result._design_hover=TableHover(result)
    return result

def native_date_edit(value):
    if isinstance(value,date):value=QDate(value.year,value.month,value.day)
    if not isinstance(value,QDate):raise TypeError('A caller-confirmed date is required')
    if not value.isValid():raise ValueError('A valid caller-confirmed date is required')
    result=QDateEdit(value);result.setCalendarPopup(True);result.setDisplayFormat('yyyy.MM.dd');result.setMinimumHeight(48);result.setMinimumWidth(208);return result
