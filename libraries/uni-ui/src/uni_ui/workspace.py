"""Opt-in workspace colors and home page. No storage or module dependencies."""
from dataclasses import dataclass, replace
from PySide6.QtGui import QColor, QPalette
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QPushButton, QScrollArea
from .theme import DEFAULT_THEME, controls_style
from .widgets import plain_label


@dataclass(frozen=True)
class WorkspaceTheme:
    name: str
    background: str
    bar: str
    surface: str
    text: str
    muted: str
    border: str
    accent: str = '#699BF7'

    @property
    def selection(self):
        return '#253750' if self.name=='dark' else '#E7EFFF'

    @property
    def accent_text(self):
        return self.text if self.name=='dark' else '#366AC5'

    @property
    def controls(self):
        return replace(DEFAULT_THEME, background=self.background, surface=self.surface,
            control_text=self.text, input_text=self.text, control_border=self.border,
            input_border=self.border, editor_surface=self.surface, editor_border=self.border,
            selected=self.selection, selected_text=self.text, selected_border=self.accent,
            hover=self.bar, disabled_text=self.muted, disabled_surface=self.bar)

    def palette(self):
        palette = QPalette()
        for role, value in ((QPalette.ColorRole.Window, self.background),
                            (QPalette.ColorRole.WindowText, self.text),
                            (QPalette.ColorRole.Base, self.surface),
                            (QPalette.ColorRole.AlternateBase, self.bar),
                            (QPalette.ColorRole.Text, self.text),
                            (QPalette.ColorRole.Button, self.surface),
                            (QPalette.ColorRole.ButtonText, self.text),
                            (QPalette.ColorRole.Highlight, self.accent),
                            (QPalette.ColorRole.HighlightedText, '#10244B'),
                            (QPalette.ColorRole.ToolTipBase, self.surface),
                            (QPalette.ColorRole.ToolTipText, self.text)):
            palette.setColor(role, QColor(value))
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
            palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(self.muted))
        return palette

    def content_style(self):
        """Opt-in module/dialog density; standalone defaults remain independent."""
        return f'''
QWidget {{font-family:"{self.controls.font_family}";font-size:14px;}}
QPushButton,QToolButton {{font-size:13px;padding:7px 12px;border-radius:6px;}}
QLineEdit,QDateEdit,QTimeEdit,QSpinBox,QDoubleSpinBox,QComboBox,QKeySequenceEdit {{font-size:14px;background:{self.surface};color:{self.text};border:1px solid {self.border};border-radius:6px;padding:6px 10px;selection-background-color:{self.accent};selection-color:#10244B;}}
QPushButton#workspacePrimary,QToolButton#workspacePrimary,QPushButton#primaryAction,QToolButton#primaryAction,QPushButton#workspaceOpen,QPushButton#journalPrimary {{background:{self.accent};color:#10244B;border:1px solid {self.accent};font-weight:600;}}
QPushButton#workspacePrimary:disabled,QPushButton#primaryAction:disabled,QPushButton#workspaceOpen:disabled,QPushButton#journalPrimary:disabled {{background:{self.bar};color:{self.muted};border-color:{self.border};}}
QPlainTextEdit,QTextEdit {{font-size:15px;background:{self.surface};color:{self.text};border:1px solid {self.border};border-radius:8px;padding:12px;selection-background-color:{self.accent};selection-color:#10244B;}}
QListWidget,QListView,QTreeView {{background:{self.background};color:{self.text};border:0;outline:0;}}
QTabWidget::pane {{border:0;}}
QTabBar::tab {{font-size:13px;padding:9px 16px;border:0;border-radius:6px;background:{self.bar};color:{self.muted};}}
QTabBar::tab:selected {{background:{self.selection};color:{self.accent_text};}}
QTableView {{font-size:14px;background:{self.surface};alternate-background-color:{self.bar};color:{self.text};gridline-color:{self.border};}}
QHeaderView::section {{background:{self.bar};color:{self.text};padding:6px;border:0;}}
QGroupBox {{border:1px solid {self.border};border-radius:7px;margin-top:12px;padding-top:10px;}}
QGroupBox::title {{subcontrol-origin:margin;left:10px;color:{self.muted};}}
QMenu,QComboBox QAbstractItemView {{background:{self.surface};color:{self.text};selection-background-color:{self.selection};selection-color:{self.text};}}
QCheckBox,QRadioButton {{color:{self.text};spacing:7px;}}
QCheckBox:disabled,QRadioButton:disabled {{color:{self.muted};}}
QCheckBox::indicator {{width:18px;height:18px;}}
QScrollBar:vertical {{width:10px;background:{self.background};margin:2px;}}
QScrollBar::handle:vertical {{background:{self.border};min-height:24px;border-radius:4px;}}
QScrollBar:horizontal {{height:10px;background:{self.background};margin:2px;}}
QScrollBar::handle:horizontal {{background:{self.border};min-width:24px;border-radius:4px;}}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {{width:0;}}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical,QScrollBar::add-page:horizontal,QScrollBar::sub-page:horizontal {{background:transparent;}}
QToolTip {{background:{self.surface};color:{self.text};border:1px solid {self.border};}}
'''

    def dialog_style(self):
        return controls_style(self.controls)+self.content_style()+f'''
QDialog,QMessageBox,QWidget#ownedDialogForm {{background:{self.background};color:{self.text};}}
QLabel {{color:{self.text};background:transparent;}}
QCalendarWidget QWidget {{background:{self.surface};color:{self.text};}}
QDialog#shipmentEditor,QWidget#editorForm,QScrollArea#editorScroll {{background:{self.background};color:{self.text};}}
QLabel#editorHeading {{font-size:14px;font-weight:600;color:{self.text};}}
QLabel#editorCaption {{font-size:12px;color:{self.muted};}}
QLabel#unspecifiedInput {{color:{self.muted};background:{self.surface};border:1px solid {self.border};border-radius:6px;}}
QFrame#editorSection {{border:0;border-bottom:1px solid {self.border};}}
'''

    def style(self):
        return controls_style(self.controls) + self.content_style() + f'''
QMainWindow, QWidget#workspaceHome {{background:{self.background};color:{self.text};}}
QFrame#workspaceFooter, QWidget#workspaceTabStrip {{background:{self.bar};color:{self.text};}}
QFrame#workspaceFooter {{border-top:1px solid {self.border};}}
QLabel {{color:{self.text};background:transparent;}}
QLabel#workspaceMuted {{color:{self.muted};font-size:12px;}}
QLabel#workspaceBrand {{font-size:16px;font-weight:700;padding:6px 4px;}}
QLabel#workspaceHero {{font-size:25px;font-weight:700;}}
QLabel#workspaceHeading {{font-size:20px;font-weight:700;}}
QComboBox#workspaceThemeChoice {{font-size:13px;}}
QTabBar#workspaceModuleTabs::tab {{background:{self.bar};color:{self.muted};border:0;border-top:2px solid transparent;padding:12px 14px;border-top-left-radius:6px;border-top-right-radius:6px;}}
QTabBar#workspaceModuleTabs::tab:selected {{background:{self.background};color:{self.accent_text};border-top-color:{self.accent};}}
QTabBar::tab:hover:!selected {{background:{self.surface};}}
QFrame#workspaceHomeCard {{background:{self.surface};border:1px solid {self.border};border-radius:8px;}}
QPushButton#workspaceOpen {{background:{self.accent};color:#10244B;border-color:{self.accent};padding:8px 14px;}}
QComboBox QAbstractItemView, QMenu {{background:{self.surface};color:{self.text};selection-background-color:{self.accent};selection-color:#10244B;}}
QTableView {{background:{self.surface};alternate-background-color:{self.bar};color:{self.text};gridline-color:{self.border};}}
QHeaderView::section {{background:{self.bar};color:{self.text};padding:5px;border:0;}}
QScrollArea {{border:0;}}
QToolTip {{background:{self.surface};color:{self.text};border:1px solid {self.border};}}
'''


