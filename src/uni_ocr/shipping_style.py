"""Shipping-specific presentation, consuming shared design properties/controls."""
import _uni_ui_library
from dataclasses import replace
import re
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from uni_ui.theme import DEFAULT_THEME, controls_style

_FEATURE_STYLE = '''
QPushButton#workCard {text-align:left;background:#fff;border:1px solid #e4e6e9;border-radius:7px;padding:0;}
QPushButton#workCard:checked {border:2px solid #838b96;background:#f4f5f6;}
QPushButton#workCard:hover {border-color:#8c939d;}
QLabel#workCardCaption {font-size:12px;color:#686d73;background:transparent;border:0;}
QLabel#workCardValue {font-size:20px;font-weight:600;color:#25282c;background:transparent;border:0;}
QPushButton#workAction {text-align:left;border:0;background:transparent;padding:3px 0;color:#343a43;font-size:12px;}
QPushButton#workAction:hover {background:#e9edf1;}
QWidget#shippingWorkspace {background:white; color:#27292d; font-family:"Malgun Gothic"; font-size:14px;}
QFrame#dateCard, QFrame#countBadge {background:transparent; border:0;}
QLabel#countValue {font-size:13px; font-weight:600; color:#454950;}
QLabel#muted {color:#7c7f85; font-size:12px;}
QLabel#sectionTitle {font-weight:600; color:#34373c; font-size:13px;}
QLabel#detailCustomer {font-weight:700; font-size:56px; color:#25282c;}
QLabel#attention {color:#a44520; background:#fff7ec; padding:8px; border-radius:7px;}
QLabel#proofAttention {color:#503b13; background:#FFF3C4; padding:5px; border-radius:5px;}
QFrame#priorityPanel {background:#f6f6f7;border:0;border-radius:8px;}
QLabel#priorityTitle {font-size:11px;font-weight:600;color:#43484e;}
QLabel#priorityWork {color:#4a4f56;background:transparent;padding:0;font-size:12px;}
QFrame#workspaceDivider {background:#eceef0;border:0;}
QFrame#detailCard {background:white; border:0;}
QScrollArea#detailScroll {border:0; background:transparent;}
QListWidget {background:transparent; color:#27292d; border:0; padding:0; outline:0;}
QPushButton#primaryAction,QToolButton#primaryAction {background:#25282c; color:white; border-color:#25282c;}
QPushButton#quietAction {border:0;background:transparent;padding:2px;color:#7c8188;}
QPushButton#detailEdit {padding:3px 7px;color:#737980;}
QPushButton#dayArrow {border-radius:15px; padding:3px; font-size:20px; background:transparent;}
QPushButton#todayButton {border:0; background:transparent; padding:1px; color:#85868b; font-size:11px;}
QDateEdit#dayPicker {font-size:14px; font-weight:600; background:transparent; border:0; padding:0;}
QToolButton#foldTitle {border:0; background:#f7f7f8; color:#4a4c53; padding:6px 8px; font-weight:600;}
QToolButton#detailsFold {border:0;border-top:1px solid #eceef0;background:transparent;text-align:left;color:#777d84;padding:10px 0;font-weight:400;}
QToolButton#quietTool {border:0;background:transparent;color:#888e95;padding:2px 4px;}
QToolButton#taskMenu {border:0; background:transparent; color:#747981; padding:0; font-size:18px;}
QToolButton#taskMenu::menu-indicator {image:none;}
QCheckBox#taskCircle {padding:0;}
QCheckBox#taskCircle::indicator {width:18px; height:18px;}
QSplitter::handle {background:#f4f4f6; width:4px; height:4px;}'''

_INQUIRY_STYLE='''
QWidget#inquiryHeader QPushButton,QWidget#inquiryPager QPushButton,QWidget#inquiryActions QPushButton {
    padding:3px 8px;min-height:20px;}
QWidget#inquirySearchTools QLineEdit,QWidget#inquirySearchTools QComboBox {padding:3px 8px;}
'''

