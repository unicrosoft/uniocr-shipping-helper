"""Style review only. Reuses all memory-only flows of the prior Qt prototype."""
from pathlib import Path
import sys,importlib.util

HERE=Path(__file__).resolve().parent
PREVIOUS=HERE.parent/'workdori-menu-v03'
sys.path.insert(0,str(PREVIOUS))
spec=importlib.util.spec_from_file_location('round1_ui',PREVIOUS/'app.py')
round1=importlib.util.module_from_spec(spec);sys.modules[spec.name]=round1;spec.loader.exec_module(round1)
from design_tokens import TOKENS as P,stylesheet
from PySide6.QtCore import Qt,QObject,QEvent,QPoint,QRectF,QSize
from PySide6.QtGui import (QColor,QFont,QFontDatabase,QPainter,QPen,QPainterPath,QPixmap,QIcon,QTextLayout,
    QTextOption,QFontMetricsF,QPalette)
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QPlainTextEdit,QLineEdit,QTableWidget,
    QStyledItemDelegate,QStyle,QFrame,QMainWindow,QVBoxLayout,QScrollArea,QDialog)
PreviousSurface=round1.PreviousSurface
BASE=round1.BASE

def protected(widget):
    while widget is not None:
        if widget.objectName()=='protectedOCR':return True
        widget=widget.parentWidget()
    return False

