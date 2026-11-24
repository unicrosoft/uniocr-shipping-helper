"""Opt-in container styling; no application palette or business UI mutation."""
from PySide6.QtGui import QPalette,QColor
from .assets import load_fonts,design_font
from .theme import COLORS,stylesheet
from .dates import align_dates
from .wheel import install_focus_wheel

def apply_design(root):
    load_fonts();root.setFont(design_font());root.setProperty('uniDesignRoot',True)
    previous=root.property('_uniDesignSuffix') or '';existing=root.styleSheet()
    if previous and existing.endswith(previous):existing=existing[:-len(previous)]
    suffix='\n'+stylesheet()+'\nQWidget[uniDesignRoot="true"] {background:#F8FAFC;}'
    root.setStyleSheet(existing+suffix);root.setProperty('_uniDesignSuffix',suffix)
    palette=root.palette()
    for role,key in ((QPalette.ColorRole.Window,'canvas'),(QPalette.ColorRole.Base,'surface'),(QPalette.ColorRole.Text,'text'),(QPalette.ColorRole.WindowText,'text'),(QPalette.ColorRole.ButtonText,'text')):
        palette.setColor(role,QColor(COLORS[key]))
    root.setPalette(palette);align_dates(root);install_focus_wheel(root);return root
