"""Presentation-only layouts; no document, OCR, clipboard or settings policy."""
from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLayout, QScrollArea,
                              QSizePolicy, QVBoxLayout, QWidget)


class FlowLayout(QLayout):
    """Wrap whole tool groups without splitting their controls across rows."""
    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self.items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, index):
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.arrange(QRect(0, 0, width, 0), measure=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.arrange(rect)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self.items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def arrange(self, rect, measure=False):
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, row_height = area.x(), area.y(), 0
        for item in self.items:
            if item.isEmpty():
                continue
            size = item.sizeHint().expandedTo(item.minimumSize())
            if row_height and x + size.width() > area.x() + area.width():
                x, y, row_height = area.x(), y + row_height + self.spacing(), 0
            if not measure:
                item.setGeometry(QRect(QPoint(x, y), size))
            x += size.width() + self.spacing()
            row_height = max(row_height, size.height())
        return y + row_height - rect.y() + margins.bottom()


class ElidingLabel(QLabel):
    """Retain the full plain text and tooltip without widening the window."""
    def __init__(self, text='', parent=None):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setText(text)

    def setText(self, text):
        super().setText(text)
        self.setToolTip(text)

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideMiddle, self.contentsRect().width())
        painter.drawText(self.contentsRect(), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)


class ToolPanel(QScrollArea):
    """A bounded chrome area so tool rows cannot consume the document view."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAccessibleName('문서 도구 · 휠이나 Tab으로 나머지 도구 보기')
        self.setToolTip('폭에 맞춰 도구가 줄바꿈됩니다. 높이가 부족하면 이 영역에서 휠로 스크롤하거나 Tab으로 이동하세요.')
        self.content = QWidget()
        self.flow = FlowLayout(self.content)
        self.setWidget(self.content)
        self.viewport().installEventFilter(self)
        self.budget = 160
        self.queued = False

    def add_group(self, title, *widgets):
        group = QFrame()
        group.setObjectName('toolGroup')
        layout = QVBoxLayout(group)
        layout.setContentsMargins(7, 4, 7, 5)
        layout.setSpacing(3)
        label = QLabel(title)
        label.setObjectName('toolGroupTitle')
        layout.addWidget(label)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for widget in widgets:
            row.addWidget(widget)
            widget.installEventFilter(self)
            for child in widget.findChildren(QWidget):
                child.installEventFilter(self)
        layout.addLayout(row)
        self.flow.addWidget(group)
        self.queue_reflow()

    def set_height_budget(self, height):
        self.budget = height
        self.queue_reflow()

    def queue_reflow(self):
        if not self.queued:
            self.queued = True
            QTimer.singleShot(0, self.reflow)

    def reflow(self):
        self.queued = False
        height = max(1, self.flow.heightForWidth(self.viewport().width()))
        if self.content.minimumHeight() != height:
            self.content.setMinimumHeight(height)
        target = min(height, self.budget)
        if self.height() != target:
            self.setFixedHeight(target)

    def eventFilter(self, watched, event):
        if watched is self.viewport() and event.type() == QEvent.Type.Resize:
            self.queue_reflow()
        elif event.type() == QEvent.Type.FocusIn and isinstance(watched, QWidget):
            self.ensureWidgetVisible(watched, 4, 4)
        return super().eventFilter(watched, event)
