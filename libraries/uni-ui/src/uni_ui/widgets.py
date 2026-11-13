"""Plain-text controls shared by independently running desktop modules."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QComboBox, QScrollArea


def inherit_workspace_palette(dialog,parent):
    """Opt-in workspace windows only; leave standalone/default app palettes alone.

    A styled parent's palette can already contain default or transparent roles.
    Use the owning workspace's explicit palette, also through nested dialogs.
    """
    owner=parent
    while owner is not None:
        theme=getattr(owner,'workspace_theme',None)
        if theme is not None:
            dialog.setPalette(theme.palette())
            dialog.setProperty('ownedNoticeColor','#ffaaa0' if theme.name=='dark' else '#b42318')
            # Ancestor styles color the editor surface but Qt can still reset its
            # text role to the application default. Bind both at this window boundary.
            dialog.setStyleSheet(theme.dialog_style()+f'QDialog {{background:{theme.background};color:{theme.text};}} '
                f'QWidget#ownedDialogForm {{background:{theme.background};color:{theme.text};}} '
                f'QLabel {{color:{theme.text};background:transparent;}} '
                f'QPlainTextEdit {{background:{theme.surface};color:{theme.text};}}')
            return
        owner=owner.parentWidget()


def plain_label(text='', name='', *, font=None):
    result = QLabel(text)
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setWordWrap(True)
    if name:
        result.setObjectName(name)
    if font is not None:
        result.setFont(font)
    return result


def button(text, callback):
    result = QPushButton(text)
    result.clicked.connect(callback)
    return result


def combo(mapping, selected):
    result = QComboBox()
    for key, text in mapping.items():
        result.addItem(text, key)
    result.setCurrentIndex(max(0, result.findData(selected)))
    return result


def scroll(widget):
    result = QScrollArea()
    result.setWidgetResizable(True)
    result.setWidget(widget)
    return result
