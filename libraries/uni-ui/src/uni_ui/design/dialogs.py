"""Measure actual wrapped content; never assign a fixed dialog height."""
from math import ceil
from PySide6.QtCore import QEvent,QSize,QTimer,QPointF,Qt
from PySide6.QtGui import QFontMetrics,QTextLayout,QTextOption,QPainter,QPalette
from PySide6.QtWidgets import QLabel,QPushButton,QSizePolicy
from ._prompt_base import Prompt as PreviousPrompt
from .theme import stylesheet,COLORS as C
from .assets import load_fonts,icon,action_icon

STYLE='''
QDialog#contentPrompt {font-family:Pretendard;}
QDialog#contentPrompt QLabel#contentTitle {font-family:Pretendard;font-size:24px;font-weight:700;}
QDialog#contentPrompt QLabel#contentBody {font-family:Pretendard;font-size:20px;font-weight:400;}
QDialog#contentPrompt QPushButton {font-family:Pretendard;font-size:18px;font-weight:600;padding:8px 16px;min-height:30px;}
QDialog#contentPrompt QPushButton#closeDialog {font-size:22px;padding:0;min-width:46px;max-width:46px;min-height:46px;max-height:46px;}
'''

class WrappedLabel(QLabel):
    """Wrap long tokens for display without inserting characters into text()."""
    def __init__(self,text,parent=None):
        super().__init__(text,parent);self.setTextFormat(Qt.TextFormat.PlainText);self.setWordWrap(True)
        policy=QSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Minimum);policy.setHeightForWidth(True);self.setSizePolicy(policy)
    def _layout_text(self,width):
        layout=QTextLayout(self.text().replace('\n','\u2028'),self.font())
        option=QTextOption();option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere);layout.setTextOption(option)
        layout.beginLayout();height=0
        while True:
            line=layout.createLine()
            if not line.isValid():break
            line.setLineWidth(max(1,width));line.setPosition(QPointF(0,height));height+=line.height()
        layout.endLayout();return layout,int(ceil(max(height,self.fontMetrics().height())))
    def heightForWidth(self,width):return self._layout_text(width)[1]
    def minimumSizeHint(self):return QSize(0,self.fontMetrics().height())
    def sizeHint(self):
        natural=max((self.fontMetrics().horizontalAdvance(line) for line in self.text().splitlines()),default=1)
        width=min(720,max(1,natural));return QSize(width,self.heightForWidth(width))
    def paintEvent(self,event):
        painter=QPainter(self);painter.setClipRect(self.contentsRect());painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        layout,_=self._layout_text(self.contentsRect().width());layout.draw(painter,QPointF(self.contentsRect().x(),self.contentsRect().y()));painter.end()

class Prompt(PreviousPrompt):
    MAX_TEXT_WIDTH=720
    def __init__(self,parent,title,body,actions):
        load_fonts();super().__init__(parent,title,body,actions)
        from ._prompt_presentation import adopt_prompt
        adopt_prompt(self)
    def add_content(self,widget):
        """Keep the caller's actual input widget and callback connections."""
        self.layout().insertWidget(self.layout().count()-1,widget)
        self._content_presentation.request_fit()
