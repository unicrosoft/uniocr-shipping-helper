"""Shipping-specific presentation, consuming shared design properties/controls."""
import _uni_ui_library
from uni_ui.theme import DEFAULT_THEME, controls_style

_FEATURE_STYLE = '''
QWidget#shippingWorkspace {background:white; color:#27292d; font-family:"Malgun Gothic"; font-size:14px;}
QFrame#dateCard, QFrame#countBadge {background:transparent; border:0;}
QLabel#countValue {font-size:13px; font-weight:600; color:#454950;}
QLabel#muted {color:#7c7f85; font-size:12px;}
QLabel#sectionTitle {font-weight:600; color:#34373c; font-size:13px;}
QLabel#detailCustomer {font-weight:700; font-size:46px; color:#25282c;}
QLabel#attention {color:#a44520; background:#fff7ec; padding:8px; border-radius:7px;}
QFrame#priorityPanel {background:#f6f6f7;border:0;border-radius:8px;}
QLabel#priorityTitle {font-size:11px;font-weight:600;color:#43484e;}
QLabel#priorityWork {color:#4a4f56;background:transparent;padding:0;font-size:12px;}
QFrame#workspaceDivider {background:#eceef0;border:0;}
QFrame#detailCard {background:white; border:0;}
QScrollArea#detailScroll {border:0; background:transparent;}
QListWidget {background:transparent; border:0; padding:0; outline:0;}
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


def shipping_style(theme=DEFAULT_THEME):
    feature = _FEATURE_STYLE.replace('font-family:"Malgun Gothic"', 'font-family:"'+theme.font_family+'"')
    feature = feature.replace('background:white', 'background:'+theme.surface)
    return feature + '\n' + controls_style(theme)


SHIPPING_STYLE = shipping_style()
