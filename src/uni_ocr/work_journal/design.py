"""Opt-in common presentation for the existing notebook, never its repository."""
from PySide6.QtCore import Qt, QSize, QSignalBlocker
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QLabel, QPushButton
from uni_ui.design import apply_design, install_calendar, icon, Prompt
from uni_ui.design.assets import action_icon, PREFIX
from uni_ui.design.theme import COLORS as C
from uni_ui.workspace import WorkspaceTheme


LIGHT = WorkspaceTheme('light', C['canvas'], C['auxiliary'], C['surface'],
                       C['text'], C['helper'], C['line'], C['blue'])

STYLE = '''
QWidget#workJournal {background:#F8FAFC;}
QLabel#journalHeading {font-size:28px;font-weight:700;}
QLabel#journalCaption,QLabel#workspaceMuted {font-size:16px;color:#475467;}
QLabel#journalChanged {font-size:16px;color:#175CD3;background:#EFF8FF;padding:8px;border-radius:4px;}
QLabel#journalStatus {font-size:16px;color:#475467;padding:4px 0;}
QLabel#journalStatus[failed="true"] {color:#B42318;background:#FEE4E2;padding:8px;border-radius:4px;}
QWidget#journalListPanel,QWidget#journalEditor {background:white;border:1px solid #CBD5E1;border-radius:8px;}
QWidget#journalInline {background:#E8F0FF;}
QListWidget {background:white;outline:none;}
QListWidget::item {padding:0;border:0;border-bottom:1px solid #CBD5E1;}
QListWidget::item:hover {background:#F1F5F9;}
QListWidget::item:selected {background:#E8F0FF;color:#182230;}
QListWidget::indicator {width:24px;height:24px;border:2px solid #718096;border-radius:4px;background:white;}
QListWidget::indicator:checked {background:#155EEF;border-color:#155EEF;image:url("CHECK_RESOURCE");}
QPlainTextEdit {font-size:18px;padding:16px;}
QSplitter::handle {background:#F8FAFC;}
'''.replace('CHECK_RESOURCE', PREFIX+'rendered/check.svg')


def common_owner(widget):
    while widget is not None:
        if widget.property('commonJournalDesign'):
            return widget
        widget = widget.parentWidget()
    return None


def confirm(parent, title, detail, destructive, safe):
    """Same two explicit decisions. Enter, Escape and × keep the safe boundary."""
    dialog = Prompt(parent, title, detail, ((destructive, 'confirm'), (safe, 'cancel')))
    dialog.setProperty('uniDesignDialogRoot', True)
    action = dialog.buttons['confirm']
    action.setProperty('role', 'secondary')
    action.setProperty('danger', True)
    action.style().unpolish(action);action.style().polish(action)
    glyph = action_icon(destructive)
    if glyph:
        action.setIcon(icon(glyph, C['danger']))
    for button in dialog.buttons.values():
        button.setAutoDefault(False)
    dialog.buttons['cancel'].setDefault(True)
    dialog.buttons['cancel'].setFocus()
    try:
        dialog.exec()
        return dialog.choice == 'confirm'
    finally:
        dialog.deleteLater()


def fit_spacing(page):
    compact = page.width() < 800 or page.height() < 560
    margin = 16 if compact else 32
    page.layout().setContentsMargins(margin, 8 if compact else 24, margin, 8 if compact else 16)
    page.layout().setSpacing(8 if compact else 16)
    entries = page.entries
    # The extra missing-field line must not make the hidden todo tab set a
    # taller minimum for the whole notebook at high DPI. Keep compact gaps
    # consistent with the existing compact editor; text and controls stay full size.
    page.todo.layout().setContentsMargins(0,8 if compact else 16,0,0)
    page.todo.layout().setSpacing(8 if compact else 16)
    entries.layout().setContentsMargins(0, 8 if compact else 16, 0, 0)
    entries.editor.layout().setSpacing(4 if compact else 8)
    # A long failure explanation uses the full width in a small window. Keep
    # the same label/message, so it cannot squeeze the writing area to one line.
    if compact and entries.status.parentWidget() is not page:
        entries.editor.layout().removeWidget(entries.status)
        page.layout().insertWidget(2, entries.status)
    elif not compact and entries.status.parentWidget() is page:
        page.layout().removeWidget(entries.status)
        entries.editor.layout().insertWidget(2, entries.status)
    entries.status.setVisible(page.tabs.currentIndex() == 1)
    for panel in (page.entries.list_panel, page.entries.editor):
        inset = 8 if compact else 16
        panel.layout().setContentsMargins(inset, inset, inset, inset)


