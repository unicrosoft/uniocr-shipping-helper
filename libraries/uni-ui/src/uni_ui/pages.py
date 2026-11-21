"""Page switching only. No storage, recognition, global shortcuts or process ownership.

Factories receive their dependencies through their own composition roots. A menu
neither discovers modules on disk nor opens databases on their behalf.
"""
from dataclasses import dataclass
from typing import Callable
import re

from PySide6.QtCore import Qt, QSignalBlocker, Signal, QPoint
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (QWidget, QMainWindow, QHBoxLayout, QVBoxLayout,
                              QListWidget, QStackedWidget, QPushButton, QTabBar, QMenu)
from .widgets import plain_label


@dataclass
class Page:
    widget: QWidget
    may_leave: Callable[[], bool] = lambda: True


@dataclass(frozen=True)
class PageSpec:
    key: str
    title: str
    create: Callable[[], Page]

    def __post_init__(self):
        if not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}', self.key):
            raise ValueError('Invalid page key')
        if not isinstance(self.title, str) or not self.title.strip() or not callable(self.create):
            raise ValueError('Invalid page title or factory')


class PageMenu(QWidget):
    """Reusable menu board. Created pages retain their widgets and editing state.

    Module controllers own worker shutdown and save/close decisions. may_leave
    may veto navigation, but the menu never saves, cancels or discards work.
    """
    current_changed = Signal(str)
    page_failed = Signal(str, str)  # Key and exception TYPE only; no document text.
    leave_blocked = Signal(str)

    def __init__(self, specs, parent=None, *, navigation_mode='list'):
        super().__init__(parent)
        if navigation_mode not in ('list', 'tabs', 'sidebar'):
            raise ValueError('Unknown navigation mode')
        self.navigation_mode = navigation_mode
        self.specs = tuple(specs)
        keys = [s.key for s in self.specs]
        if len(keys) != len(set(keys)):
            raise ValueError('Duplicate page key')
        self._pages = {}
        self.current_key = None
        self._changing = False
        outer = QVBoxLayout(self)
        if navigation_mode in ('tabs', 'sidebar'):
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)
        self.error = plain_label()
        self.error.setAccessibleName('페이지 연결 안내')
        self.error.hide()
        self.retry = QPushButton('다시 열기')
        self.retry.hide()
        self._failed_key = None
        self.retry.clicked.connect(lambda: self.select(self._failed_key) if self._failed_key else None)
        if navigation_mode == 'sidebar':
            from .design import apply_design
            self.feedback = QWidget()
            feedback_layout = QVBoxLayout(self.feedback)
            feedback_layout.setContentsMargins(24,16,24,16)
            feedback_layout.addWidget(self.error)
            feedback_layout.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignRight)
            apply_design(self.feedback)
            self.feedback.hide()
        else:
            outer.addWidget(self.error)
            outer.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignRight)
        row = QHBoxLayout()
        if navigation_mode == 'sidebar':
            from .design.workspace import SidebarNavigation
            self.navigation = SidebarNavigation(self.specs)
        else:
            self.navigation = QTabBar() if navigation_mode == 'tabs' else QListWidget()
        self.navigation.setAccessibleName('업무 메뉴')
        if navigation_mode == 'list':
            self.navigation.setMinimumWidth(120)
            self.navigation.setMaximumWidth(220)
        elif navigation_mode == 'tabs':
            self.navigation.setExpanding(False)
            self.navigation.setDrawBase(False)
            self.navigation.setTabsClosable(False)
            self.navigation.setMovable(False)
        self.stack = QStackedWidget()
        self.empty = plain_label('메뉴에서 업무를 선택해 주세요.' if self.specs else '연결된 업무가 없습니다.')
        self.stack.addWidget(self.empty)
        for spec in self.specs:
            if navigation_mode == 'list':
                self.navigation.addItem(spec.title)
                self.navigation.item(self.navigation.count()-1).setToolTip(spec.title)
            elif navigation_mode == 'tabs':
                index = self.navigation.addTab(spec.title)
                self.navigation.setTabToolTip(index, spec.title)
        if navigation_mode == 'list':
            self.navigation.currentRowChanged.connect(self._selected_row)
            row.addWidget(self.navigation)
        elif navigation_mode == 'tabs':
            self.navigation.currentChanged.connect(self._selected_row)
            self.tab_strip = QWidget()
            self.tab_strip.setObjectName('workspaceTabStrip')
            self.tab_layout = QHBoxLayout(self.tab_strip)
            self.tab_layout.setContentsMargins(12, 4, 12, 0)
            self.tab_layout.setSpacing(12)
            self.tab_layout.addWidget(self.navigation)
            outer.insertWidget(0, self.tab_strip)
            row.setContentsMargins(0, 0, 0, 0)
        else:
            self.navigation.currentChanged.connect(self._selected_row)
            self.sidebar = QWidget(); self.sidebar.setObjectName('sidebar')
            self.sidebar_layout = QVBoxLayout(self.sidebar)
            self.sidebar_layout.setContentsMargins(16,32,16,24)
            self.sidebar_layout.setSpacing(24)
            self.sidebar_layout.addWidget(self.navigation)
            self.sidebar_layout.addStretch()
            from .design import apply_design, scroll
            apply_design(self.sidebar)
            self.sidebar_area = scroll(self.sidebar)
            self.sidebar_area.setFixedWidth(264)
            apply_design(self.sidebar_area)
            self.sidebar.setStyleSheet(self.sidebar.styleSheet() + '\nQWidget#sidebar {background:#F1F5F9;border-right:1px solid #CBD5E1;}')
            row.addWidget(self.sidebar_area)
            row.setContentsMargins(0,0,0,0); row.setSpacing(0)
            # Reuse the same page selection contract when the sidebar would
            # leave less than the existing 640px work area. No page is moved,
            # recreated or closed when this presentation changes.
            from .design import button
            self.compact_bar=QWidget();compact_layout=QVBoxLayout(self.compact_bar)
            compact_layout.setContentsMargins(8,8,8,8)
            self.compact_button=button('메뉴');compact_layout.addWidget(self.compact_button);compact_layout.addStretch()
            self.compact_menu=QMenu(self.compact_button);self.compact_actions={}
            for spec in self.specs:
                action=QAction(spec.title,self.compact_menu);action.setCheckable(True)
                action.triggered.connect(lambda checked=False,key=spec.key:self.select(key))
                self.compact_menu.addAction(action);self.compact_actions[spec.key]=action
            apply_design(self.compact_bar);apply_design(self.compact_menu)
            self.compact_button.clicked.connect(lambda:self.compact_menu.popup(self.compact_button.mapToGlobal(QPoint(0,self.compact_button.height()))))
            self.compact_button.ensurePolished()
            self.compact_bar.setFixedWidth(((self.compact_button.sizeHint().width()+16+7)//8)*8)
            self.compact_bar.hide();row.insertWidget(0,self.compact_bar)
        if navigation_mode == 'sidebar':
            body = QVBoxLayout(); body.setContentsMargins(0,0,0,0); body.setSpacing(0)
            body.addWidget(self.feedback); body.addWidget(self.stack,1)
            row.addLayout(body,1)
        else:
            row.addWidget(self.stack, 1)
        outer.addLayout(row, 1)

    def _selected_row(self, row):
        if row >= 0:
            self.select(self.specs[row].key)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.navigation_mode=='sidebar':
            compact=self.width()<640+self.sidebar_area.width()
            self.sidebar_area.setVisible(not compact)
            self.compact_bar.setVisible(compact)
            if not compact:self.compact_menu.close()

    def _sync_selection(self):
        with QSignalBlocker(self.navigation):
            index = next((i for i, s in enumerate(self.specs) if s.key == self.current_key), -1)
            if self.navigation_mode == 'list':
                self.navigation.setCurrentRow(index)
            else:
                self.navigation.setCurrentIndex(index)
        if self.navigation_mode=='sidebar':
            for spec in self.specs:
                action=self.compact_actions[spec.key];selected=spec.key==self.current_key
                action.setChecked(selected);font=action.font();font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Normal);action.setFont(font)
            title=next((s.title for s in self.specs if s.key==self.current_key),'업무 선택')
            self.compact_button.setToolTip('업무 메뉴 · '+title)
            self.compact_button.setAccessibleName('업무 메뉴 · '+title)

    def _fail(self, key, exc):
        self.error.setText('업무 화면을 열지 못했습니다. 이전 화면과 입력은 유지됩니다. 다시 열기를 시도해 주세요.')
        self.error.show()
        self.retry.show()
        if self.navigation_mode == 'sidebar': self.feedback.show()
        self._failed_key = key
        self._sync_selection()
        self.page_failed.emit(key, type(exc).__name__)

    def select(self, key):
        spec = next((s for s in self.specs if s.key == key), None)
        if spec is None:
            raise KeyError(key)
        if self._changing:
            return False
        if self.current_key == key:
            self._sync_selection()
            return True
        self._changing = True
        try:
            current = self._pages.get(self.current_key)
            if current is not None and current.may_leave() is not True:
                self._sync_selection()
                self.leave_blocked.emit(self.current_key)
                return False
            page = self._pages.get(key)
            if page is None:
                page = spec.create()
                if (not isinstance(page, Page) or not isinstance(page.widget, QWidget)
                        or isinstance(page.widget, QMainWindow) or not callable(page.may_leave)
                        or any(page.widget is old.widget for old in self._pages.values())):
                    raise TypeError('A module must provide its own page widget')
                self.stack.addWidget(page.widget)
                self._pages[key] = page
            self.stack.setCurrentWidget(page.widget)
            self.current_key = key
            self.error.hide()
            self.retry.hide()
            if self.navigation_mode == 'sidebar': self.feedback.hide()
            self._failed_key = None
            self._sync_selection()
            self.current_changed.emit(key)
            return True
        except Exception as exc:
            self._fail(key, exc)
            return False
        finally:
            self._changing = False

    def page(self, key):
        """Return an already-created page; inspection never starts a module."""
        return self._pages.get(key)