_WORKBENCH_STYLE='''
QFrame#shippingWorkPanel {background:white;border:0;border-radius:7px;}
QScrollArea#shippingWorkScroll {border:0;background:transparent;}
QFrame#shippingWorkPanel QLabel#shippingTaskName {font-size:15px;}
QFrame#shippingWorkPanel QLabel#muted {font-size:13px;}
QFrame#shippingWorkPanel QLabel#shippingTaskState {font-size:12px;color:#7c7f85;}
QFrame#shippingWorkPanel QLabel#shippingDeliveryState {font-size:13px;font-weight:600;}
QFrame#shippingWorkPanel QToolButton {font-size:14px;}
QToolButton#shippingDeliveryAction {background:#699BF7;color:#10244B;border:0;padding:5px 10px;border-radius:5px;}
QLabel#shippingInstructions {background:#f4f5f6;border-left:3px solid #699BF7;border-radius:5px;padding:12px;font-size:14px;}
QLabel#shippingCargo {font-size:16px;font-weight:600;}
'''


def shipping_style(theme=None):
    if theme is None:
        app=QApplication.instance()
        dark=app is not None and app.palette().color(QPalette.ColorRole.Window).lightness()<128
        theme=replace(DEFAULT_THEME,surface='#282b30',background='#202226',control_text='#edf0f4',
            control_border='#454b55',hover='#353b44',selected='#393f49',selected_text='#edf0f4',
            selected_border='#a6b8cf',disabled_text='#a2a9b2',disabled_surface='#30343b',
            input_border='#4a515b',input_text='#edf0f4',editor_surface='#282b30',editor_border='#454b55') if dark else DEFAULT_THEME
    dark=QColor(theme.surface).lightness()<128
    feature = (_FEATURE_STYLE+_WORKBENCH_STYLE+_INQUIRY_STYLE).replace('font-family:"Malgun Gothic"', 'font-family:"'+theme.font_family+'"')
    feature = feature.replace('background:white', 'background:'+theme.surface)
    colors={'#fff':theme.surface,'#e4e6e9':theme.control_border,'#838b96':theme.selected_border,
        '#f4f5f6':theme.selected,'#8c939d':theme.selected_border,'#27292d':theme.control_text,
        '#25282c':theme.control_text,'#34373c':theme.control_text,'#343a43':theme.control_text,
        '#43484e':theme.control_text,'#4a4f56':theme.control_text,'#454950':theme.control_text,
        '#686d73':'#b5bdc8' if dark else '#686d73','#7c7f85':'#b5bdc8' if dark else '#7c7f85',
        '#7c8188':'#b5bdc8' if dark else '#7c8188','#737980':'#b5bdc8' if dark else '#737980',
        '#85868b':'#b5bdc8' if dark else '#85868b','#888e95':'#b5bdc8' if dark else '#888e95',
        '#747981':'#b5bdc8' if dark else '#747981','#777d84':'#b5bdc8' if dark else '#777d84',
        '#4a4c53':theme.control_text,'#f6f6f7':theme.background,'#f7f7f8':theme.background,
        '#f4f4f6':theme.background,'#eceef0':theme.control_border,'#e9edf1':theme.hover,
        '#FFF3C4':'#5c4b22' if dark else '#FFF3C4','#503b13':'#fff4ce' if dark else '#503b13',
        '#fff7ec':'#493925' if dark else '#fff7ec','#a44520':'#ffd09c' if dark else '#a44520'}
    feature=re.sub(r'#[0-9a-fA-F]{3,6}\b',lambda match:colors.get(match.group(),match.group()),feature)
    # Keep the primary action legible against its inverted foreground in either scheme.
    feature=feature.replace('color:white; border-color:'+theme.control_text,
                            'color:'+theme.surface+'; border-color:'+theme.control_text)
    return feature + '\n' + controls_style(theme)


SHIPPING_STYLE = shipping_style()
