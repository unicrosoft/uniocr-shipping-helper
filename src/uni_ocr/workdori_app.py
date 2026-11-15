"""업무돌이 is a menu board; dependencies and lifecycle belong to composition."""
import _uni_ui_library
from uni_ui.pages import PageMenu, Page, PageSpec
from uni_ui.window import ModuleWindow
from uni_ui.workspace import WorkspaceHome, THEMES
from uni_ui.widgets import plain_label
from PySide6.QtCore import Signal, QSignalBlocker, Qt
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QFrame, QApplication


class WorkdoriWindow(ModuleWindow):
    product_name = '업무돌이'
    theme_changed = Signal(object)

    def __init__(self, pages):
        super().__init__()
        from workdori_branding import workdori_icon
        self.product_icon=workdori_icon()
        self.setWindowIcon(self.product_icon)
        self.setWindowTitle(self.product_name)
        self.resize(1280, 840)
        self.setMinimumSize(640, 480)
        self.theme_gate = lambda: True
        self.workspace_theme = THEMES['dark']
        self.home = WorkspaceHome(pages)
        self.menu = PageMenu((PageSpec('home', '홈', lambda: Page(self.home)), *pages), self, navigation_mode='tabs')
        self.menu.navigation.setObjectName('workspaceModuleTabs')
        self.menu.tab_layout.insertWidget(0, plain_label('업무돌이', 'workspaceBrand'))
        self.menu.tab_layout.addStretch()
        self.theme_choice = QComboBox(); self.theme_choice.addItem('다크', 'dark'); self.theme_choice.addItem('라이트', 'light')
        self.theme_choice.setObjectName('workspaceThemeChoice')
        self.theme_choice.setAccessibleName('작업 공간 테마'); self.theme_choice.setFixedWidth(104)
        self.theme_choice.setToolTip('현재 실행 중인 작업 공간에 적용합니다.')
        self.menu.tab_layout.addWidget(self.theme_choice)
        central = QWidget(); outer = QVBoxLayout(central); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        outer.addWidget(self.menu, 1)
        self.footer = QFrame(); self.footer.setObjectName('workspaceFooter')
        row = QHBoxLayout(self.footer); row.setContentsMargins(12, 5, 12, 5)
        self.state = plain_label('준비', 'workspaceMuted'); row.addWidget(self.state, 1)
        self.version = plain_label('로컬 작업 공간', 'workspaceMuted'); row.addWidget(self.version)
        self.version.setWordWrap(False)
        from PySide6.QtWidgets import QSizePolicy
        self.state.setWordWrap(False)
        self.state.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        outer.addWidget(self.footer); self.setCentralWidget(central)
        self.menu.current_changed.connect(self._selected)
        self.menu.leave_blocked.connect(lambda _: self.state.setText('열려 있는 작업 창을 먼저 확인해 주세요. 입력은 유지됩니다.'))
        self.home.requested.connect(self.menu.select)
        self.theme_choice.currentIndexChanged.connect(self._theme_requested)
        self.shortcuts = []
        for i, spec in enumerate(self.menu.specs):
            shortcut = QShortcut(QKeySequence(f'Ctrl+{i+1}'), self)
            shortcut.activated.connect(lambda key=spec.key: self.menu.select(key) if QApplication.activeModalWidget() is None else None)
            self.shortcuts.append(shortcut)
        self._apply_theme(self.workspace_theme)
        from uni_ui.presentation import WorkspacePresentation
        self.presentation=WorkspacePresentation(self)

    def fit_workspace(self):
        self.setMinimumSize(640, 480)
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.resize(max(640, min(1280, area.width()-40)), max(480, min(840, area.height()-60)))

    def _selected(self, key):
        spec = next(s for s in self.menu.specs if s.key == key)
        self.state.setText(spec.title + ' · 로컬 작업')

    def _apply_theme(self, theme):
        self.workspace_theme = theme
        self.setPalette(theme.palette())
        self.setStyleSheet(theme.style())
        self.theme_changed.emit(theme)

    def _theme_requested(self):
        name = self.theme_choice.currentData()
        if not self.theme_gate():
            with QSignalBlocker(self.theme_choice):
                self.theme_choice.setCurrentIndex(self.theme_choice.findData(self.workspace_theme.name))
            self.state.setText('열려 있는 작업 창을 마친 뒤 테마를 변경해 주세요.')
            return
        self._apply_theme(THEMES[name])
