"""Generic native window event routing, with no module/service ownership."""
from dataclasses import dataclass
from typing import Callable
from PySide6.QtWidgets import QMainWindow
from .theme import DEFAULT_THEME


@dataclass
class WindowEvents:
    resize: Callable[[], None] = lambda: None
    close: Callable[[object], None] | None = None
    drag_enter: Callable[[object], None] | None = None
    drag_move: Callable[[object], None] | None = None
    drop: Callable[[object], None] | None = None


class ModuleWindow(QMainWindow):
    """Composition supplies callbacks; this window never creates a DB or worker."""
    def __init__(self, events=None):
        super().__init__()
        font = self.font()
        font.setFamily(DEFAULT_THEME.font_family)
        self.setFont(font)
        self.events = events or WindowEvents()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'events'):
            self.events.resize()

    def closeEvent(self, event):
        if self.events.close is None:
            super().closeEvent(event)
        else:
            self.events.close(event)

    def dragEnterEvent(self, event):
        if self.events.drag_enter is not None:
            self.events.drag_enter(event)

    def dragMoveEvent(self, event):
        if self.events.drag_move is not None:
            self.events.drag_move(event)

    def dropEvent(self, event):
        if self.events.drop is not None:
            self.events.drop(event)
