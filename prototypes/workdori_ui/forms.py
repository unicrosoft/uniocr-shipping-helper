"""Grouped fields and read-only detail panels, without save behavior."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPlainTextEdit
from .primitives import box,fields,row,multiline_input

def group(title,pairs,controls=None):
    w,v=box(title);w.setObjectName('formGroup');v.setAlignment(Qt.AlignmentFlag.AlignTop);g,inputs=fields(pairs,editable=True);v.addWidget(g)
    if controls is not None:controls.update(inputs)
    return w

def text_view(text=''):
    w=multiline_input(text,read_only=True);w.setMinimumSize(0,0);return w

def detail_box(title,body,actions=()):
    p,v=box(title);v.addWidget(text_view(body),1)
    if actions:v.addWidget(row(*actions))
    return p
