"""Read-only table/list rendering; never decides workflow status or changes data."""
from functools import lru_cache
from PySide6.QtCore import Qt,QPointF,QObject,QEvent
from PySide6.QtGui import QColor,QFont,QFontMetricsF,QTextLayout,QTextOption,QPen
from PySide6.QtWidgets import QStyledItemDelegate,QStyle
from .theme import COLORS as C
from .assets import tabular

@lru_cache(maxsize=2048)
def font_plan(text,font_string,width,height,alignment):
    # QFont.toString does not preserve OpenType features, so restore tnum here.
    font=QFont();font.fromString(font_string);font.setWeight(QFont.Weight.DemiBold);font=tabular(font)
    metrics=QFontMetricsF(font);opt=QTextOption();opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout=QTextLayout(text.replace('\n','\u2028'),font);layout.setTextOption(opt);layout.beginLayout();ranges=[];total=0
    while True:
        line=layout.createLine()
        if not line.isValid():break
        line.setLineWidth(max(1,width))
        if total+line.height()>height+.1:break
        ranges.append((line.textStart(),line.textLength(),line.height()));total+=line.height()
    layout.endLayout()
    if not ranges:ranges=[(0,len(text),metrics.height())];total=metrics.height()
    y=max(0,(height-total)/2);plan=[]
    for i,(start,length,line_height) in enumerate(ranges):
        part=text[start:start+length].replace('\n',' ').rstrip()
        if i==len(ranges)-1 and start+length<len(text):part=text[start:].replace('\n',' ')
        part=metrics.elidedText(part,Qt.TextElideMode.ElideRight,max(1,int(width)))
        reserve=metrics.horizontalAdvance(part)
        x=max(0,width-reserve) if alignment&int(Qt.AlignmentFlag.AlignRight) else max(0,(width-reserve)/2) if alignment&int(Qt.AlignmentFlag.AlignHCenter) else 0
        plan.append((x,y+metrics.ascent(),part));y+=line_height
    return tuple(plan)


# Caller-owned visual roles, never a computed workflow status.
STATUS_ROLE=int(Qt.ItemDataRole.UserRole)+527

class RowDelegate(QStyledItemDelegate):
    def colors(self,index,selected=False,hover=False):
        roles={'warning':('warning_bg','warning'),'complete':('success_bg','success'),
            'info':('info_bg','info'),'danger':('danger_bg','danger'),
            'waiting':('waiting_bg','waiting'),'cancelled':('cancelled_bg','cancelled')}
        role=index.data(STATUS_ROLE);brush=index.data(Qt.ItemDataRole.BackgroundRole)
        foreground=index.data(Qt.ItemDataRole.ForegroundRole);bg=C['surface'];fg=C['text'];kind='normal'
        if brush is not None and brush.style()!=Qt.BrushStyle.NoBrush:bg=brush.color().name();kind='custom'
        elif isinstance(role,str) and role in roles:
            background,text=roles[role];bg=C[background];fg=C[text];kind=role
        if foreground is not None and foreground.style()!=Qt.BrushStyle.NoBrush:fg=foreground.color().name()
        if selected and kind=='normal':bg=C['selected']
        elif hover and not selected and kind=='normal':bg=C['auxiliary']
        return bg,fg,kind
    @staticmethod
    def paint_font(option,selected):
        f=QFont(option.font);f.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Normal);return tabular(f)
    def plan(self,index,option):
        a=index.data(Qt.ItemDataRole.TextAlignmentRole) or int(Qt.AlignmentFlag.AlignLeft)
        return font_plan(str(index.data() or ''),option.font.toString(),max(1,option.rect.width()-32),max(1,option.rect.height()-16),int(a))
    def paint(self,painter,option,index):
        selected=bool(option.state&QStyle.StateFlag.State_Selected)
        hover=self.parent().property('styleHoverRow')==index.row();bg,fg,_=self.colors(index,selected,hover)
        painter.save();painter.setClipRect(option.rect);painter.fillRect(option.rect,QColor(bg))
        painter.setPen(QColor(C['line']));painter.drawLine(option.rect.bottomLeft(),option.rect.bottomRight())
        if selected:
            painter.setPen(QPen(QColor(C['blue']),1));painter.drawLine(option.rect.topLeft(),option.rect.topRight());painter.drawLine(option.rect.bottomLeft(),option.rect.bottomRight())
            if index.column()==0:painter.fillRect(option.rect.x(),option.rect.y(),3,option.rect.height(),QColor(C['blue']))
        painter.setFont(self.paint_font(option,selected));painter.setPen(QColor(fg))
        for x,y,text in self.plan(index,option):painter.drawText(QPointF(option.rect.x()+16+x,option.rect.y()+8+y),text)
        painter.restore()

class TableHover(QObject):
    def __init__(self,view):
        super().__init__(view);self.view=view;view.viewport().installEventFilter(self)
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.MouseMove:
            self.view.setProperty('styleHoverRow',self.view.indexAt(event.position().toPoint()).row());self.view.viewport().update()
        elif event.type()==QEvent.Type.Leave:
            self.view.setProperty('styleHoverRow',None);self.view.viewport().update()
        return False
