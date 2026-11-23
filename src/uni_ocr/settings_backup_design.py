"""Opt-in presentation for existing settings and common backups; no writes."""
from PySide6.QtCore import QSize, Qt, QObject, QEvent, QTimer
from PySide6.QtWidgets import (QLabel, QPushButton, QScrollArea,
    QVBoxLayout, QWidget, QFrame, QSizePolicy, QKeySequenceEdit, QSpinBox, QTextEdit)
import _uni_ui_library
from uni_ui.design import apply_design, icon, Prompt
from uni_ui.design.assets import action_icon
from uni_ui.design.tables import RowDelegate, TableHover, STATUS_ROLE
from uni_ui.design.theme import COLORS as C


INPUT_STYLE='''
QKeySequenceEdit,QSpinBox {font-family:Pretendard;font-size:18px;
    background:white;color:#182230;border:1px solid #718096;border-radius:6px;}
QKeySequenceEdit:focus,QSpinBox:focus {border:2px solid #155EEF;}
QKeySequenceEdit QLineEdit {border:none;background:transparent;padding:8px 16px;}
QSpinBox {padding:8px 32px 8px 16px;selection-background-color:#155EEF;selection-color:white;}
QKeySequenceEdit:disabled,QSpinBox:disabled {background:#EAECF0;color:#475467;}
QLabel#settingsNotice {font-size:18px;color:#9A5700;}
QLabel#backupMessage {font-size:18px;}
QListWidget::item {padding:0;border:0;}
'''


def _controls(root,primary):
    for b in root.findChildren(QPushButton):
        b.setMinimumHeight(48);b.setProperty('role','primary' if b is primary else 'secondary')
        glyph=action_icon(b.text())
        if glyph:b.setIcon(icon(glyph,'#FFFFFF' if b is primary else C['text']));b.setIconSize(QSize(24,24))
    for kind in (QKeySequenceEdit,QSpinBox):
        for field in root.findChildren(kind):field.setMinimumHeight(48)
    for field in root.findChildren(QKeySequenceEdit):
        field.setFixedHeight(48);field.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        if field.layout() is not None:field.layout().setContentsMargins(0,0,0,0)


def _root(dialog):
    dialog.setProperty('uniDesignDialogRoot',True)
    dialog.setProperty('settingsBackupDesign',True)
    dialog.setStyleSheet('');apply_design(dialog);dialog.setStyleSheet(dialog.styleSheet()+INPUT_STYLE)
    dialog.layout().setContentsMargins(24,24,24,24);dialog.layout().setSpacing(16)


class SettingsTextFit(QObject):
    """Let existing wrapped labels grow inside the scroll area after errors."""
    def __init__(self,scroll,body,parent):
        super().__init__(parent);self.body=body;self.labels=body.findChildren(QLabel)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.fit)
        body.installEventFilter(self);scroll.viewport().installEventFilter(self)
        self.timer.start(0)

    def eventFilter(self,watched,event):
        if event.type() in (QEvent.Type.LayoutRequest,QEvent.Type.Resize) and not self.timer.isActive():self.timer.start(0)
        return False

    def fit(self):
        for label in self.labels:
            if label.wordWrap():
                height=max(label.fontMetrics().height(),label.heightForWidth(max(1,label.width())))
                if label.minimumHeight()!=height:label.setMinimumHeight(height)


def apply_settings_design(owner):
    dialog=owner.settings_dialog
    if dialog.property('settingsBackupDesign'):return
    _root(dialog);outer=dialog.layout()
    # Move the actual fields, connections and tab chain into a scrolling body.
    # Save/cancel stay in the original button box outside that body.
    body=QWidget();layout=QVBoxLayout(body);layout.setContentsMargins(0,0,16,0);layout.setSpacing(16)
    body.setProperty('uniDesignScrollContent',True);body.setPalette(dialog.palette())
    while outer.count()>1:layout.addWidget(outer.takeAt(0).widget())
    layout.addStretch(1)
    buttons=outer.takeAt(0).widget()
    scroll=QScrollArea();scroll.setFrameShape(QFrame.Shape.NoFrame);scroll.setWidgetResizable(True)
    scroll.setWidget(body);scroll.setAccessibleName('설정 입력 영역');scroll.setMinimumSize(0,0)
    outer.addWidget(scroll,1);outer.addWidget(buttons)
    dialog.design_scroll=scroll
    dialog.design_text_fit=SettingsTextFit(scroll,body,dialog)
    labels=body.findChildren(QLabel)
    for label in labels:label.setProperty('role','muted')
    labels[0].setProperty('role','section')
    owner.startup_target_label.setProperty('role',None)
    owner.startup_target_label.setStyleSheet('font-size:18px;font-weight:600;')
    owner.shortcut_notice.setObjectName('settingsNotice');owner.shortcut_notice.setProperty('role',None)
    _controls(dialog,owner.shortcut_save_button)
    owner.shortcut_editor.setMinimumWidth(0)
    dialog.setStyleSheet(dialog.styleSheet());dialog.ensurePolished()
    area=dialog.screen().availableGeometry()
    natural=layout.sizeHint().height()+buttons.sizeHint().height()+64
    dialog.resize(min(720,area.width()-48),min(max(480,natural),760,area.height()-48))


class BackupRowDelegate(RowDelegate):
    def sizeHint(self,option,index):return QSize(0,80)


