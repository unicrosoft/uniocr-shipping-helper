"""Presentation for registered module links; no feature discovery or aggregates."""
from PySide6.QtCore import Qt, Signal, QEvent, QSize
from PySide6.QtWidgets import QWidget, QVBoxLayout, QGridLayout, QButtonGroup
from .widgets import label, button, module_button, panel, row, scroll
from .presentation import apply_design
from .assets import icon


def module_icon(key):
    return {'home': 'house', 'shipping': 'truck', 'ocr': 'scan-line',
            'journal': 'file-text', 'calendar': 'calendar-days'}.get(key, 'package')


class SidebarNavigation(QWidget):
    """Index selection interface. PageMenu alone decides whether a move succeeds."""
    currentChanged = Signal(int)

    def __init__(self, specs, parent=None):
        super().__init__(parent)
        self._current = -1
        self._buttons = []
        self.group = QButtonGroup(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(8)
        for i, spec in enumerate(specs):
            control = module_button(spec.title, icon_name=module_icon(spec.key))
            control.setAccessibleName(spec.title); control.setToolTip(spec.title)
            control.installEventFilter(self)
            self.group.addButton(control, i); self._buttons.append(control)
            layout.addWidget(control)
        self.group.idClicked.connect(self.setCurrentIndex)
        apply_design(self)
        # Reserve the left marker in every state, so selection/focus cannot
        # shift the icon or text. The selected text alone becomes Semibold.
        self.setStyleSheet(self.styleSheet() + '''
QPushButton[role="navigation"] {border:1px solid transparent;border-left:4px solid transparent;}
QPushButton[role="navigation"]:hover {border:1px solid #98A2B3;border-left:4px solid #98A2B3;}
QPushButton[role="navigation"]:focus {border:1px solid #155EEF;border-left:4px solid #155EEF;}
QPushButton[role="navigation"]:checked {border:1px solid #155EEF;border-left:4px solid #155EEF;font-weight:600;}
''')

    def count(self):
        return len(self._buttons)

    def button(self, index):
        return self._buttons[index]

    def currentIndex(self):
        return self._current

    def setCurrentIndex(self, index):
        if not -1 <= index < self.count(): return
        old = self._current; self._current = index
        self.group.setExclusive(False)
        for i, control in enumerate(self._buttons): control.setChecked(i == index)
        self.group.setExclusive(True)
        if old != index: self.currentChanged.emit(index)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and watched in self._buttons:
            keys = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1, Qt.Key.Key_Home: 0, Qt.Key.Key_End: self.count()-1}
            if event.key() in keys:
                index = self._buttons.index(watched)
                target = ((index + keys[event.key()]) % self.count() if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) else keys[event.key()])
                self.setCurrentIndex(target)
                if self._current >= 0: self.button(self._current).setFocus()
                return True
        return super().eventFilter(watched, event)


class DesignHome(QWidget):
    requested = Signal(str)

    def __init__(self, specs, parent=None):
        super().__init__(parent)
        self.setObjectName('workspaceHome')
        content = QWidget(); layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 32, 32, 32); layout.setSpacing(24)
        layout.addWidget(label('홈', 'title'))
        layout.addWidget(label('필요한 도구를 한 창에서.', 'section'))
        layout.addWidget(label('메뉴를 바꿔도 열어 둔 문서와 입력은 그대로 남습니다.', 'muted'))
        cards = QWidget(); self.grid = QGridLayout(cards)
        self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(24)
        self.cards = []; self.columns = 0; self.open_buttons = {}
        for spec in specs:
            card, body = panel()
            glyph = label(); glyph.setPixmap(icon(module_icon(spec.key)).pixmap(QSize(24,24)))
            glyph.setFixedSize(24,24)
            body.addWidget(row(glyph, label(spec.title, 'section'), stretch=True))
            control = button('작업 공간 열기  →', primary=True)
            control.setAccessibleName(spec.title + ' 작업 공간 열기')
            control.clicked.connect(lambda checked=False, key=spec.key: self.requested.emit(key))
            body.addWidget(control, 0, Qt.AlignmentFlag.AlignLeft)
            self.open_buttons[spec.key] = control
            self.cards.append(card); self.grid.addWidget(card, len(self.cards)-1, 0)
        layout.addWidget(cards)
        layout.addWidget(label('하나의 모듈, 하나의 작업 공간 · 작업 상태는 각 모듈에서 유지합니다.', 'muted'))
        layout.addStretch()
        layout.addWidget(label('로컬 작업 공간 · 원본 문서를 외부로 전송하지 않습니다.', 'muted'))
        outer = QVBoxLayout(self); outer.setContentsMargins(0,0,0,0)
        self.area = scroll(content); outer.addWidget(self.area)
        apply_design(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        columns = 2 if self.width() >= 850 else 1
        if columns != self.columns:
            self.columns = columns
            for i, card in enumerate(self.cards):
                self.grid.removeWidget(card); self.grid.addWidget(card, i//columns, i%columns)
            self.grid.setColumnStretch(0,1); self.grid.setColumnStretch(1,int(columns == 2))
