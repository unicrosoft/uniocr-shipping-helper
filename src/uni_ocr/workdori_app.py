"""업무돌이 is a menu board; dependencies and lifecycle belong to composition."""
import _uni_ui_library
from uni_ui.pages import PageMenu, Page, PageSpec
from uni_ui.window import ModuleWindow
from uni_ui.workspace import THEMES
from uni_ui.design import apply_design, label
from uni_ui.design.workspace import DesignHome
from PySide6.QtCore import Signal, QSignalBlocker, Qt
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QFrame, QApplication


class WorkdoriWindow(ModuleWindow):
    product_name = '업무돌이'
    theme_changed = Signal(object)

    def __init__(self, pages):
        super().__init__()
        pages = tuple(pages)
        self.setObjectName('workspaceShell')
        from workdori_branding import workdori_icon
        self.product_icon=workdori_icon()
        self.setWindowIcon(self.product_icon)
        self.setWindowTitle(self.product_name)
        self.resize(1280, 840)
        self.setMinimumSize(640, 480)
        self.theme_gate = lambda: True
        self.workspace_theme = THEMES['dark']
        self.home = DesignHome(pages)
        self.menu = PageMenu((PageSpec('home', '홈', lambda: Page(self.home)), *pages), self, navigation_mode='sidebar')
        self.menu.sidebar_layout.insertWidget(0, label('업무돌이', 'title'))
        self.theme_choice = QComboBox(); self.theme_choice.addItem('다크', 'dark'); self.theme_choice.addItem('라이트', 'light')
        self.theme_choice.setMinimumHeight(48)
        self.theme_choice.setObjectName('workspaceThemeChoice')
        self.theme_choice.setAccessibleName('기존 업무 화면 테마')
        self.theme_choice.setToolTip('기존 업무 화면에 적용합니다. 홈·공통 메뉴는 승인된 고가시성 라이트를 유지합니다.')
        self.menu.sidebar_layout.addWidget(label('기존 업무 화면 테마', 'muted'))
        self.menu.sidebar_layout.addWidget(self.theme_choice)
        self.menu.compact_menu.addSeparator()
        theme_menu=self.menu.compact_menu.addMenu('기존 업무 화면 테마')
        from uni_ui.design import apply_design
        apply_design(theme_menu)
        self.compact_theme_actions={}
        for title,name in (('다크','dark'),('라이트','light')):
            action=theme_menu.addAction(title);action.setCheckable(True)
            action.triggered.connect(lambda checked=False,value=name:self.theme_choice.setCurrentIndex(self.theme_choice.findData(value)))
            self.compact_theme_actions[name]=action
        central = QWidget(); outer = QVBoxLayout(central); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        outer.addWidget(self.menu, 1)
        self.footer = QFrame(); self.footer.setObjectName('workspaceFooter')
        row = QHBoxLayout(self.footer); row.setContentsMargins(24, 8, 24, 8); row.setSpacing(16)
        self.state = label('준비', 'muted'); row.addWidget(self.state, 1)
        self.version = label('로컬 작업 공간', 'muted'); row.addWidget(self.version)
        self.version.setWordWrap(False)
        from PySide6.QtWidgets import QSizePolicy
        self.state.setWordWrap(False)
        self.state.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        outer.addWidget(self.footer); self.setCentralWidget(central)
        apply_design(self.footer)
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
        for name,action in self.compact_theme_actions.items():action.setChecked(name==theme.name)
        self.setPalette(theme.palette())
        # Only the shell background is styled here. Feature pages keep their
        # existing explicit themes; the new 18px controls never cascade into them.
        self.setStyleSheet('QMainWindow#workspaceShell {background:#F8FAFC;}')
        self.theme_changed.emit(theme)

    def _theme_requested(self):
        name = self.theme_choice.currentData()
        if not self.theme_gate():
            with QSignalBlocker(self.theme_choice):
                self.theme_choice.setCurrentIndex(self.theme_choice.findData(self.workspace_theme.name))
            for name,action in self.compact_theme_actions.items():action.setChecked(name==self.workspace_theme.name)
            self.state.setText('열려 있는 작업 창을 마친 뒤 테마를 변경해 주세요.')
            return
        self._apply_theme(THEMES[name])