def icon(name,color='#AEBBD0'):
    pix=QPixmap(40,40);pix.fill(Qt.GlobalColor.transparent);p=QPainter(pix);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2,2);p.setPen(QPen(QColor(color),1.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    path=QPainterPath()
    if name=='홈':
        path.moveTo(2,9);path.lineTo(10,3);path.lineTo(18,9);path.moveTo(4,8);path.lineTo(4,17);path.lineTo(8,17);path.lineTo(8,12);path.lineTo(12,12);path.lineTo(12,17);path.lineTo(16,17);path.lineTo(16,8)
    elif name=='출고':
        p.drawRoundedRect(QRectF(2,5,10,9),1,1);path.moveTo(12,8);path.lineTo(16,8);path.lineTo(18,11);path.lineTo(18,14);path.lineTo(12,14);p.drawEllipse(QRectF(4,13,4,4));p.drawEllipse(QRectF(13,13,4,4))
    elif name=='문서 인식':
        for x,y,dx,dy in ((3,3,4,4),(17,3,-4,4),(3,17,4,-4),(17,17,-4,-4)):
            path.moveTo(x,y+dy);path.lineTo(x,y);path.lineTo(x+dx,y)
        path.moveTo(6,8);path.lineTo(14,8);path.moveTo(6,12);path.lineTo(12,12)
    elif name=='파레트':
        p.drawRect(QRectF(3,4,6,8));p.drawRect(QRectF(11,4,6,8));path.moveTo(2,15);path.lineTo(18,15)
        for x in (4,10,16):path.moveTo(x,15);path.lineTo(x,18)
    elif name=='마감·정산':
        p.drawRoundedRect(QRectF(4,2,12,16),1,1)
        for y in (6,10,14):path.moveTo(7,y);path.lineTo(13,y)
    elif name=='일정·업무':
        p.drawRoundedRect(QRectF(3,4,14,14),2,2);path.moveTo(3,8);path.lineTo(17,8)
        for x in (7,13):path.moveTo(x,2);path.lineTo(x,6)
        p.drawRect(QRectF(7,11,2,2));p.drawRect(QRectF(12,11,2,2))
    elif name=='기준정보':
        p.drawEllipse(QRectF(3,3,14,5));path.moveTo(3,5);path.lineTo(3,15);path.cubicTo(3,19,17,19,17,15);path.lineTo(17,5);p.drawArc(QRectF(3,8,14,5),180*16,180*16)
    elif name=='search':
        p.drawEllipse(QRectF(3,3,10,10));path.moveTo(12,12);path.lineTo(17,17)
    else:
        p.drawEllipse(QRectF(4,4,12,12));p.drawEllipse(QRectF(8,8,4,4))
        for x,y,u,v in ((10,1,10,4),(10,16,10,19),(1,10,4,10),(16,10,19,10)):
            path.moveTo(x,y);path.lineTo(u,v)
    p.drawPath(path);p.end();return QIcon(pix)

class CalmDelegate(QStyledItemDelegate):
    """Read-only paint policy; does not rewrite row data or business states."""
    def colors(self,index,selected=False,hover=False):
        brush=index.data(Qt.ItemDataRole.BackgroundRole);bg=P['surface'];fg=P['text'];semantic='normal'
        if brush is not None and brush.style()!=Qt.BrushStyle.NoBrush:
            color=brush.color();hexcolor=color.name().lower()
            if index.data(Qt.ItemDataRole.UserRole)=='aj-adjusted':
                base=QColor(P['surface']);a=color.alphaF();bg=QColor(round(color.red()*a+base.red()*(1-a)),round(color.green()*a+base.green()*(1-a)),round(color.blue()*a+base.blue()*(1-a))).name();semantic='adjusted'
            elif hexcolor in ('#4d4329','#413a28'):
                bg=P['warning_bg'];fg=P['warning_text'];semantic='warning'
            elif hexcolor in ('#343b47','#2e323b'):
                bg=P['complete_bg'];fg='#B8C0CF';semantic='complete'
            elif hexcolor=='#2b3039':bg='#272B33';fg='#ABB4C4';semantic='cancelled'
            elif hexcolor=='#22364a':bg='#23303F';semantic='active'
            else:bg=color.name()
        if selected and semantic=='normal':bg=P['selected']
        elif hover and not selected:
            base=QColor(bg);bg=QColor(min(255,base.red()+8),min(255,base.green()+8),min(255,base.blue()+9)).name()
        return bg,fg,semantic
    def paint(self,painter,option,index):
        selected=bool(option.state&QStyle.StateFlag.State_Selected)
        table=self.parent();hover=table.property('styleHoverRow')==index.row()
        bg,fg,_=self.colors(index,selected,hover)
        painter.save();painter.fillRect(option.rect,QColor(bg));painter.setPen(QColor(P['divider']))
        painter.drawLine(option.rect.bottomLeft(),option.rect.bottomRight())
        if selected:
            painter.setPen(QPen(QColor(P['blue']),1));painter.drawLine(option.rect.topLeft(),option.rect.topRight());painter.drawLine(option.rect.bottomLeft(),option.rect.bottomRight())
            if index.column()==0:painter.fillRect(option.rect.x(),option.rect.y(),3,option.rect.height(),QColor(P['blue']))
        area=option.rect.adjusted(12,7,-12,-7);text=str(index.data() or '')
        align=index.data(Qt.ItemDataRole.TextAlignmentRole)
        align=Qt.AlignmentFlag(align) if align is not None else Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter
        opt=QTextOption();opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere);opt.setAlignment(align&~Qt.AlignmentFlag.AlignVCenter)
        layout=QTextLayout(text.replace('\n','\u2028'),option.font);layout.setTextOption(opt);layout.beginLayout();lines=[];height=0
        while True:
            line=layout.createLine()
            if not line.isValid():break
            line.setLineWidth(area.width())
            if height+line.height()>area.height()+.1:break
            line.setPosition(QPoint(0,round(height)));lines.append(line);height+=line.height()
        layout.endLayout();painter.setFont(option.font);painter.setPen(QColor(fg))
        if not lines:
            painter.drawText(area,align,option.fontMetrics.elidedText(text,Qt.TextElideMode.ElideRight,area.width()))
        else:
            offset=QPoint(area.x(),round(area.y()+max(0,(area.height()-height)/2)))
            for i,line in enumerate(lines):
                if i==len(lines)-1 and line.textStart()+line.textLength()<len(text):
                    remaining=text[line.textStart():].replace('\n',' ')
                    rect=area.adjusted(0,round(max(0,(area.height()-height)/2)+line.y()),0,0);rect.setHeight(round(line.height()))
                    painter.drawText(rect,align,option.fontMetrics.elidedText(remaining,Qt.TextElideMode.ElideRight,rect.width()))
                else:line.draw(painter,offset)
        painter.restore()

class SkinFilter(QObject):
    def eventFilter(self,obj,event):
        if obj.property('styleTableViewport'):
            table=obj.parentWidget()
            if event.type()==QEvent.Type.MouseMove:
                hovered=table.indexAt(event.position().toPoint()).row()
                if table.property('styleHoverRow')!=hovered:table.setProperty('styleHoverRow',hovered);obj.update()
            elif event.type()==QEvent.Type.Leave:table.setProperty('styleHoverRow',-1);obj.update()
        if obj.property('styleCalendarCell') and event.type()==QEvent.Type.Paint:
            p=QPainter(obj);p.setRenderHint(QPainter.RenderHint.Antialiasing)
            chosen=obj.day==self.parent().schedule_date.date().toPython();hover=obj.underMouse()
            p.setBrush(QColor('#242E40' if chosen else P['surface']));p.setPen(QPen(QColor(P['blue'] if chosen else '#59677C' if hover else P['divider']),2 if chosen else 1));p.drawRoundedRect(QRectF(obj.rect()).adjusted(1,1,-1,-1),6,6)
            if obj.hasFocus():
                p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(P['focus']),1,Qt.PenStyle.DashLine));p.drawRoundedRect(QRectF(obj.rect()).adjusted(4,4,-4,-4),4,4)
            f=QFont(obj.font());f.setPixelSize(14);f.setBold(chosen);p.setFont(f);p.setPen(QColor(P['blue'] if chosen else P['muted']));p.drawText(12,24,str(obj.day.day))
            f.setBold(False);p.setFont(f);y=34
            for title in obj.titles[:2]:
                p.setBrush(QColor('#2B374B'));p.setPen(Qt.PenStyle.NoPen);p.drawRoundedRect(QRectF(8,y,obj.width()-16,23),4,4)
                p.setPen(QColor('#D8E6FF'));p.drawText(13,y+17,obj.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,max(25,obj.width()-26)));y+=27
            if len(obj.titles)>2:p.setPen(QColor(P['muted']));p.drawText(12,min(obj.height()-8,y+13),'+'+str(len(obj.titles)-2)+'건')
            p.end();return True
        return super().eventFilter(obj,event)

