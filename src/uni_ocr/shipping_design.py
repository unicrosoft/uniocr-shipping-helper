"""Opt-in shipping presentation. Never reads/writes a repository or changes filters."""
import re
from PySide6.QtCore import QObject,Qt,QSize
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QWidget,QLabel,QPushButton,QToolButton,QLineEdit,QComboBox,QDateEdit,
    QTimeEdit,QSpinBox,QCalendarWidget,QTableWidget,QHeaderView,QScrollArea,QFrame,QVBoxLayout)
import _uni_ui_library
from uni_ui.design import apply_design,install_calendar,icon,RowDelegate
from uni_ui.design.assets import action_icon

STYLE = '''
QWidget#shippingWorkspace {background:#F8FAFC;color:#182230;}
QPushButton:checked,QToolButton:checked {background:#E8F0FF;border:1px solid #155EEF;color:#155EEF;font-weight:600;}
QLabel#muted,QLabel#countValue,QLabel#priorityTitle,QLabel#shippingTaskState {font-size:16px;color:#475467;}
QLabel#sectionTitle,QLabel#editorHeading {font-size:22px;font-weight:600;color:#182230;}
QLabel#editorCaption {font-size:16px;color:#475467;}
QLabel#detailCustomer {font-size:56px;font-weight:700;color:#182230;}
QLabel#attention {background:#FFF0C2;color:#9A5700;padding:16px;border-radius:6px;}
QLabel#proofAttention {background:#FFF3C4;color:#503B13;padding:16px;border-radius:6px;}
QLabel#shippingInstructions {background:#F1F5F9;border-left:4px solid #155EEF;padding:16px;}
QLabel#shippingCargo {font-size:22px;font-weight:600;}
QLabel#shippingTaskName {font-size:18px;color:#182230;}
QLabel#shippingDeliveryState {font-size:18px;font-weight:600;}
QFrame#detailCard,QFrame#shippingWorkPanel {background:white;border:1px solid #CBD5E1;border-radius:8px;}
QFrame#priorityPanel {background:#F1F5F9;border:1px solid #CBD5E1;border-radius:8px;}
QFrame#workspaceDivider {background:#CBD5E1;border:0;}
/* Reserve the same 88px card after a shell/theme repolish: a generic
   QPushButton min-height otherwise replaces setFixedHeight's minimum. */
QPushButton#workCard {background:white;border:2px solid #718096;border-radius:8px;padding:0;min-height:84px;max-height:84px;}
QPushButton#workCard:hover {background:#F1F5F9;}
QPushButton#workCard:checked {background:#E8F0FF;border:2px solid #155EEF;}
QLabel#workCardCaption {font-size:16px;color:#475467;background:transparent;}
QLabel#workCardValue {font-size:24px;font-weight:600;color:#182230;background:transparent;}
QPushButton#primaryAction,QToolButton#primaryAction,QToolButton#shippingDeliveryAction {background:#155EEF;color:white;border-color:#155EEF;font-weight:600;}
QPushButton#primaryAction:disabled,QToolButton#primaryAction:disabled {background:#EAECF0;color:#475467;border-color:#98A2B3;}
QPushButton#dayArrow {padding:0;font-size:24px;}
QPushButton#workAction {text-align:left;}
QToolButton#taskMenu {padding:0;min-height:46px;min-width:46px;}
QToolButton#taskMenu::menu-indicator {image:none;}
QCheckBox#taskCircle {padding:0;spacing:0;}
QToolButton#detailsFold,QToolButton#foldTitle {text-align:left;background:#F1F5F9;}
QToolButton#expandField {padding:0;}
QLabel#unspecifiedInput {font-size:18px;color:#475467;background:#F1F5F9;border:1px solid #CBD5E1;padding:8px 16px;min-height:30px;}
QLineEdit[cancelled="true"] {border:1px solid #B42318;background:#FEE4E2;}
QLineEdit QToolButton {padding:0;min-height:0;min-width:0;border:0;background:transparent;}
QFrame#editorSection {border:0;border-bottom:1px solid #CBD5E1;}
QWidget#editorForm {background:#F8FAFC;}
QWidget#ownedDialogForm {background:#F8FAFC;}
QListWidget {background:white;border:1px solid #CBD5E1;}
QMenu {font-size:18px;background:white;color:#182230;border:1px solid #718096;}
QMenu::item {padding:8px 16px;}
QMenu::item:selected {background:#E8F0FF;color:#182230;}
QMenu::item:disabled {color:#475467;}
QMessageBox QLabel {font-size:20px;color:#182230;}
QMessageBox QPushButton {font-size:18px;font-weight:600;}
'''


