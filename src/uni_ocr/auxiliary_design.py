"""Common presentation of existing closing/JL/proof widgets. No business writes."""
from PySide6.QtCore import Qt,QSize,QRectF
from PySide6.QtGui import QColor,QFont,QFontMetrics,QPen
from PySide6.QtWidgets import (QWidget,QLabel,QPushButton,QTableWidget,QScrollArea,
    QVBoxLayout,QFrame,QSizePolicy,QStyledItemDelegate,QStyle,QTextBrowser)
import _uni_ui_library
from uni_ui.design import apply_design,icon
from uni_ui.design.assets import action_icon,design_font
from uni_ui.design.tables import RowDelegate,TableHover
from uni_ui.design.theme import COLORS as C
from shipping_design import style_controls
from settings_backup_design import SettingsTextFit as WrappedLabelFit


STYLE='''
QWidget#ownedDialogForm {background:#F8FAFC;}
QWidget[auxScrollBody="true"] {background:#F8FAFC;}
QPushButton:checked {background:#E8F0FF;border:2px solid #155EEF;font-weight:600;}
QLabel[auxHelper="true"] {font-size:16px;color:#475467;}
QSpinBox {font-size:18px;background:white;color:#182230;border:1px solid #718096;border-radius:6px;padding:8px 24px 8px 8px;}
QSpinBox:disabled {background:#EAECF0;color:#475467;}
QTextBrowser {font-size:18px;background:white;color:#182230;border:1px solid #CBD5E1;padding:8px;}
QTableWidget::item,QListWidget::item {padding:0;border:0;}
QMessageBox QLabel {font-size:20px;color:#182230;}
QMessageBox QPushButton {font-size:18px;font-weight:600;}
'''


def common_owner(widget):
    while widget is not None:
        if hasattr(widget,'presentation') or widget.property('commonAuxDesign'):return widget
        widget=widget.parentWidget()
    return None


class AuxRows(RowDelegate):
    def sizeHint(self,option,index):return QSize(0,80)


class QueueRows(QStyledItemDelegate):
    def sizeHint(self,option,index):
        from proof_queue_data import short_reasons
        row=index.data(Qt.ItemDataRole.UserRole+1)or{}
        return QSize(0,QFontMetrics(design_font(18,QFont.Weight.DemiBold)).height()*(2+max(1,len(short_reasons(row))))+24)

    def paint(self,painter,option,index):
        from proof_queue_data import short_reasons
        row=index.data(Qt.ItemDataRole.UserRole+1)or{};warning=row.get('proof_status',{}).get('warning',False)
        complete=row.get('work_complete',False)and not warning
        selected=bool(option.state&QStyle.StateFlag.State_Selected);hover=bool(option.state&QStyle.StateFlag.State_MouseOver)
        bg='#FFF3C4'if warning else '#eeeeee'if complete else C['selected']if selected else C['auxiliary']if hover else C['surface']
        fg='#503b13'if warning else '#555555'if complete else C['text']
        painter.save();rect=QRectF(option.rect).adjusted(1,2,-2,-2)
        painter.setBrush(QColor(bg));painter.setPen(QPen(QColor(C['blue']if selected else C['line']),2 if selected else 1));painter.drawRoundedRect(rect,6,6)
        title=('★ 'if row.get('urgent')else'')+(row.get('customer')or'거래처 미확인')
        texts=[title,row.get('queue_schedule',''),*short_reasons(row)]
        if len(texts)==2:texts.append(row.get('proof_status',{}).get('caption',''))
        painter.setPen(QColor(fg));metrics=QFontMetrics(design_font(18,QFont.Weight.DemiBold));y=int(rect.y()+metrics.ascent()+7)
        for i,text in enumerate(texts):
            painter.setFont(design_font(18,QFont.Weight.DemiBold if selected or i==0 else QFont.Weight.Normal))
            painter.drawText(int(rect.x()+9),y,metrics.elidedText(text,Qt.TextElideMode.ElideRight,max(10,int(rect.width()-18))));y+=metrics.height()
        painter.restore()