def apply_backup_design(dialog):
    if dialog.property('settingsBackupDesign'):return
    _root(dialog)
    body=dialog.findChild(QWidget,'ownedDialogForm')
    body.setProperty('uniDesignScrollContent',True);body.setPalette(dialog.palette())
    body.layout().setContentsMargins(0,0,16,0);body.layout().setSpacing(16)
    labels=body.findChildren(QLabel)
    for label in labels:label.setProperty('role','muted')
    labels[0].setProperty('role','section')
    dialog.detail.setProperty('role',None)
    dialog.message.setObjectName('backupMessage');dialog.message.setProperty('role',None)
    for layout in (body.layout().itemAt(i).layout() for i in range(body.layout().count())):
        if layout is not None:layout.setSpacing(8)
    dialog.layout().itemAt(dialog.layout().count()-1).layout().setSpacing(8)
    dialog.list.setStyleSheet('');dialog.list.setMouseTracking(True)
    old=dialog.list.itemDelegate();dialog.list.setItemDelegate(BackupRowDelegate(dialog.list));old.deleteLater()
    dialog.design_hover=TableHover(dialog.list)
    detail_scroll=QScrollArea();detail_scroll.setWidgetResizable(True);detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
    detail_scroll.setAccessibleName('선택 백업의 포함 자료와 복원 범위')
    dialog.split.replaceWidget(1,detail_scroll)
    dialog.detail.setMinimumSize(0,0);dialog.detail.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
    detail_scroll.setWidget(dialog.detail);dialog.detail_scroll=detail_scroll
    dialog.days.setMinimumWidth(144)
    _controls(dialog,dialog.manual)
    dialog.setStyleSheet(dialog.styleSheet());dialog.ensurePolished()


def paint_backup_states(dialog):
    """Visual role from an already validated backup result; no new verdict."""
    for i in range(dialog.list.count()):
        item=dialog.list.item(i);point=item.data(Qt.ItemDataRole.UserRole)
        item.setData(STATUS_ROLE,'danger' if not point['valid'] else None)


def apply_progress_design(dialog):
    """Keep the cancellable capture barrier and its existing signals intact."""
    dialog.setProperty('uniDesignDialogRoot',True);dialog.setStyleSheet('');apply_design(dialog)
    for label in dialog.findChildren(QLabel):label.setWordWrap(True)
    _controls(dialog,None)
    dialog.setMinimumWidth(420);dialog.adjustSize()


class BackupApprovalFit(QObject):
    """Reposition after the common content fitter has processed its resize."""
    def __init__(self,dialog):
        super().__init__(dialog);self.dialog=dialog;self.pending=False;self.fitting=False
        dialog.installEventFilter(self);self.schedule()
    def schedule(self):
        if not self.pending and not self.fitting:
            self.pending=True;QTimer.singleShot(0,self,self.fit)
    def eventFilter(self,watched,event):
        if event.type() in (QEvent.Type.Show,QEvent.Type.Resize,QEvent.Type.LayoutRequest):self.schedule()
        return False
    def fit(self):
        self.pending=False;self.fitting=True
        try:
            d=self.dialog;area=d.screen().availableGeometry()
            d._content_presentation.fit();d.layout().activate()
            if not area.contains(d.frameGeometry()):d.move(area.center()-d.rect().center())
        finally:self.fitting=False


def fit_backup_approval(dialog):
    """Keep long restore explanations inside the screen, with fixed actions.

    This is scoped to backup/settings approvals; normal short prompts and the
    common content-measured dialog contract remain unchanged.
    """
    area=dialog.screen().availableGeometry()
    if dialog.height()<=area.height()-32 and dialog.width()<=area.width()-32:return
    body=QTextEdit(dialog);body.setReadOnly(True);body.setPlainText(dialog.message.text())
    body.setObjectName('backupApprovalBody');body.setAccessibleName('복원 영향과 보존 안내 · 전체 내용 스크롤')
    body.setFrameShape(QFrame.Shape.NoFrame);body.setFont(dialog.message.font())
    body.setStyleSheet('QTextEdit#backupApprovalBody {font-family:Pretendard;font-size:20px;color:#182230;background:white;border:none;padding:0;}')
    body.setMinimumSize(0,80);body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    body.setMinimumHeight(min(320,max(80,area.height()-224)))
    body.setMaximumHeight(max(80,area.height()-224))
    body.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
    dialog.layout().replaceWidget(dialog.message,body);dialog.message.hide()
    dialog.approval_body=body
    presentation=dialog._content_presentation
    presentation.MAX_TEXT_WIDTH=min(presentation.MAX_TEXT_WIDTH,max(240,area.width()-80))
    presentation.fit()
    dialog.approval_fit=BackupApprovalFit(dialog)


def ask(parent,title,text,action):
    if not parent.property('settingsBackupDesign'):
        from work_calendar.editor import ask as previous
        return previous(parent,title,text,action)
    dialog=Prompt(parent,title,text,((action,'confirm'),('취소','cancel')))
    dialog.setProperty('uniDesignDialogRoot',True)
    for b in dialog.buttons.values():b.setAutoDefault(False)
    dialog.buttons['cancel'].setDefault(True);dialog.buttons['cancel'].setFocus()
    fit_backup_approval(dialog)
    try:dialog.exec();return dialog.choice=='confirm'
    finally:dialog.deleteLater()
