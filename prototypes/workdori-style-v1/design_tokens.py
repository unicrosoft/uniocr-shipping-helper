"""Local visual tokens; no product configuration or business-state logic."""
from pathlib import Path

TOKENS={
    'canvas':'#191B21','sidebar':'#1D1F26','surface':'#20232B','raised':'#272B35',
    'input':'#242832','border':'#353B48','divider':'#2D333F',
    'text':'#ECEFF5','muted':'#A5ADBD','subtle':'#8C97AA',
    'blue':'#699BF7','selected':'#293C59','hover':'#2B303B',
    'warning_bg':'#413A28','warning_text':'#F4D98F','complete_bg':'#2E323B',
    'danger':'#FFB5B5','danger_bg':'#3C282E','focus':'#90B6FF',
}
ASSETS=Path(__file__).resolve().parent/'assets'

def stylesheet():
    p=TOKENS;tick=(ASSETS/'check.svg').as_posix();arrow=(ASSETS/'chevron.svg').as_posix()
    return f'''
    QWidget {{font-family:"Malgun Gothic";font-size:16px;color:{p['text']};}}
    QMainWindow,QWidget#surface {{background:{p['canvas']};}}
    QFrame#sidebar {{background:{p['sidebar']};border-right:1px solid {p['divider']};}}
    QFrame#panel,QFrame#formGroup {{background:{p['surface']};border:1px solid {p['divider']};border-radius:9px;}}
    QWidget#scrollContent {{background:{p['surface']};}}
    QLabel {{background:transparent;border:none;}}
    QLabel[role="title"] {{font-size:28px;font-weight:700;letter-spacing:.3px;}}
    QLabel[role="hero"] {{font-size:36px;font-weight:700;}}
    QLabel[role="section"] {{font-size:18px;font-weight:600;}}
    QLabel[role="muted"],QLabel[role="eyebrow"] {{font-size:14px;color:{p['muted']};}}
    QLabel[role="accent"] {{color:{p['blue']};font-weight:600;}}
    QLabel#summaryValue {{font-size:30px;font-weight:700;}}
    QLabel[role="warning"] {{background:{p['warning_bg']};color:{p['warning_text']};border:1px solid #61583C;border-radius:7px;padding:12px;}}
    QPushButton {{background:{p['raised']};border:1px solid {p['border']};border-radius:6px;padding:7px 14px;min-height:22px;color:{p['text']};}}
    QPushButton:hover {{background:#303643;border-color:#536079;}}
    QPushButton:pressed {{background:#343F51;}}
    QPushButton:focus {{border:2px solid {p['focus']};}}
    QPushButton[role="primary"] {{background:{p['blue']};border:1px solid {p['blue']};color:#12203B;font-weight:700;}}
    QPushButton[role="primary"]:hover {{background:#85AEFA;border-color:#85AEFA;}}
    QPushButton[danger="true"] {{color:{p['danger']};background:{p['danger_bg']};border:1px solid #68454C;}}
    QPushButton[danger="true"]:hover {{background:#513039;border-color:#A66B75;}}
    QPushButton:disabled {{color:#8C97AA;background:#252A33;border-color:#363E4C;}}
    QPushButton[role="navigation"] {{background:transparent;border:none;text-align:left;padding:10px 13px;min-height:24px;color:#B5BDCC;}}
    QPushButton[role="navigation"]:hover {{background:#272C36;color:{p['text']};}}
    QPushButton[role="navigation"]:checked {{background:#2A3447;color:#E2EAFA;border-left:3px solid {p['blue']};font-weight:600;}}
    QPushButton[role="navigation"]:focus {{border:1px solid {p['focus']};}}
    QPushButton#help {{background:transparent;border:1px solid #566176;border-radius:14px;padding:0;min-height:26px;max-width:28px;color:#BCC9DE;}}
    QPushButton#closeDialog {{background:transparent;border:none;padding:0;font-size:23px;color:#A8B3C6;}}
    QPushButton#closeDialog:hover {{color:{p['text']};background:#303744;}}
    QLineEdit,QTextEdit,QPlainTextEdit,QComboBox,QDateEdit,QSpinBox {{background:{p['input']};border:1px solid {p['border']};border-radius:6px;padding:9px;selection-background-color:#355383;selection-color:#FFFFFF;}}
    QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QDateEdit:focus {{border:1px solid {p['focus']};background:#282E3A;}}
    QLineEdit[invalid="true"] {{background:#35272D;border:2px solid #EE998E;}}
    QPlainTextEdit[readOnly="true"] {{background:transparent;border:none;padding:5px;}}
    QComboBox::drop-down,QDateEdit::drop-down {{border:none;width:25px;background:transparent;}}
    QComboBox::down-arrow,QDateEdit::down-arrow {{image:url("{arrow}");width:12px;height:12px;}}
    QComboBox QAbstractItemView {{background:#272D38;border:1px solid #49556C;selection-background-color:#314663;outline:none;}}
    QCheckBox {{spacing:10px;padding:5px 0;}}
    QCheckBox::indicator {{width:19px;height:19px;background:#1E222B;border:1px solid #64738D;border-radius:4px;}}
    QCheckBox::indicator:checked {{image:url("{tick}");background:#699BF7;border:1px solid #699BF7;}}
    QCheckBox::indicator:disabled {{border-color:#626D80;background:#313947;}}
    QRadioButton {{spacing:9px;padding:5px 0;}}
    QRadioButton::indicator {{width:17px;height:17px;border:1px solid #73829B;border-radius:9px;background:#202630;}}
    QRadioButton::indicator:checked {{border:5px solid #699BF7;background:#1C273B;}}
    QTableWidget,QListWidget {{background:{p['surface']};border:none;outline:none;selection-background-color:{p['selected']};selection-color:{p['text']};}}
    QTableWidget::item {{padding:8px 12px;border-bottom:1px solid {p['divider']};}}
    QTableWidget::item:hover {{background:{p['hover']};}}
    QTableWidget::item:selected {{background:{p['selected']};border-left:3px solid {p['blue']};}}
    QHeaderView::section {{background:{p['surface']};color:#B0B9CB;font-size:14px;font-weight:600;padding:9px 12px;border:none;border-bottom:1px solid #414958;}}
    QListWidget#agenda {{background:{p['surface']};border:1px solid {p['divider']};border-radius:6px;}}
    QListWidget#agenda::item {{padding:11px 12px;border-bottom:1px solid {p['divider']};}}
    QListWidget#agenda::item:hover {{background:{p['hover']};}}
    QListWidget#agenda::item:selected {{background:{p['selected']};border-left:3px solid {p['blue']};}}
    QScrollArea {{background:transparent;border:none;}}
    QScrollBar:vertical {{background:transparent;width:10px;margin:0;}}
    QScrollBar:horizontal {{background:transparent;height:10px;margin:0;}}
    QScrollBar::handle:vertical,QScrollBar::handle:horizontal {{background:#495367;border-radius:4px;min-height:32px;min-width:32px;}}
    QScrollBar::handle:hover {{background:#69768D;}}
    QScrollBar::add-line,QScrollBar::sub-line {{width:0;height:0;}}
    QScrollBar::add-page,QScrollBar::sub-page {{background:transparent;}}
    QTabWidget::pane {{border:none;background:transparent;}}
    QTabBar::tab {{background:transparent;color:#A7B1C3;padding:10px 16px;border-bottom:2px solid transparent;}}
    QTabBar::tab:hover {{color:#ECF0F7;background:#232A35;}}
    QTabBar::tab:selected {{color:#F1F5FD;border-bottom:2px solid {p['blue']};font-weight:600;}}
    QDialog {{background:#222731;border:1px solid #536078;border-radius:12px;}}
    QToolTip {{background:#2A313E;color:#F1F4FA;border:1px solid #626F87;border-radius:5px;padding:9px;font-size:14px;}}
    QCalendarWidget QWidget {{background:#252C38;color:#F1F4FA;}}
    QCalendarWidget QToolButton {{background:#303B4C;color:#F1F4FA;padding:5px;}}
    '''