def _tables(root):
    for view in root.findChildren(QTableWidget):
        if not isinstance(view.itemDelegate(),AuxRows):
            old=view.itemDelegate();view.setItemDelegate(AuxRows(view));old.deleteLater()
            view.setMouseTracking(True);view._aux_hover=TableHover(view)
        view.verticalHeader().setDefaultSectionSize(80);view.horizontalHeader().setMinimumHeight(48)
        view.horizontalHeader().setTextElideMode(Qt.TextElideMode.ElideRight)
        for col in range(view.columnCount()):
            item=view.horizontalHeaderItem(col)
            if item is not None and not item.toolTip():item.setToolTip(item.text())


def apply(root,*,primary=None):
    if root.property('commonAuxDesign'):return
    root.setProperty('commonAuxDesign',True);root.setProperty('uniDesignDialogRoot',True)
    root.setProperty('ownedNoticeColor',C['danger']);root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
    root.setStyleSheet('');apply_design(root);root.setStyleSheet(root.styleSheet()+STYLE)
    style_controls(root);_tables(root)
    if root.layout()is not None:root.layout().setContentsMargins(24,24,24,24);root.layout().setSpacing(16)
    for name in ('error','status'):
        label=getattr(root,name,None)
        if isinstance(label,QLabel):label.setStyleSheet('font-size:'+('18px;color:#B42318;'if name=='error'else'16px;color:#475467;'))
    for browser in root.findChildren(QTextBrowser):browser.document().setDefaultFont(design_font(18))
    if primary is not None:
        primary.setProperty('role','primary');glyph=action_icon(primary.text())
        if glyph:primary.setIcon(icon(glyph,'#FFFFFF'));primary.setIconSize(QSize(24,24))
    root.setStyleSheet(root.styleSheet());root.ensurePolished()


def scroll_contents(container,*,keep_last=0):
    """Move actual content only; retain footer widgets/signals outside scrolling."""
    if getattr(container,'_aux_scroll',None)is not None:return container._aux_scroll
    outer=container.layout();body=QWidget();body.setProperty('auxScrollBody',True);layout=QVBoxLayout(body)
    layout.setContentsMargins(0,0,16,0);layout.setSpacing(16)
    while outer.count()>keep_last:
        stretch=outer.stretch(0);item=outer.takeAt(0)
        if item.widget()is not None:layout.addWidget(item.widget(),stretch)
        elif item.layout()is not None:
            child=item.layout();child.setParent(None);layout.addLayout(child,stretch)
        else:layout.addItem(item);layout.setStretch(layout.count()-1,stretch)
    scroll=QScrollArea();scroll.setFrameShape(QFrame.Shape.NoFrame);scroll.setWidgetResizable(True);scroll.setMinimumSize(0,0);scroll.setWidget(body)
    outer.insertWidget(0,scroll,1);container._aux_scroll=scroll
    container._aux_text_fit=WrappedLabelFit(scroll,body,container)
    return scroll


def closing(dialog):
    apply(dialog,primary=dialog.query)


def request(dialog):
    apply(dialog,primary=dialog.save_button)
    scroll_contents(dialog.preview_pane)


def manager(dialog):
    apply(dialog,primary=dialog.add_button);scroll_contents(dialog,keep_last=1)


def review_panel(panel):
    apply(panel,primary=panel.confirm_button)
    panel.view.setBackgroundBrush(QColor(C['auxiliary']))
    panel.note.setStyleSheet('font-size:18px;padding:2px 6px;')


def review_dialog(dialog):
    apply(dialog);scroll_contents(dialog,keep_last=1)


def queue(dialog):
    apply(dialog,primary=dialog.empty_confirm)
    old=dialog.list.itemDelegate();dialog.list.setItemDelegate(QueueRows(dialog.list));old.deleteLater();dialog.list.setMouseTracking(True)
    dialog.complete_button.setProperty('role','secondary');dialog.complete_button.wrap()
    outer=dialog.layout();status=outer.takeAt(outer.count()-1).widget()
    scroll_contents(dialog,keep_last=1);outer.addWidget(status)
