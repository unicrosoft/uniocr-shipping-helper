"""Presentation adapters for the existing OCR/review widgets; no recognition or writes."""
from PySide6.QtCore import Qt,QSize,QObject,QEvent
from PySide6.QtGui import QColor,QFont
from PySide6.QtWidgets import (QWidget,QLabel,QPushButton,QToolButton,QComboBox,
    QSpinBox,QLineEdit,QDateEdit,QTimeEdit,QSizePolicy,QTabWidget,QCalendarWidget)
import _uni_ui_library
from uni_ui.design import apply_design,icon,install_calendar
from uni_ui.design.assets import action_icon,tabular
from uni_ui.design.tables import RowDelegate,TableHover
from uni_ui.design.theme import COLORS as C


STYLE='''
QWidget#ocrCommonPage {background:#F8FAFC;}
QFrame#toolGroup {background:white;border:1px solid #CBD5E1;border-radius:6px;}
QLabel#toolGroupTitle {font-size:16px;color:#475467;}
QWidget#ocrToolContent,QWidget#editorForm,QWidget#ownedDialogForm {background:#F8FAFC;}
QLabel#editorHeading {font-size:22px;font-weight:600;}
QLabel#editorCaption,QLabel#reviewSummary {font-size:16px;color:#475467;}
QLabel#sectionTitle {font-size:22px;font-weight:600;}
QLabel#ocrHelper {font-size:16px;color:#475467;}
QPushButton:checked,QToolButton:checked {background:#E8F0FF;border:2px solid #155EEF;font-weight:600;}
QPushButton#primaryAction {background:#155EEF;color:white;border-color:#155EEF;font-weight:600;}
QPushButton#primaryAction:disabled {background:#EAECF0;color:#475467;border-color:#98A2B3;}
QToolButton#foldTitle,QToolButton#detailsFold {text-align:left;background:#F1F5F9;}
QToolButton#expandField {padding:0;min-height:30px;}
QSpinBox,QTimeEdit {font-size:18px;background:white;color:#182230;border:1px solid #718096;border-radius:6px;padding:8px 24px 8px 8px;}
QSpinBox:disabled,QTimeEdit:disabled {background:#EAECF0;color:#475467;}
QTreeWidget {font-size:18px;background:white;color:#182230;border:1px solid #CBD5E1;outline:0;}
QTreeWidget::item,QListWidget::item {padding:0;border:0;}
QGraphicsView {border:1px solid #CBD5E1;}
QMessageBox QLabel {font-size:20px;color:#182230;}
QMessageBox QPushButton {font-size:18px;font-weight:600;}
QPushButton[ocrCompactControl="true"],QToolButton[ocrCompactControl="true"],QComboBox[ocrCompactControl="true"],QSpinBox[ocrCompactControl="true"] {
    font-size:16px;padding:4px 8px;min-height:26px;max-height:26px;}
QTabWidget#ocrSourceTabs QTabBar::tab {font-size:16px;padding:4px 12px;min-height:24px;}
QLineEdit QToolButton {padding:0;min-height:0;min-width:0;border:0;background:transparent;}
'''


def common_owner(widget):
    while widget is not None:
        if hasattr(widget,'presentation') or widget.property('commonOCRDesign'):return widget
        widget=widget.parentWidget()
    return None


def _root(root,*,dialog=False):
    root.setProperty('commonOCRDesign',True)
    if dialog:root.setProperty('uniDesignDialogRoot',True)
    root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
    root.setStyleSheet('');apply_design(root);root.setStyleSheet(root.styleSheet()+STYLE)


def _controls(root,primary=None):
    for w in root.findChildren(QWidget):
        parent=w.parentWidget();calendar=False
        while parent is not None and parent is not root:
            if isinstance(parent,QCalendarWidget):calendar=True;break
            parent=parent.parentWidget()
        if calendar:continue
        if isinstance(w,QLineEdit) and isinstance(w.parentWidget(),(QDateEdit,QSpinBox,QTimeEdit)):continue
        if isinstance(w,QToolButton) and isinstance(w.parentWidget(),QLineEdit):continue
        if isinstance(w,(QPushButton,QToolButton,QComboBox,QSpinBox,QDateEdit,QTimeEdit,QLineEdit)):w.setMinimumHeight(48)
        if isinstance(w,(QPushButton,QToolButton)):
            w.setProperty('role','primary' if w is primary else 'secondary')
            glyph=action_icon(w.text())
            if glyph and w.icon().isNull():w.setIcon(icon(glyph,'#FFFFFF' if w is primary else C['text']));w.setIconSize(QSize(20,20))
        if isinstance(w,QDateEdit):install_calendar(w)


class OCRRowDelegate(RowDelegate):
    def sizeHint(self,option,index):return QSize(0,64)


class OCRFileDelegate(OCRRowDelegate):
    @staticmethod
    def paint_font(option,selected):
        # Active file bold is an existing, separate cue from selected row 600.
        font=QFont(option.font)
        if selected:font.setWeight(QFont.Weight.DemiBold)
        return tabular(font)