DARK = WorkspaceTheme('dark', '#171B23', '#222733', '#303846', '#F1F3F8', '#A9B3C5', '#3D4759')
LIGHT = WorkspaceTheme('light', '#F3F5F9', '#E8ECF3', '#FFFFFF', '#202735', '#5C687C', '#D6DDE8')
THEMES = {'dark': DARK, 'light': LIGHT}


class WorkspaceHome(QWidget):
    requested = Signal(str)

    def __init__(self, specs, parent=None):
        super().__init__(parent)
        self.setObjectName('workspaceHome')
        content = QWidget(); content.setObjectName('workspaceHome')
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 18, 24, 12)
        layout.setSpacing(14)
        layout.addWidget(plain_label('필요한 도구를 한 창에서.', 'workspaceHero'))
        layout.addWidget(plain_label('탭을 바꿔도 열어 둔 문서와 입력은 그대로 남습니다.', 'workspaceMuted'))
        cards = QWidget(); self.grid = QGridLayout(cards); self.grid.setContentsMargins(0, 8, 0, 8); self.grid.setSpacing(16)
        self.cards = []; self.columns = 0
        for spec in specs:
            card = QFrame(); card.setObjectName('workspaceHomeCard')
            row = QVBoxLayout(card); row.setContentsMargins(18, 18, 18, 18); row.setSpacing(14)
            row.addWidget(plain_label(spec.title, 'workspaceHeading'))
            control = QPushButton('작업 공간 열기  →'); control.setObjectName('workspaceOpen')
            control.clicked.connect(lambda checked=False, key=spec.key: self.requested.emit(key))
            row.addWidget(control, 0, Qt.AlignmentFlag.AlignLeft)
            self.cards.append(card)
            self.grid.addWidget(card, len(self.cards)-1, 0)
        layout.addWidget(cards)
        layout.addWidget(plain_label('하나의 모듈, 하나의 탭 · 작업 상태는 각 모듈에서 유지합니다.', 'workspaceMuted'))
        layout.addStretch()
        layout.addWidget(plain_label('로컬 작업 공간 · 원본 문서를 외부로 전송하지 않습니다.', 'workspaceMuted'))
        area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.Shape.NoFrame); area.setWidget(content)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(area)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        columns = 2 if self.width() >= 850 else 1
        if columns != self.columns:
            self.columns = columns
            for i, card in enumerate(self.cards):
                self.grid.removeWidget(card); self.grid.addWidget(card, i//columns, i%columns)
            self.grid.setColumnStretch(0, 1); self.grid.setColumnStretch(1, int(columns == 2))
