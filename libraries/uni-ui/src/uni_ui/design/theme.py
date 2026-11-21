"""Shared, existing light tokens; state meanings are not inferred here."""
from pathlib import Path
from types import MappingProxyType

COLORS = dict(canvas='#F8FAFC', surface='#FFFFFF', auxiliary='#F1F5F9', text='#182230',
    helper='#475467', line='#CBD5E1', control='#718096', blue='#155EEF', selected='#E8F0FF',
    success='#087443', success_bg='#DDF7E9', info='#175CD3', info_bg='#EFF8FF',
    warning='#9A5700', warning_bg='#FFF0C2', danger='#B42318', danger_bg='#FEE4E2',
    waiting='#344054', waiting_bg='#F2F4F7', cancelled='#475467', cancelled_bg='#EAECF0')

COLORS=MappingProxyType(COLORS)

def base_stylesheet():
    tick=(Path(__file__).resolve().parent/'resources/legacy/check.svg').as_posix()
    arrow=(Path(__file__).resolve().parent/'resources/legacy/chevron.svg').as_posix()
    return f'''
    QWidget {{font-family:"Malgun Gothic";font-size:18px;color:#182230;}}
    QWidget#surface {{background:#F8FAFC;}}
    QFrame#sidebar {{background:#F1F5F9;border-right:1px solid #CBD5E1;}}
    QFrame#panel,QFrame#formGroup {{background:white;border:1px solid #CBD5E1;border-radius:8px;}}
    QWidget#scrollContent {{background:transparent;}}
    QLabel {{background:transparent;border:none;}}
    QLabel[role="title"] {{font-size:28px;font-weight:700;}}
    QLabel[role="hero"] {{font-size:36px;font-weight:700;}}
    QLabel[role="section"] {{font-size:22px;font-weight:700;}}
    QLabel[role="muted"],QLabel[role="eyebrow"] {{font-size:16px;color:#475467;}}
    QLabel[role="warning"] {{background:#FFF0C2;color:#9A5700;border:1px solid #B77716;padding:12px;border-radius:6px;}}
    QLabel#summaryValue {{font-size:32px;font-weight:700;}}
    QPushButton {{font-size:18px;background:white;color:#182230;border:1px solid #718096;
        border-radius:6px;padding:9px 16px;min-height:28px;}}
    QPushButton:hover {{background:#F1F5F9;border-color:#475467;}}
    QPushButton:pressed {{background:#DCE6F5;}}
    QPushButton:focus {{border:2px solid #155EEF;}}
    QPushButton[role="primary"] {{background:#155EEF;border-color:#155EEF;color:white;font-weight:700;}}
    QPushButton[role="primary"]:hover {{background:#0047CB;}}
    QPushButton[danger="true"] {{background:#FEE4E2;border-color:#B42318;color:#B42318;}}
    QPushButton:disabled {{background:#EAECF0;border-color:#98A2B3;color:#475467;}}
    QPushButton[role="navigation"] {{text-align:left;background:transparent;border:1px solid transparent;padding:12px;color:#344054;}}
    QPushButton[role="navigation"]:hover {{background:#E2E8F0;border-color:#98A2B3;}}
    QPushButton[role="navigation"]:checked {{background:#E8F0FF;border:1px solid #155EEF;border-left:4px solid #155EEF;color:#155EEF;font-weight:700;}}
    QPushButton[role="navigation"]:disabled {{background:transparent;color:#475467;}}
    QPushButton#help {{padding:0;min-height:0;min-width:0;max-width:48px;font-weight:700;border-radius:6px;}}
    QPushButton#closeDialog {{padding:0;min-height:0;font-size:25px;}}
    QLineEdit,QPlainTextEdit,QComboBox,QDateEdit {{background:white;border:1px solid #718096;border-radius:6px;padding:10px;
        selection-background-color:#155EEF;selection-color:white;font-size:18px;}}
    QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QDateEdit:focus {{border:2px solid #155EEF;background:white;}}
    QLineEdit[readOnly="true"],QPlainTextEdit[readOnly="true"] {{background:#F1F5F9;border:1px solid #CBD5E1;}}
    QLineEdit[invalid="true"] {{background:#FEE4E2;border:2px solid #B42318;}}
    QDateEdit QLineEdit {{padding:0;border:none;background:transparent;}}
    QComboBox::drop-down,QDateEdit::drop-down {{border:none;width:30px;}}
    QComboBox::down-arrow,QDateEdit::down-arrow {{image:url("{arrow}");width:14px;height:14px;}}
    QComboBox QAbstractItemView {{background:white;color:#182230;selection-background-color:#E8F0FF;selection-color:#182230;border:1px solid #718096;}}
    QCheckBox {{spacing:12px;padding:8px 0;}}
    QCheckBox::indicator {{width:24px;height:24px;border:2px solid #718096;border-radius:4px;background:white;}}
    QCheckBox::indicator:checked {{background:#155EEF;border-color:#155EEF;image:url("{tick}");}}
    QCheckBox:focus {{outline:2px solid #155EEF;}}
    QTableWidget,QListWidget {{font-size:18px;background:white;border:1px solid #CBD5E1;outline:none;
        selection-background-color:#E8F0FF;selection-color:#182230;}}
    QHeaderView::section {{background:#F1F5F9;color:#344054;font-size:17px;font-weight:700;padding:12px;
        border:none;border-right:1px solid #CBD5E1;border-bottom:2px solid #98A2B3;}}
    QTableWidget::item {{padding:12px;border-bottom:1px solid #CBD5E1;}}
    QListWidget::item {{padding:12px;border-bottom:1px solid #CBD5E1;}}
    QListWidget::item:selected {{background:#E8F0FF;border-left:3px solid #155EEF;}}
    QScrollArea {{border:none;background:transparent;}}
    QScrollBar:vertical {{width:16px;background:#F1F5F9;}}
    QScrollBar:horizontal {{height:16px;background:#F1F5F9;}}
    QScrollBar::handle:vertical,QScrollBar::handle:horizontal {{background:#8795A8;border-radius:6px;min-height:36px;min-width:36px;}}
    QScrollBar::add-line,QScrollBar::sub-line {{width:0;height:0;}}
    QScrollBar::add-page,QScrollBar::sub-page {{background:transparent;}}
    QTabWidget::pane {{border:none;background:transparent;}}
    QTabBar::tab {{font-size:18px;background:#F1F5F9;color:#344054;padding:13px 20px;border:1px solid #CBD5E1;border-bottom:3px solid #CBD5E1;}}
    QTabBar::tab:selected {{background:white;color:#155EEF;border-bottom:3px solid #155EEF;font-weight:700;}}
    QTabBar::tab:hover {{background:#E8F0FF;}}
    QTabBar::tab:disabled {{color:#475467;background:#EAECF0;}}
    QDialog {{background:white;border:2px solid #718096;border-radius:8px;}}
    QToolTip {{background:#182230;color:white;border:1px solid #475467;padding:12px;font-size:18px;}}
    '''

