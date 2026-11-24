"""Read-only distinction between saving input and a business completion action."""
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QSizePolicy
from ..layouts import ElidingLabel


class ActionBoundaryNotice(QWidget):
    def __init__(self,parent,*,storage,completion,vertical=False):
        super().__init__(parent)
        self.setAccessibleName('내용 저장과 업무 완료 구분')
        self.storage_text='내용 저장 · '+storage
        self.completion_text='업무 완료 · '+completion
        self.full_text=self.storage_text+'\n'+self.completion_text
        self.setToolTip(self.full_text);self.setAccessibleDescription(self.full_text)
        self.setMinimumWidth(0);self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        layout=(QVBoxLayout if vertical else QHBoxLayout)(self);layout.setContentsMargins(0,4,0,4);layout.setSpacing(4 if vertical else 16)
        self.storage_label=ElidingLabel(self.storage_text,self)
        self.completion_label=ElidingLabel(self.completion_text,self)
        for name,control in (('내용 저장 안내',self.storage_label),('업무 완료 안내',self.completion_label)):
            control.setAccessibleName(name);control.setAccessibleDescription(control.text())
            control.setProperty('role','muted');control.setStyleSheet('font-size:16px;')
            layout.addWidget(control,1)