class Surface(round1.Surface):
    def __init__(self):
        self.skin_filter=None;super().__init__();self.skin_filter=SkinFilter(self);self.apply_skin(self)
        self.pages['홈'].setProperty('styleDirection','calm')
    def set_theme(self,theme):self.theme='dark';self.setStyleSheet(stylesheet())
    def documents(self):
        page=super().documents();page.setObjectName('protectedOCR')
        page.setStyleSheet(round1.stylesheet('dark')+round1.EXTRA+'QTabWidget#protectedOCR {background:#171B23;} QLabel[role="warning"] {border:none;} QTabBar::tab {font-weight:400;}')
        return page
    def apply_skin(self,root):
        if self.skin_filter is None:return
        if protected(root):return
        if root is self:
            nav=self.findChild(QFrame,'sidebar')
            nav.layout().setSpacing(6)
            for name,b in self.nav_buttons.items():b.setIcon(icon(name));b.setIconSize(QSize(20,20));b.setFixedHeight(46)
        widgets=[root]+root.findChildren(QWidget)
        for w in widgets:
            if protected(w):continue
            if isinstance(w,QPushButton):
                danger=any(word in w.text() for word in ('삭제','제거','복원 시연','복원 확인'))
                if w.property('danger')!=danger:w.setProperty('danger',danger);w.style().unpolish(w);w.style().polish(w)
            if isinstance(w,QLineEdit) and '검색' in w.placeholderText() and not w.property('searchIconAdded'):
                w.addAction(icon('search'),QLineEdit.ActionPosition.LeadingPosition);w.setProperty('searchIconAdded',True)
            if isinstance(w,QLineEdit):
                palette=w.palette();palette.setColor(QPalette.ColorRole.PlaceholderText,QColor('#9EAABE'));w.setPalette(palette)
            if isinstance(w,QPlainTextEdit) and w.isReadOnly():w.document().setDocumentMargin(12)
            if isinstance(w,QTableWidget):
                if not isinstance(w.itemDelegate(),CalmDelegate):w.setItemDelegate(CalmDelegate(w));w.setMouseTracking(True);w.viewport().setMouseTracking(True);w.viewport().setProperty('styleTableViewport',True);w.viewport().installEventFilter(self.skin_filter)
                was_blocked=w.blockSignals(True)
                for col in range(w.columnCount()):
                    head=w.horizontalHeaderItem(col)
                    numeric=head is not None and any(x in head.text() for x in ('수량','박스','단가','합계','운임','잔량','장수'))
                    # Mixed type/quantity and semantic status columns retain their text alignment.
                    if head is not None and ('유형' in head.text() or '정보' in head.text()):numeric=False
                    a=Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if numeric else Qt.AlignmentFlag.AlignLeft)
                    if head:head.setTextAlignment(a)
                    for row in range(w.rowCount()):
                        item=w.item(row,col)
                        if item:item.setTextAlignment(a);item.setToolTip(item.text())
                w.blockSignals(was_blocked)
            if isinstance(w,round1.CalendarCell) and not w.property('styleCalendarCell'):
                w.setProperty('styleCalendarCell',True);w.installEventFilter(self.skin_filter)
        root.update()
    def navigate(self,key,*,force=False):
        super().navigate(key,force=force)
        if hasattr(self,'pages') and key in self.pages:self.apply_skin(self.pages[key])
    def open_editor(self,kind):super().open_editor(kind);self.apply_skin(self.active_editor) if self.active_editor else None
    def return_editor(self):super().return_editor();self.apply_skin(self.stack.currentWidget())
    def prompt(self,*args,**kwargs):
        d=super().prompt(*args,**kwargs)
        if d:self.apply_skin(d)
        return d
    def open_custom(self,d,callback):self.apply_skin(d);super().open_custom(d,callback)
    def refresh_lists(self,*args):
        super().refresh_lists(*args)
        if hasattr(self,'month_table'):self.apply_skin(self.month_table);self.apply_skin(self.day_table)
    def refresh_month(self):super().refresh_month();self.apply_skin(self.calendar_views.widget(0))
    def refresh_week(self,*args):super().refresh_week(*args);self.apply_skin(self.week_table)
    def add_todo(self,*args):super().add_todo(*args);self.apply_skin(self.todo_entries)
    def resize_items(self,count):super().resize_items(count);self.apply_skin(self.item_table)

