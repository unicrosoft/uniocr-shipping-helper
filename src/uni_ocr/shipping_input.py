"""Keep native input behavior; recover a failed Copy using the existing app writer."""
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication,QLineEdit

class ShippingLineEdit(QLineEdit):
    def keyPressEvent(self,event):
        copying=event.matches(QKeySequence.StandardKey.Copy)
        selected=self.selectedText() if copying and self.echoMode()==QLineEdit.EchoMode.Normal else ''
        parent=self.parentWidget();owner=None
        while selected and parent is not None:
            if callable(getattr(parent,'copy_text',None)):owner=parent;break
            parent=parent.parentWidget()
        if owner is not None:
            prepare=getattr(owner,'prepare_native_copy',None)
            if callable(prepare):prepare()
        super().keyPressEvent(event)
        if not selected or owner is None or QApplication.clipboard().text()==selected:return
        # A valid native Copy can leave an empty clipboard; recover only that observed failure.
        # Reuse the application's bounded writer and generation guard; don't add timers here.
        owner.copy_text(selected)
