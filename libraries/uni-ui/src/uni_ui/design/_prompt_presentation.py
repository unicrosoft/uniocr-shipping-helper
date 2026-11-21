"""Apply approved content presentation without replacing the dialog or inputs."""
from math import ceil
from PySide6.QtCore import QObject,QEvent,QSize,QTimer
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QLabel,QPushButton
from ._prompt_base import Prompt as BasePrompt
from .theme import stylesheet,COLORS as C
from .assets import load_fonts,icon,action_icon
from .dialogs import STYLE,WrappedLabel

class ContentPresentation(QObject):
    MAX_TEXT_WIDTH=720
    def __init__(self,dialog):
        super().__init__(dialog);self.dialog=dialog;self._pending=False;self._fitting=False
        load_fonts();dialog.setObjectName('contentPrompt')
        old=dialog.message;dialog.message=WrappedLabel(old.text(),dialog);dialog.message.setObjectName('contentBody')
        dialog.layout().replaceWidget(old,dialog.message);old.hide();old.deleteLater()
        old=next(w for w in dialog.findChildren(QLabel) if w.property('role')=='section')
        title=WrappedLabel(old.text(),dialog);title.setProperty('role','section');title.setObjectName('contentTitle')
        dialog.layout().itemAt(0).widget().layout().replaceWidget(old,title);old.hide();old.deleteLater()
        self.title_label=title;dialog.title_label=title
        dialog.setStyleSheet(stylesheet()+STYLE)
        layout=dialog.layout();layout.setContentsMargins(24,24,24,24);layout.setSpacing(16)
        for index in reversed(range(layout.count())):
            if layout.itemAt(index).spacerItem() is not None:layout.takeAt(index)
        self.header=layout.itemAt(0).widget();self.action_row=layout.itemAt(layout.count()-1).widget()
        self.header.layout().setSpacing(16);self.action_row.layout().setSpacing(16)
        self.close_button=dialog.findChild(QPushButton,'closeDialog')
        for b in dialog.buttons.values():
            glyph=action_icon(b.text())
            if glyph:
                color='#FFFFFF' if b.property('role')=='primary' else C['danger'] if '삭제' in b.text() else C['text']
                b.setIcon(icon(glyph,color));b.setIconSize(QSize(24,24))
        dialog.ensurePolished()
        for w in dialog.findChildren(QLabel)+dialog.findChildren(QPushButton):w.ensurePolished()
        dialog.installEventFilter(self);self.fit()
    @staticmethod
    def _snap(value):return int(8*ceil(value/8))
    def fit(self):
        self._pending=False
        if self._fitting:return
        self._fitting=True
        try:
            dialog=self.dialog;layout=dialog.layout()
            fm=QFontMetrics(dialog.message.font());tm=QFontMetrics(self.title_label.font())
            natural=max((fm.horizontalAdvance(line) for line in dialog.message.text().splitlines()),default=0)
            title_width=tm.horizontalAdvance(self.title_label.text())+self.close_button.sizeHint().width()+16
            action_width=self.action_row.layout().sizeHint().width()
            # Custom input controls keep their own minimum sizes. They remain in
            # this same layout, so heightForWidth includes them automatically.
            preferred=min(self.MAX_TEXT_WIDTH,max(natural,title_width,action_width))
            minimum=max(self.header.minimumSizeHint().width(),self.action_row.minimumSizeHint().width(),layout.minimumSize().width()-48)
            width=self._snap(max(preferred,minimum)+48)
            height=layout.totalHeightForWidth(width)
            if height<0:height=layout.totalSizeHint().height()
            target=QSize(width,self._snap(height))
            if dialog.size()!=target:dialog.resize(target)
            layout.activate()
        finally:self._fitting=False
    def request_fit(self):
        if not self._pending and not self._fitting:
            self._pending=True;QTimer.singleShot(0,self,self.fit)
    def eventFilter(self,obj,event):
        if event.type() in (QEvent.Type.Show,QEvent.Type.Resize,QEvent.Type.LayoutRequest):self.request_fit()
        return False

def adopt_prompt(dialog):
    if not isinstance(dialog,BasePrompt):return None
    controller=getattr(dialog,'_content_presentation',None)
    if controller is None:
        controller=ContentPresentation(dialog);dialog._content_presentation=controller
    else:controller.request_fit()
    return controller