def apply_journal_design(page):
    """Reuse widgets/signals/selection/drafts; no queries, writes or reconstruction."""
    page.setProperty('commonJournalDesign', True)
    page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    page.setStyleSheet('')
    apply_design(page)
    page.setStyleSheet(page.styleSheet() + STYLE)
    palette = page.palette()
    for role, color in ((QPalette.ColorRole.Window, C['canvas']),
                        (QPalette.ColorRole.Base, C['surface']),
                        (QPalette.ColorRole.AlternateBase, C['auxiliary']),
                        (QPalette.ColorRole.Text, C['text']),
                        (QPalette.ColorRole.WindowText, C['text']),
                        (QPalette.ColorRole.Button, C['surface']),
                        (QPalette.ColorRole.ButtonText, C['text']),
                        (QPalette.ColorRole.Highlight, C['selected']),
                        (QPalette.ColorRole.HighlightedText, C['text'])):
        palette.setColor(role, QColor(color))
    page.setPalette(palette)
    page._journal_palette = QPalette(palette)
    todo, entries = page.todo, page.entries
    for view in (todo, todo.list, entries.list, entries.body):
        view.setProperty('commonJournalDesign', True)
    for panel, name in ((entries.list_panel, 'journalListPanel'),
                        (entries.editor, 'journalEditor')):
        panel.setObjectName(name)
        panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    for pane in (todo, entries):
        pane.layout().setContentsMargins(0, 16, 0, 0)
        pane.layout().setSpacing(16)
    todo.inline.layout().setSpacing(8)
    entries.split.setHandleWidth(16)
    entries.list_panel.layout().setSpacing(8)
    entries.editor.layout().setSpacing(8)
    for label in page.findChildren(QLabel):
        # Only the shared, escaped required captions contain trusted markup.
        # User titles/content keep the existing plain-text boundary.
        if not label.property('uniRequired'):label.setTextFormat(Qt.TextFormat.PlainText)
    for button in page.findChildren(QPushButton):
        button.setMinimumHeight(48)
        primary = button.objectName() == 'journalPrimary'
        button.setProperty('role', 'primary' if primary else 'secondary')
        button.setProperty('danger', button in (entries.delete_button,))
        glyph = action_icon(button.text())
        if glyph:
            color = '#FFFFFF' if primary else C['danger'] if button.property('danger') else C['text']
            button.setIcon(icon(glyph, color))
            button.setIconSize(QSize(24, 24))
    for control in (todo.new_text, todo.edit_text, entries.day):
        control.setMinimumHeight(48)
    install_calendar(entries.day)
    todo.theme = LIGHT
    todo.delegate.common_design = True
    entries.list.itemDelegate().common_design = True
    entries.list.itemDelegate().theme = LIGHT
    with QSignalBlocker(todo.list):
        for i in range(todo.list.count()):
            item = todo.list.item(i)
            todo.paint(item, todo.rows[item.data(Qt.ItemDataRole.UserRole)])
    # Recalculate row metrics without rebuilding lists or resetting their scroll.
    for view in (todo.list, entries.list):
        view.doItemsLayout()
        view.viewport().update()
    # Object names/roles above belong to the existing controls. Re-polish after
    # assigning them so first render agrees with subsequent theme/resize passes.
    page.setStyleSheet(page.styleSheet())
    for control in page.findChildren(QPushButton) + [entries.day]:
        control.ensurePolished()
    entries.day.setMinimumWidth(max(208, entries.day.fontMetrics().horizontalAdvance('0000.00.00') + 70))
    fit_spacing(page)
    todo.position_editor()
