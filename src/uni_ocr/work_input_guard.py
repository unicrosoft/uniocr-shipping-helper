"""Input-only leave coordination; no storage, dialogs, or new decisions."""
from contextlib import contextmanager


@contextmanager
def leave_once(widget):
    """A nested event loop must not ask twice or close behind its question."""
    if getattr(widget,'_input_leave_active',False):
        yield False
        return
    widget._input_leave_active=True
    try:yield True
    finally:widget._input_leave_active=False


def commit_table_input(table):
    """Include the live delegate's text in the form snapshot, without posting."""
    from PySide6.QtWidgets import QApplication,QAbstractItemView
    if getattr(table,'_input_commit_active',False) or table.state()!=QAbstractItemView.State.EditingState:return
    editor=QApplication.focusWidget()
    while editor is not None and editor.parentWidget() is not table.viewport():editor=editor.parentWidget()
    if editor is None:return
    table._input_commit_active=True
    try:table.commitData(editor)
    finally:table._input_commit_active=False
