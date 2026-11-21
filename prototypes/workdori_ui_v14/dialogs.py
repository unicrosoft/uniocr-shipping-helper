"""Larger explicit-action prompt; labels, ordering and results are unchanged."""
from PySide6.QtCore import QSize,QTimer
from PySide6.QtWidgets import QLabel,QPushButton
from workdori_ui.dialogs import Prompt as PreviousPrompt
from workdori_ui.theme import stylesheet
from workdori_ui.presentation import apply_typography

PROMPT_STYLE='''
QDialog#workdoriPrompt14 {font-family:Pretendard;}
QDialog#workdoriPrompt14 QLabel#promptTitle14 {font-family:Pretendard;font-size:22px;font-weight:600;}
QDialog#workdoriPrompt14 QLabel#promptBody14 {font-family:Pretendard;font-size:18px;font-weight:400;}
QDialog#workdoriPrompt14 QPushButton {font-family:Pretendard;font-size:18px;font-weight:600;padding:8px 16px;min-height:30px;}
QDialog#workdoriPrompt14 QPushButton#closeDialog {font-size:22px;font-weight:600;padding:0;min-width:46px;max-width:46px;min-height:46px;max-height:46px;}
'''
class Prompt(PreviousPrompt):
    def __init__(self,parent,title,body,actions):
        super().__init__(parent,title,body,actions)
        self.setObjectName('workdoriPrompt14')
        self.message.setObjectName('promptBody14')
        for label in self.findChildren(QLabel):
            if label.property('role')=='section':label.setObjectName('promptTitle14')
        self.setStyleSheet(stylesheet()+PROMPT_STYLE)
        layout=self.layout();layout.setContentsMargins(24,24,24,24);layout.setSpacing(16)
        for index in (0,layout.count()-1):layout.itemAt(index).widget().layout().setSpacing(16)
        for b in self.findChildren(QPushButton):
            if b.objectName()=='closeDialog':b.setFixedSize(48,48)
            else:b.setMinimumHeight(48)
        apply_typography(self,calendar_type=())
        self.setMinimumSize(self.minimumSizeHint().expandedTo(QSize(720,320)))
        self.resize(self.size().expandedTo(QSize(800,320)))

    def _queue_fit(self):
        if getattr(self,'_fit_pending',False):return
        self._fit_pending=True
        QTimer.singleShot(0,self._fit_message)
    def _fit_message(self):
        self._fit_pending=False
        needed=self.message.heightForWidth(max(1,self.message.width()))
        if needed>self.message.minimumHeight():self.message.setMinimumHeight(needed)
        self.layout().activate()
        required=self.minimumSizeHint()
        if self.width()<required.width() or self.height()<required.height():
            self.resize(self.size().expandedTo(required))
    def showEvent(self,event):
        super().showEvent(event);self._queue_fit()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.isVisible() and hasattr(self,'message'):self._queue_fit()
