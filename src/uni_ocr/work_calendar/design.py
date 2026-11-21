"""Explicit common LIGHT presentation; no recurrence, storage or completion policy."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QApplication, QPushButton, QDateEdit, QComboBox, QLayout, QWidget
from uni_ui.design import apply_design, install_calendar, icon, Prompt
from uni_ui.design.assets import action_icon
from uni_ui.design.theme import COLORS as C
from uni_ui.workspace import WorkspaceTheme
from .design_views import CommonOccurrenceDelegate, CommonMonthDelegate


class CalendarLight(WorkspaceTheme):
    @property
    def selection(self):return C['selected']
    @property
    def accent_text(self):return C['blue']


LIGHT=CalendarLight('light',C['canvas'],C['auxiliary'],C['surface'],C['text'],C['helper'],C['line'],C['blue'])
STYLE='''
QWidget#workCalendar {background:#F8FAFC;}
QLabel#calendarTitle {font-size:28px;font-weight:700;}
QLabel#calendarSection {font-size:18px;font-weight:600;}
QLabel#calendarCaption,QLabel#calendarStatus {font-size:16px;color:#475467;}
QLabel#calendarStatus[failed="true"] {color:#B42318;background:#FEE4E2;}
QWidget#calendarDetail,QWidget#calendarListPanel {background:white;border:1px solid #CBD5E1;border-radius:8px;}
QWidget#calendarWeekContent,QWidget#calendarWeekColumn {background:#F8FAFC;}
QPushButton[selectedDay="true"] {background:#E8F0FF;border-color:#155EEF;font-weight:600;}
QTableWidget {border:1px solid #CBD5E1;}
QListWidget {background:white;outline:0;}
QListWidget::item {padding:0;border:0;}
QTextBrowser {background:white;color:#182230;padding:8px;border:0;font-size:18px;}
QSplitter::handle {background:#F8FAFC;}
'''


def common_owner(widget):
    while widget is not None:
        if widget.property('commonCalendarDesign'):return widget
        widget=widget.parentWidget()
    return None


def confirm(parent,title,text,action):
    dialog=Prompt(parent,title,text,((action,'confirm'),('취소','cancel')))
    dialog.setProperty('uniDesignDialogRoot',True)
    if action=='삭제' or '버리기' in action:
        target=dialog.buttons['confirm'];target.setProperty('role','secondary');target.setProperty('danger',True)
        glyph=action_icon(action)
        if glyph:target.setIcon(icon(glyph,C['danger']))
        target.style().unpolish(target);target.style().polish(target)
    for button in dialog.buttons.values():button.setAutoDefault(False)
    dialog.buttons['cancel'].setDefault(True);dialog.buttons['cancel'].setFocus()
    try:dialog.exec();return dialog.choice=='confirm'
    finally:dialog.deleteLater()


def style_controls(root):
    for button in root.findChildren(QPushButton):
        if button.property('calendarSwatch'):continue
        button.setMinimumHeight(48)
        primary=button.objectName()=='workspacePrimary'
        button.setProperty('role','primary' if primary else 'secondary')
        danger=button.text()=='삭제';button.setProperty('danger',danger)
        glyph=action_icon(button.text())
        if glyph:
            button.setIcon(icon(glyph,'#FFFFFF' if primary else C['danger'] if danger else C['text']))
            button.setIconSize(QSize(24,24))
    for date in root.findChildren(QDateEdit):
        install_calendar(date);date.setMinimumHeight(48)
    for combo in root.findChildren(QComboBox):combo.setMinimumHeight(48)


def fit_page(page):
    compact=page.density.compact;narrow=page.width()<1000
    state=(compact,narrow)
    if getattr(page,'_calendar_common_header_state',None)!=state:
        focus=QApplication.focusWidget()
        page._calendar_common_header_state=state
        for layout in (page.header_layout,page.top_row,page.nav_row,page.density.compact_row):
            while layout.count():layout.takeAt(0)
        if compact and not narrow:
            row=page.density.compact_row;page.header_layout.addLayout(row)
            for w in (page.title_label,page.previous,page.date,page.next,page.today):row.addWidget(w)
            row.addStretch();row.addWidget(page.mode);row.addWidget(page.new_button)
        else:
            page.top_row.addWidget(page.title_label);page.top_row.addStretch()
            page.top_row.addWidget(page.mode);page.top_row.addWidget(page.new_button)
            for w in (page.previous,page.date,page.next,page.today):page.nav_row.addWidget(w)
            page.nav_row.addWidget(page.period,1)
            page.header_layout.addLayout(page.top_row);page.header_layout.addLayout(page.nav_row)
        if focus is not None and page.isAncestorOf(focus) and focus.isVisibleTo(page):focus.setFocus()
    page.layout().setContentsMargins(16 if narrow else 32,8 if compact else 24,16 if narrow else 32,8 if compact else 16)
    page.layout().setSpacing(8 if compact else 16);page.header_layout.setSpacing(8)
    for layout in (page.top_row,page.nav_row,page.density.compact_row):layout.setSpacing(8)
    page.date.setFixedWidth(max(208,page.date.fontMetrics().horizontalAdvance('0000-00-00')+80))
    page.mode.setFixedWidth(112)
    for b in (page.previous,page.next):b.setFixedWidth(48)
    page.today.setFixedWidth(80)
    page.month_list_layout.setContentsMargins(8,8,8,8);page.month_list_layout.setSpacing(8)
    for panel in page.detail_panels:
        panel.layout().setContentsMargins(8,8,8,8);panel.layout().setSpacing(8)


def style_page(page):
    if getattr(page,'_calendar_style_busy',False):return
    page._calendar_style_busy=True
    try:
        page.setStyleSheet('');apply_design(page);page.setStyleSheet(page.styleSheet()+STYLE)
        page.setPalette(LIGHT.palette());style_controls(page)
        page.setStyleSheet(page.styleSheet());page.ensurePolished()
        fit_page(page);page.sync_month_minimum()
    finally:page._calendar_style_busy=False


def apply_calendar_design(page):
    positions=page.scroll_snapshot()
    page.setProperty('commonCalendarDesign',True);page.theme=LIGHT
    # Density/child splitters own responsive minima. A stale wide-window
    # layout minimum must not block the resize that activates that layout.
    page.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
    page.setMinimumSize(0,0)
    page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
    for listing in page.lists:
        if not isinstance(listing.itemDelegate(),CommonOccurrenceDelegate):
            previous=listing.itemDelegate();listing.setItemDelegate(CommonOccurrenceDelegate(listing));previous.deleteLater()
        listing.theme=LIGHT
    if not isinstance(page.month.itemDelegate(),CommonMonthDelegate):
        previous=page.month.itemDelegate();page.month.setItemDelegate(CommonMonthDelegate(page.month));previous.deleteLater()
    if page.month.context is not None:
        date,by_day,_=page.month.context;page.month.context=(date,by_day,LIGHT)
    for panel in page.detail_panels:
        panel.setProperty('commonCalendarDesign',True)
        panel.document.setProperty('commonCalendarDesign',True)
        if panel.weekly:panel.document.setMinimumWidth(0);panel.document.setMaximumWidth(860)
    page.week.content.layout().setSpacing(8)
    page.week.content.setMinimumWidth(7*176+6*8)
    style_page(page)
    for listing in page.lists:
        listing.itemDelegate().set_width(listing.viewport().width());listing.doItemsLayout();listing.viewport().update()
    page.month.fit_rows();page.month.viewport().update()
    for panel in page.detail_panels:panel.fill(page.selected,LIGHT)
    page.size_week_detail();page.restore_scroll(positions)


def style_editor(editor):
    editor.setProperty('commonCalendarDesign',True);editor.setProperty('uniDesignDialogRoot',True)
    editor.setStyleSheet('');apply_design(editor);editor.setPalette(LIGHT.palette())
    form=editor.findChild(QWidget,'ownedDialogForm')
    if form is not None:
        form.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        form.setPalette(LIGHT.palette());form.setStyleSheet('QWidget#ownedDialogForm {background:'+C['canvas']+';}')
    editor.layout().setContentsMargins(24,24,24,24);editor.layout().setSpacing(16)
    editor.colors.theme=LIGHT;editor.colors.setProperty('commonCalendarDesign',True)
    for b in editor.colors.buttons.values():b.setProperty('calendarSwatch',True);b.setFixedSize(48,48)
    editor.colors.sync();style_controls(editor)
    editor.setStyleSheet(editor.styleSheet());editor.date.setMinimumWidth(208)
    area=editor.screen().availableGeometry()
    editor.resize(min(760,area.width()-48),min(840,area.height()-48))