class Window(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 디자인 스타일 검토 시제품');self.setStyleSheet(stylesheet())
        self.surface=Surface();central=QWidget();v=QVBoxLayout(central);v.setContentsMargins(8,8,8,8)
        v.addWidget(round1.label('디자인 검토용 · 합성 자료 · 실제 업무 미연결 · N04/라이트 보류 · 배차/증빙 역할 미확정','muted'))
        viewport=QScrollArea();viewport.setWidget(self.surface);viewport.setWidgetResizable(False);v.addWidget(viewport,1);self.setCentralWidget(central);self.resize(1500,950)
    def closeEvent(self,event):
        if self.surface.editor_dirty:event.ignore();self.surface.ask_leave(self.close)
        elif self.surface.comment_dirty:
            event.ignore();self.surface.prompt('미저장 코멘트','코멘트를 저장한 뒤 닫을까요?',(('계속 편집','continue'),('저장하고 이동','save')),lambda choice:(self.surface.save_comment(),self.close()) if choice=='save' else None)
        else:event.accept()

def main():
    app=QApplication.instance() or QApplication([]);f=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf');app.setFont(QFont(QFontDatabase.applicationFontFamilies(f)[0],11))
    window=Window();window.show();return app.exec()

if __name__=='__main__':raise SystemExit(main())
