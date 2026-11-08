"""Session-only file picker; keeps paths, never document contents or OCR results."""
import os
from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton


def path_key(path):
    return os.path.normcase(os.path.abspath(path)) if path is not None else None


class DocumentList(QWidget):
    open_requested = Signal(str)
    paths_removed = Signal(object)

    def __init__(self):
        super().__init__()
        self.items = {}
        self.active_path = None
        self.setMinimumWidth(165)
        self.setMaximumWidth(320)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 8, 0)
        self.heading = QLabel('파일 목록 (0)')
        self.heading.setToolTip('굵은 글씨가 현재 열린 파일입니다.')
        layout.addWidget(self.heading)
        note = QLabel('클릭·Enter로 열기/복원')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.list = QListWidget()
        self.list.setAccessibleName('OCR 파일 목록')
        self.list.setAcceptDrops(False)
        self.list.viewport().setAcceptDrops(False)
        self.list.setDragEnabled(False)
        self.list.itemClicked.connect(self.request_open)
        self.list.itemActivated.connect(self.request_open)
        layout.addWidget(self.list, 1)
        buttons = QHBoxLayout()
        self.remove_button = QPushButton('목록 제거')
        self.remove_button.setToolTip('목록 항목과 해당 복원용 메모리를 정리합니다. 원본 파일과 현재 열린 문서는 유지합니다.')
        self.remove_button.clicked.connect(self.remove_selected)
        buttons.addWidget(self.remove_button)
        self.clear_button = QPushButton('목록 비우기')
        self.clear_button.setToolTip('목록과 복원용 메모리를 비웁니다. 원본 파일과 현재 열린 문서는 유지합니다.')
        self.clear_button.clicked.connect(self.clear)
        buttons.addWidget(self.clear_button)
        layout.addLayout(buttons)
        self.list.currentItemChanged.connect(self.update_buttons)
        self.refresh()

    def paths(self):
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]

    def add_paths(self, paths):
        added = 0
        for path in paths:
            key = path_key(path)
            if key in self.items:
                continue
            item = QListWidgetItem(Path(path).name)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.list.addItem(item)
            self.items[key] = item
            added += 1
        # Adding entries never opens one or changes the currently displayed file.
        self.set_active_path(self.active_path, select=False)
        self.refresh()
        return added

    def request_open(self, item):
        if self.isEnabled() and item is not None:
            self.open_requested.emit(item.data(Qt.ItemDataRole.UserRole))

    def set_active_path(self, path, *, select=True):
        old = self.items.get(path_key(self.active_path))
        current = self.items.get(path_key(path))
        for item, active in [(old, False), (current, True)]:
            if item is not None:
                font = item.font()
                font.setBold(active)
                item.setFont(font)
        self.active_path = path
        if select:
            self.list.setCurrentItem(current)
            if current is not None:
                self.list.scrollToItem(current)

    def remove_selected(self):
        if not self.isEnabled():
            return
        item = self.list.currentItem()
        if item is not None:
            path = item.data(Qt.ItemDataRole.UserRole)
            self.items.pop(path_key(path))
            self.list.takeItem(self.list.row(item))
            self.set_active_path(self.active_path)
            self.refresh()
            self.paths_removed.emit([path])

    def clear(self):
        if not self.isEnabled():
            return
        paths = self.paths()
        self.items.clear()
        self.list.clear()
        self.refresh()
        self.paths_removed.emit(paths)

    def update_buttons(self, *args):
        self.remove_button.setEnabled(self.list.currentItem() is not None)
        self.clear_button.setEnabled(self.list.count() > 0)

    def refresh(self):
        self.heading.setText(f'파일 목록 ({self.list.count()})')
        self.update_buttons()
        self.setVisible(self.list.count() > 0)