class ReviewTabs(QTabWidget):
    """Hidden tab headers need no extra height; actual pages set the minimum."""
    def minimumSizeHint(self):
        size=super().minimumSizeHint()
        if self.property('commonOCRDesign') and self.count():
            size.setHeight(max(self.widget(i).minimumSizeHint().height() for i in range(self.count())))
        return size


class ReviewChrome(QObject):
    def __init__(self,dialog):
        super().__init__(dialog);self.dialog=dialog;dialog.installEventFilter(self)

    def eventFilter(self,watched,event):
        if event.type()==QEvent.Type.Resize:self.fit()
        return False

    def fit(self):
        compact=self.dialog.height()<560;b=self.dialog.review_workspace.focus_button
        height=36 if compact else 48
        if b.property('ocrCompactControl')!=compact or b.minimumHeight()!=height:
            b.setProperty('ocrCompactControl',compact);b.setFixedHeight(height)
            b.style().unpolish(b);b.style().polish(b);b.updateGeometry()


def _delegate(view,kind=OCRRowDelegate):
    if isinstance(view.itemDelegate(),kind):return
    old=view.itemDelegate();view.setItemDelegate(kind(view));old.deleteLater()
    view.setMouseTracking(True);view._ocr_design_hover=TableHover(view)


def apply_page(page):
    """No scene/words/selection/transform, task or cache is rebuilt."""
    page.setObjectName('ocrCommonPage');_root(page);_controls(page,page.open_button)
    page.title_label.setStyleSheet('font-size:28px;font-weight:700;color:#182230;')
    page.privacy_label.setStyleSheet('font-size:16px;color:#087443;')
    for label in (page.file_label,page.hint,page.status,page.review_summary,page.documents.heading):label.setObjectName('ocrHelper')
    page.preview.setPalette(page.palette());page.preview.setStyleSheet('font-size:18px;padding:2px 6px;')
    page.documents.list.setPalette(page.palette());_delegate(page.documents.list,OCRFileDelegate)
    page.view.setBackgroundBrush(QColor(C['auxiliary']))
    page.tool_panel.content.setObjectName('ocrToolContent');page.tool_panel.viewport().setPalette(page.palette())
    page.setStyleSheet(page.styleSheet());page.ensurePolished()
    fit_page(page)


def fit_page(page):
    """Keep the original groups and height budgets; compact only their chrome."""
    compact=page.width()<850 or page.height()<560
    if getattr(page,'_ocr_compact_design',None)==compact:return
    page._ocr_compact_design=compact
    for w in page.findChildren(QWidget):
        if isinstance(w,(QPushButton,QComboBox,QSpinBox)):
            w.setProperty('ocrCompactControl',compact);w.setFixedHeight(36 if compact else 48)
            w.style().unpolish(w);w.style().polish(w);w.updateGeometry()
    page.tool_panel.queue_reflow()


def _source(pane):
    pane.tabs.setObjectName('ocrSourceTabs');pane.view.setBackgroundBrush(QColor(C['auxiliary']))
    for w in pane.findChildren(QWidget):
        if isinstance(w,(QPushButton,QToolButton,QComboBox)):
            w.setProperty('ocrCompactControl',True);w.setFixedHeight(36)
    pane.text.setStyleSheet('font-size:18px;padding:8px;')


def apply_review(dialog):
    """Keep the balanced splitter, source/tool stacks, form layout and actions."""
    _root(dialog,dialog=True);_controls(dialog,dialog.save_button);_source(dialog.evidence)
    dialog.review_workspace.heading.setStyleSheet('font-size:28px;font-weight:700;')
    dialog.review_workspace.source_status.setObjectName('ocrHelper')
    for view in (dialog.items,dialog.tasks):
        _delegate(view);view.verticalHeader().setDefaultSectionSize(64)
        view.horizontalHeader().setMinimumHeight(48)
        view.horizontalHeader().setTextElideMode(Qt.TextElideMode.ElideRight)
        for column in range(view.columnCount()):
            header=view.horizontalHeaderItem(column)
            if header is not None and not header.toolTip():header.setToolTip(header.text())
    _delegate(dialog.candidates)
    dialog.setStyleSheet(dialog.styleSheet());dialog.ensurePolished()
    # Hidden tabs must not reserve two large editor minima in every view.
    # Each actual notes field still fits one complete line and can expand.
    for field in (dialog.special,dialog.memo):
        field.setStyleSheet('font-size:18px;padding:2px 6px;')
        field.setSizePolicy(field.sizePolicy().horizontalPolicy(),QSizePolicy.Policy.Ignored)
        field.setMinimumHeight(field.fontMetrics().height()+int(2*field.document().documentMargin())+8)
    dialog.tabs.setProperty('commonOCRDesign',True);dialog.tabs.updateGeometry()
    dialog.review_workspace.reflow_form()
    if not hasattr(dialog,'ocr_design_chrome'):dialog.ocr_design_chrome=ReviewChrome(dialog)
    dialog.ocr_design_chrome.fit()


def apply_auxiliary(dialog):
    _root(dialog,dialog=True);_controls(dialog)
    if hasattr(dialog,'evidence'):_source(dialog.evidence)
    dialog.setStyleSheet(dialog.styleSheet());dialog.ensurePolished()
