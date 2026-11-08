"""Plain-text controls shared by independently running desktop modules."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QComboBox, QScrollArea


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
