"""Existing title/body form, with the previously approved unsaved guard."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLineEdit,QPlainTextEdit,QLabel
from uni_ui.design import Prompt,line_edit,multiline_edit,label

UNSAVED_TITLE='저장하지 않은 변경 사항'
UNSAVED_BODY='변경 내용을 저장한 뒤 이동할까요?\n계속 편집하거나 ×로 닫으면 입력 내용이 그대로 유지됩니다.'
UNSAVED_ACTIONS=(('계속 편집','continue'),('저장하고 이동','save'))
EDITOR_BODY='제목과 본문을 수정하는 시제품 입력입니다. 반복 계산·저장 규칙은 연결하지 않았습니다.'


class EventDialog(Prompt):
    save_requested=Signal(object)

    def __init__(self,parent,event):
        super().__init__(parent,'일정 수정' if event else '일정 등록',EDITOR_BODY,(('취소','cancel'),('저장','save')))
        self.initial_title=event.title if event else '';self.initial_body=event.body if event else '';self.guard=None
        self.title_input=line_edit(self.initial_title,placeholder='일정 제목');self.title_input.setAccessibleName('일정 제목')
        self.body_input=multiline_edit(self.initial_body);self.body_input.setMinimumHeight(160);self.body_input.setAccessibleName('일정 내용')
        self.error=label('','warning');self.error.hide()
        self.add_content(self.title_input);self.add_content(self.body_input);self.add_content(self.error)
        self.buttons['save'].setEnabled(bool(self.initial_title.strip()))
        self.title_input.textChanged.connect(lambda text:self.buttons['save'].setEnabled(bool(text.strip())))

    @property
    def dirty(self):return self.title_input.text()!=self.initial_title or self.body_input.toPlainText()!=self.initial_body

    def pick(self,choice):
        if choice=='cancel':self.request_close()
        elif choice=='save' and self.buttons['save'].isEnabled():self.save_requested.emit(None)

    def saved(self):
        self.initial_title=self.title_input.text();self.initial_body=self.body_input.toPlainText();super().pick('save')

    def reject(self):self.request_close()

    def closeEvent(self,event):
        if self.dirty:event.ignore();self.request_close()
        else:super().closeEvent(event)

    def request_close(self,after=None):
        if self.guard is not None:return
        if not self.dirty:
            super().reject()
            if after is not None:after()
            return
        guard=Prompt(self,UNSAVED_TITLE,UNSAVED_BODY,UNSAVED_ACTIONS);self.guard=guard
        guard.buttons['save'].setEnabled(self.buttons['save'].isEnabled())
        def finished(*_):
            choice=guard.choice;self.guard=None;guard.deleteLater()
            if choice=='save' and self.buttons['save'].isEnabled():self.save_requested.emit(after)
            else:self.raise_();self.activateWindow()
        guard.finished.connect(finished);guard.open()
