"""Accessible fixed swatches and literal-title preview, with no storage."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter,QPen,QColor
from PySide6.QtWidgets import QWidget,QPushButton,QVBoxLayout,QHBoxLayout,QLabel,QButtonGroup
from .colors import PALETTE,COLORS,NAMES,TITLE_INK,DEFAULT_COLOR

class Swatch(QPushButton):
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.isChecked():
            p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
            offset=(self.width()-32)//2
            p.setPen(QPen(QColor(TITLE_INK),2.5));p.drawLine(9+offset,16+offset,14+offset,21+offset);p.drawLine(14+offset,21+offset,23+offset,11+offset);p.end()

class ColorPicker(QWidget):
    changed=Signal(str)
    def __init__(self,key,theme,*,title='',done=False):
        super().__init__();self.key=key;self.theme=theme;self.done=done;self.title=title
        box=QVBoxLayout(self);box.setContentsMargins(0,0,0,0);box.setSpacing(8)
        row=QHBoxLayout();row.setSpacing(8);self.buttons={};self.group=QButtonGroup(self);self.group.setExclusive(True)
        for k,name,color in PALETTE:
            b=Swatch();b.setFixedSize(32,32);b.setCheckable(True);b.setToolTip(name);b.setAccessibleName('표시 색상 '+name)
            self.buttons[k]=b;self.group.addButton(b);row.addWidget(b);b.clicked.connect(lambda checked=False,k=k:self.select(k))
        row.addStretch();box.addLayout(row);self.name=QLabel();self.name.setWordWrap(True);box.addWidget(self.name)
        self.preview=QLabel();self.preview.setTextFormat(Qt.TextFormat.PlainText);self.preview.setWordWrap(True);self.preview.setContentsMargins(8,8,8,8);box.addWidget(self.preview);self.sync()
    def select(self,key):
        if key not in COLORS:return
        old=self.key;self.key=key;self.sync()
        if old!=key:self.changed.emit(key)
    def set_title(self,title):self.title=title;self.sync()
    def sync(self):
        for key,name,color in PALETTE:
            b=self.buttons[key];b.setChecked(key==self.key)
            b.setStyleSheet(f'QPushButton{{background:{color};color:{TITLE_INK};border:3px solid {self.theme.accent if key==self.key else color};border-radius:4px;padding:0;}} QPushButton:focus{{border:3px solid {self.theme.accent};}}')
        self.name.setText(NAMES[self.key]+(' · 기본색' if self.key==DEFAULT_COLOR else '')+' / 중요도·완료와 무관')
        self.preview.setText(('완료 · ' if self.done else '')+(self.title or '일정 제목 미리보기'))
        size=18 if self.property('commonCalendarDesign') else 14
        self.preview.setStyleSheet(f'background:{COLORS[self.key]};color:{TITLE_INK};border-radius:4px;font-size:{size}px;')
