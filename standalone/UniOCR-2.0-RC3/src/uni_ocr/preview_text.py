"""Selectable OCR preview; every copy uses the owner's protected writer."""
from PySide6.QtCore import QEvent,Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QPlainTextEdit,QMenu


class PreviewText(QPlainTextEdit):
    def __init__(self,copy_callback,fallback_copy,parent=None):
        super().__init__(parent)
        self.copy_callback=copy_callback
        self.fallback_copy=fallback_copy
        self.setReadOnly(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |
                                     Qt.TextInteractionFlag.TextSelectableByKeyboard)

    def selected_text(self):
        return self.textCursor().selectedText().replace('\u2029','\n')

    def copy(self):
        text=self.selected_text()
        if text:self.copy_callback(text)

    def event(self,event):
        if event.type()==QEvent.Type.ShortcutOverride and event.matches(QKeySequence.StandardKey.Copy):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self,event):
        if event.matches(QKeySequence.StandardKey.Copy):
            if self.textCursor().hasSelection():self.copy()
            else:self.fallback_copy()
            event.accept()
        else:super().keyPressEvent(event)

    def contextMenuEvent(self,event):
        menu=QMenu(self)
        action=menu.addAction('복사',self.copy)
        action.setEnabled(self.textCursor().hasSelection())
        action=menu.addAction('전체 선택',self.selectAll)
        action.setEnabled(bool(self.toPlainText()))
        try:menu.exec(event.globalPos())
        finally:menu.deleteLater()
