"""Explicit dialog actions. Caller supplies actions and owns saving/validation."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout
from .primitives import button,label,row

class Prompt(QDialog):
    """Two explicit actions and an independent close control; no real writes."""
    def __init__(self,parent,title,body,actions):
        super().__init__(parent);self.choice=None;self.buttons={};self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog|Qt.WindowType.FramelessWindowHint)
        self.setModal(True);self.resize(700,280)
        v=QVBoxLayout(self);v.setContentsMargins(24,20,24,24);v.setSpacing(18)
        close=button('×',self.reject);close.setObjectName('closeDialog');close.setAccessibleName('확인창 닫기');close.setFixedSize(34,34)
        v.addWidget(row(label(title,'section'),close));v.itemAt(0).widget().layout().setStretch(0,1)
        self.message=label(body);v.addWidget(self.message);v.addStretch()
        actions_row=row();actions_row.layout().addStretch()
        for caption,key in actions:
            b=button(caption,lambda checked=False,k=key:self.pick(k),primary=key in ('save','confirm'))
            self.buttons[key]=b;actions_row.layout().addWidget(b)
        v.addWidget(actions_row)
    def pick(self,choice):self.choice=choice;self.accept()
