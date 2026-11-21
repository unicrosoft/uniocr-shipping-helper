"""Presentation only for dialogs belonging to one opted-in workspace window."""
from PySide6.QtCore import QObject,QEvent
from PySide6.QtWidgets import QApplication,QDialog,QFileDialog,QMessageBox,QLabel,QAbstractItemView


class WorkspacePresentation(QObject):
    def __init__(self,host):
        super().__init__(host)
        self.host=host
        QApplication.instance().installEventFilter(self)

    def eventFilter(self,watched,event):
        if event.type()!=QEvent.Type.Show or not isinstance(watched,QDialog) or isinstance(watched,QFileDialog):
            return False
        # Respect a dialog's explicit design boundary, including its nested
        # confirmations. Business dialogs without opt-in keep existing themes.
        if watched.property('uniDesignDialogRoot'):return False
        owner=watched.parentWidget()
        while owner is not None and owner is not self.host:
            if owner.property('uniDesignDialogRoot') or (isinstance(watched,QMessageBox) and owner.property('shippingDesignEnabled')):return False
            owner=owner.parentWidget()
        if owner is None:return False
        theme=self.host.workspace_theme
        # Keep feature-specific styles and semantic error colors. Reopening a
        # dialog replaces our presentation layer rather than growing its stylesheet.
        previous=watched.property('_workspaceStylePrefix') or ''
        feature=watched.styleSheet()
        if previous and feature.endswith(previous):feature=feature[:-len(previous)]
        prefix=theme.dialog_style()
        watched.setPalette(theme.palette())
        watched.setStyleSheet(feature+prefix)
        for view in watched.findChildren(QAbstractItemView):
            if view.itemDelegate() is not None:
                view.itemDelegate().setProperty('workspaceSelection',theme.selection)
                view.viewport().update()
        for label in watched.findChildren(QLabel):
            old=label.styleSheet().lower().replace(' ','')
            role=label.property('_workspaceNoticeRole')
            if old=='color:#b42318;':role='error'
            elif old=='color:#a44520;':role='warning'
            if role in ('error','warning'):
                label.setProperty('_workspaceNoticeRole',role)
                color=('#ffbcc5' if role=='error' else '#ffd09c') if theme.name=='dark' else ('#a4273a' if role=='error' else '#a44520')
                label.setStyleSheet('color:'+color+';')
        watched.setProperty('_workspaceStylePrefix',prefix)
        watched.setProperty('workspacePresentationTheme',theme.name)
        return False
