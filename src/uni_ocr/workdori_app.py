"""업무돌이 is a menu board; dependencies and lifecycle belong to composition."""
import _uni_ui_library
from uni_ui.pages import PageMenu
from uni_ui.window import ModuleWindow
from uni_ui.theme import DEFAULT_THEME, controls_style


class WorkdoriWindow(ModuleWindow):
    product_name = '업무돌이'

    def __init__(self, pages):
        super().__init__()
        self.setWindowTitle(self.product_name)
        self.resize(1280, 840)
        self.setMinimumSize(640, 480)
        self.setStyleSheet(controls_style(DEFAULT_THEME))
        self.menu = PageMenu(pages, self)
        self.setCentralWidget(self.menu)
