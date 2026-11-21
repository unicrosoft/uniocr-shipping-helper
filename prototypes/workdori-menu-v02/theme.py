"""Prototype-local palette. Never applied to the product or saved preferences."""
PALETTES = {
    'dark': dict(bg='#171B23', nav='#1F2530', surface='#222A36', field='#303846', text='#F1F3F8', muted='#B2BDCF', border='#414D60', blue='#699BF7', selected='#283F64', yellow='#FFF3C4', warning='#4D4329', complete='#343B47'),
    'light': dict(bg='#F3F5F9', nav='#E9EEF6', surface='#FFFFFF', field='#F5F7FB', text='#202735', muted='#526079', border='#CCD5E3', blue='#3569CC', selected='#E6EEFF', yellow='#FFF3C4', warning='#FFF3C4', complete='#E7E9EE'),
}


def stylesheet(theme):
    p=PALETTES[theme]
    return f'''
    QWidget {{ font-family: "Malgun Gothic"; font-size: 16px; color: {p['text']}; }}
    QWidget#surface {{ background: {p['bg']}; }}
    QWidget#scrollContent {{ background: {p['surface']}; }}
    QFrame#sidebar {{ background: {p['nav']}; border-right: 1px solid {p['border']}; }}
    QFrame#panel {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 9px; }}
    QLabel {{ background: transparent; }}
    QLabel[role="title"] {{ font-size: 28px; font-weight: 600; }}
    QLabel[role="hero"] {{ font-size: 36px; font-weight: 600; }}
    QLabel[role="section"] {{ font-size: 20px; font-weight: 600; }}
    QLabel[role="muted"] {{ color: {p['muted']}; font-size: 14px; }}
    QLabel[role="accent"] {{ color: {p['blue']}; font-weight: 600; }}
    QLabel[role="warning"] {{ background: {p['warning']}; color: {('#FFE7A0' if theme=='dark' else '#594500')}; padding: 12px; border-radius: 6px; }}
    QPushButton {{ background: {p['field']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 7px 14px; min-height: 22px; }}
    QPushButton:hover {{ border-color: {p['blue']}; }}
    QPushButton:focus {{ border: 2px solid {p['blue']}; }}
    QPushButton:checked {{ background: {p['selected']}; border-color: {p['blue']}; color: {p['text']}; }}
    QPushButton[role="primary"] {{ background: {p['blue']}; color: {('#10203B' if theme=='dark' else '#FFFFFF')}; border: 1px solid {p['blue']}; font-weight: 600; }}
    QPushButton[role="navigation"] {{ text-align: left; min-height: 40px; border: none; background: transparent; padding: 11px 19px; }}
    QPushButton[role="navigation"]:checked {{ background: {p['selected']}; color: {p['blue']}; border-left: 3px solid {p['blue']}; }}
    QPushButton:disabled {{ color: {p['muted']}; background: {p['field']}; border-color: {p['border']}; }}
    QLineEdit,QTextEdit,QPlainTextEdit,QComboBox,QDateEdit,QSpinBox {{ background: {p['field']}; border: 1px solid {p['border']}; border-radius: 5px; padding: 9px; selection-background-color: {p['selected']}; selection-color: {p['text']}; }}
    QLineEdit:focus,QPlainTextEdit:focus {{ border: 1px solid {p['blue']}; }}
    QCheckBox {{ spacing: 10px; padding: 5px 0; }}
    QCheckBox::indicator {{ width: 23px; height: 23px; }}
    QRadioButton {{ spacing: 9px; padding: 5px 0; }}
    QTableWidget,QListWidget {{ background: {p['surface']}; alternate-background-color: {p['field']}; border: none; gridline-color: {p['border']}; selection-background-color: {p['selected']}; selection-color: {p['text']}; }}
    QTableWidget::item {{ padding: 9px; border-bottom: 1px solid {p['border']}; }}
    QTableWidget::item:selected {{ border-left: 3px solid {p['blue']}; }}
    QHeaderView::section {{ background: {p['field']}; color: {p['muted']}; padding: 9px 9px; border: none; border-bottom: 1px solid {p['border']}; font-weight: 600; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: {p['bg']}; width: 12px; }}
    QScrollBar::handle:vertical {{ background: {p['border']}; min-height: 35px; border-radius: 5px; }}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{ height: 0; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ color: {p['muted']}; background: transparent; padding: 10px 16px; border-bottom: 3px solid transparent; }}
    QTabBar::tab:selected {{ color: {p['text']}; border-bottom-color: {p['blue']}; }}
    QDialog {{ background: {p['surface']}; }}
    QCalendarWidget QWidget {{ background: {p['surface']}; color: {p['text']}; }}
    QCalendarWidget QToolButton {{ background: {p['field']}; color: {p['text']}; }}
    '''