def _calendar_child(widget):
    parent=widget.parentWidget()
    while parent is not None:
        if isinstance(parent,QCalendarWidget):return True
        parent=parent.parentWidget()
    return False


def style_controls(root):
    """Keep the actual controls, values, signals, focus order and menus."""
    for control in root.findChildren(QWidget):
        if _calendar_child(control):continue
        if isinstance(control,QToolButton) and isinstance(control.parentWidget(),QLineEdit):continue
        if isinstance(control,(QPushButton,QToolButton,QLineEdit,QComboBox,QDateEdit,QTimeEdit,QSpinBox)):
            # QDateEdit owns a private line edit; its native content box is
            # aligned by the shared date component rather than a 48px child.
            if isinstance(control,QLineEdit) and isinstance(control.parentWidget(),(QDateEdit,QTimeEdit,QSpinBox)):continue
            control.setMinimumHeight(48)
        if isinstance(control,QDateEdit):control.setMinimumWidth(max(208,control.minimumWidth()))
        if isinstance(control,(QPushButton,QToolButton)):
            glyph=action_icon(control.text())
            if glyph and control.icon().isNull():
                primary=control.objectName() in ('primaryAction','shippingDeliveryAction')
                control.setIcon(icon(glyph,'#FFFFFF' if primary else '#182230'));control.setIconSize(QSize(24,24))
            if isinstance(control,QToolButton):control.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        if isinstance(control,QLabel):
            # Only raise tiny inline typography. Preserve semantic color,
            # strikeout, content and every other feature-owned style value.
            text=control.styleSheet()
            text=re.sub(r'font-size:\s*(\d+)px',lambda m:'font-size:'+str(max(16,int(m[1])))+'px',text)
            if text!=control.styleSheet():control.setStyleSheet(text)
    for control in root.findChildren(QDateEdit):install_calendar(control)


def style_dialog(dialog):
    dialog.setProperty('uniDesignDialogRoot',True)
    dialog.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
    dialog.setStyleSheet('');apply_design(dialog);dialog.setStyleSheet(dialog.styleSheet()+STYLE)
    style_controls(dialog)
    dialog.layout().setContentsMargins(24,24,24,24);dialog.layout().setSpacing(16)
    dialog.ensurePolished()
    return dialog


def style_editor(dialog):
    style_dialog(dialog)
    layout=getattr(dialog,'editor_layout',None)
    if layout is not None:
        layout.layout.setContentsMargins(0,0,16,0);layout.layout.setSpacing(24)
        for section in layout.sections.values():
            section.layout().setContentsMargins(0,16,0,16);section.layout().setSpacing(16)
    for view in (dialog.items,dialog.tasks):
        view.verticalHeader().setDefaultSectionSize(64)
        view.horizontalHeader().setMinimumHeight(64)
        for child in view.findChildren(QComboBox):child.setMinimumHeight(48)
    dialog.items.setItemDelegate(RowDelegate(dialog.items))
    for r in range(dialog.items.rowCount()):
        dialog.items.item(r,1).setTextAlignment(Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignRight)
    dialog.items.horizontalHeaderItem(1).setTextAlignment(Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignRight)
    area=dialog.screen().availableGeometry()
    dialog.resize(min(1080,area.width()-48),min(900,area.height()-48))
    return dialog


