from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QWidget,QDialog,QMessageBox
from uni_ui.presentation import WorkspacePresentation
from uni_ui.workspace import DARK


def test_explicit_dialog_and_nested_question_keep_their_local_design(qapp):
    host=QWidget();host.workspace_theme=DARK
    presentation=WorkspacePresentation(host)
    root=QDialog(host);root.setProperty('uniDesignDialogRoot',True)
    root.setStyleSheet('QDialog {background:#F8FAFC;}')
    child=QMessageBox(root)
    ordinary=QDialog(host)
    try:
        event=QEvent(QEvent.Type.Show)
        presentation.eventFilter(root,event);presentation.eventFilter(child,event)
        assert root.styleSheet()=='QDialog {background:#F8FAFC;}'
        assert child.styleSheet()=='' and child.property('workspacePresentationTheme') is None
        presentation.eventFilter(ordinary,event)
        assert ordinary.property('workspacePresentationTheme')=='dark'
        assert ordinary.styleSheet()==DARK.dialog_style()
    finally:
        qapp.removeEventFilter(presentation);host.deleteLater()


def test_shipping_question_skips_shell_style_but_other_business_dialog_does_not(qapp):
    host=QWidget();host.workspace_theme=DARK;page=QWidget(host);page.setProperty('shippingDesignEnabled',True)
    question=QMessageBox(page);dialog=QDialog(page);presentation=WorkspacePresentation(host)
    try:
        event=QEvent(QEvent.Type.Show)
        presentation.eventFilter(question,event);presentation.eventFilter(dialog,event)
        assert question.property('workspacePresentationTheme') is None
        assert dialog.property('workspacePresentationTheme')=='dark'
    finally:qapp.removeEventFilter(presentation);host.deleteLater()