GRID=dict(small=4,basic=8,regular=16,section=24,outer=32,control=48,table_row=80,header=64)

GRID=MappingProxyType(GRID)

def grid_stylesheet():
    return (base_stylesheet()
        .replace('padding:9px 16px','padding:8px 16px')
        .replace('padding:10px','padding:8px 16px')
        .replace('padding:12px','padding:16px')
        .replace('padding:13px 20px','padding:12px 16px')
        .replace('spacing:12px','spacing:8px')
        .replace('min-height:28px','min-height:30px')
        + '\nQTabBar::tab {min-height:24px;}\nQPushButton[role="navigation"] {padding:12px 16px;}\n')

from .assets import PREFIX
def stylesheet():
    style=grid_stylesheet().replace('font-family:"Malgun Gothic"','font-family:"Pretendard"')
    style=style.replace('font-weight:700','font-weight:600')
    old_assets=(Path(__file__).resolve().parent/'resources/legacy').as_posix()
    style=style.replace(old_assets+'/check.svg',PREFIX+'rendered/check.svg').replace(old_assets+'/chevron.svg',PREFIX+'rendered/chevron-down.svg')
    return style+'''
QLabel[role="title"] {font-size:28px;font-weight:700;}
QPushButton#help {min-width:120px;max-width:120px;}
QLineEdit:disabled,QPlainTextEdit:disabled,QComboBox:disabled,QDateEdit:disabled {background:#EAECF0;color:#475467;border-color:#98A2B3;}
QCheckBox:disabled,QRadioButton:disabled {color:#475467;}
QRadioButton {spacing:8px;padding:8px 0;}
QRadioButton::indicator {width:20px;height:20px;border:2px solid #718096;border-radius:12px;background:white;}
QRadioButton::indicator:checked {width:12px;height:12px;border:6px solid #155EEF;border-radius:12px;background:white;}
QToolButton {font-size:18px;background:white;color:#182230;border:1px solid #718096;border-radius:6px;padding:8px 16px;min-height:30px;}
QToolButton:hover {background:#F1F5F9;border-color:#475467;}
QToolButton:focus {border:2px solid #155EEF;}
QToolButton:disabled {background:#EAECF0;border-color:#98A2B3;color:#475467;}
QWidget[uniDesignScrollContent="true"] {background:transparent;}
'''