class ShippingDesign(QObject):
    def __init__(self,workspace):
        super().__init__(workspace);self.workspace=workspace
        workspace.setProperty('shippingDesignEnabled',True)
        workspace.detail.rendered.connect(self.detail_rendered)
        workspace.workbench.setProperty('highVisibility',True)
        workspace.workbench.work_scroll.setMinimumWidth(400)
        workspace.workbench.setMinimumHeight(160)
        # Honor the original controls' natural minimum sizes instead of letting
        # a very small host compress them into overlapping or clipped regions.
        self.content=QWidget();self.content.setLayout(workspace.layout())
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame);self.scroll.setWidget(self.content)
        self.scroll.setAccessibleName('출고 작업 화면 · 공간이 부족하면 스크롤')
        outer=QVBoxLayout(workspace);outer.setContentsMargins(0,0,0,0);outer.addWidget(self.scroll)
        self.wrap_toolbar('daily_heading_bar')
        self.wrap_toolbar('search_detail_actions')
        workspace.dashboard.setProperty('highVisibility',True)
        workspace.dashboard.columns=0;workspace.dashboard.reflow()
        for listing in (workspace.daily_list,workspace.search_list):
            listing.itemDelegate().setProperty('highVisibility',True)
            listing.setMouseTracking(True)
        self.apply()

    def wrap_toolbar(self,name):
        """Move the same controls to a wrapping row; keep every signal/menu."""
        from inquiry_ui import WrappingPanel
        old=getattr(self.workspace,name);parent_layout=old.parentWidget().layout()
        replacement=WrappingPanel();replacement.setObjectName(old.objectName())
        while old.layout().count():
            item=old.layout().takeAt(0)
            if item.widget() is not None:replacement.layout().addWidget(item.widget())
        parent_layout.replaceWidget(old,replacement)
        replacement.setVisible(not old.isHidden());old.hide();old.deleteLater()
        setattr(self.workspace,name,replacement)

    def apply(self):
        w=self.workspace
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        w.setStyleSheet('');apply_design(w);w.setStyleSheet(w.styleSheet()+STYLE)
        self.content.layout().setContentsMargins(24,16,24,16);self.content.layout().setSpacing(16)
        for page in (w.day_page,w.search_page):page.layout().setSpacing(16)
        w.dashboard_heading.setStyleSheet('font-size:28px;font-weight:700;')
        w.dashboard_heading.setFixedHeight(48);w.inquiry_navigation.setFixedHeight(48)
        for control in (w.previous,w.next):control.setFixedSize(48,48)
        for control in (w.inquiry.previous,w.inquiry.next):control.setMaximumWidth(48);control.setMinimumWidth(48)
        for card in w.dashboard.cards.values():
            card.layout().setContentsMargins(16,8,16,8)
            card.hint.setStyleSheet('font-size:16px;background:transparent;')
        w.dashboard.grid.setSpacing(8)
        style_controls(w)
        w.heading_bar.fit()
        for listing in (w.daily_list,w.search_list):listing.doItemsLayout();listing.viewport().update()
        self.detail_rendered()

    def detail_rendered(self):
        w=self.workspace;d=w.detail
        d.layout.setContentsMargins(24,24,24,24);d.layout.setSpacing(16)
        style_controls(d.card);style_controls(w.workbench.work_card)
        if getattr(d,'item_table',None) is not None:
            d.item_table.setItemDelegate(RowDelegate(d.item_table))
            d.item_table.fit_rows()
        w.workbench.reflow()


def apply_shipping_design(workspace):
    current=getattr(workspace,'high_visibility_design',None)
    if current is None:
        current=ShippingDesign(workspace);workspace.high_visibility_design=current
    return current
