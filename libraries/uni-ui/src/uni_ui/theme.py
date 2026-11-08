"""Shared design properties. No database, settings writes or application imports."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Theme:
    font_family: str = 'Malgun Gothic'
    surface: str = 'white'
    background: str = '#f7f9fc'
    control_text: str = '#41444a'
    control_border: str = '#e6e6e9'
    hover: str = '#f4f3f7'
    selected: str = '#f1f2f3'
    selected_text: str = '#34373c'
    selected_border: str = '#e0e2e5'
    disabled_text: str = '#a2a2a8'
    disabled_surface: str = '#f8f8f9'
    input_border: str = '#e4e4e8'
    input_text: str = '#33363b'
    editor_surface: str = '#fafafb'
    editor_border: str = '#ebebee'
    radius: int = 7

    def __post_init__(self):
        # Theme values are internal properties, not arbitrary QSS input.
        if not re.fullmatch(r'[\w -]{1,80}', self.font_family):
            raise ValueError('Invalid font family')
        for name in self.__dataclass_fields__:
            if name in ('font_family', 'radius'):
                continue
            if not re.fullmatch(r'(?:white|#[0-9a-fA-F]{6})', getattr(self, name)):
                raise ValueError('Invalid theme color: ' + name)
        if type(self.radius) is not int or not 0 <= self.radius <= 32:
            raise ValueError('Invalid control radius')


DEFAULT_THEME = Theme()


def controls_style(theme=None):
    """Compact shared controls. Feature-specific selectors stay with each module."""
    theme = DEFAULT_THEME if theme is None else theme
    return f'''
QPushButton {{background:{theme.surface}; border:1px solid {theme.control_border}; border-radius:{theme.radius}px; padding:4px 8px; color:{theme.control_text};}}
QPushButton:hover {{background:{theme.hover};}}
QPushButton:checked {{background:{theme.selected}; color:{theme.selected_text}; border-color:{theme.selected_border};}}
QPushButton:disabled {{color:{theme.disabled_text}; background:{theme.disabled_surface};}}
QLineEdit, QComboBox, QDateEdit {{background:{theme.surface}; border:1px solid {theme.input_border}; border-radius:{theme.radius+1}px; padding:5px; color:{theme.input_text};}}
QPlainTextEdit {{background:{theme.editor_surface}; border:1px solid {theme.editor_border}; border-radius:{theme.radius}px; padding:6px;}}
QToolButton {{border:1px solid {theme.control_border}; border-radius:{theme.radius}px; padding:4px 8px; color:{theme.control_text}; background:{theme.surface};}}
'''


def ocr_window_style(theme=None):
    """Existing OCR chrome; page-specific content is deliberately not styled here."""
    theme = DEFAULT_THEME if theme is None else theme
    return (f'QMainWindow {{background:{theme.background};}} QPushButton {{padding:5px 8px;}} '
            f'QSpinBox {{padding:4px;}} QLabel {{font-family:"{theme.font_family}";}} '
            'QFrame#toolGroup {background:white; border:1px solid #dce3ed; border-radius:5px;} '
            'QLabel#toolGroupTitle {color:#526176; font-weight:600;}')
