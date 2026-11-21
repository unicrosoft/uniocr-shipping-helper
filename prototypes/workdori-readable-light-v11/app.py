"""v1.1 representative eight-screen UI only. No product/DB/settings imports."""
import importlib.util,sys
from functools import lru_cache
from pathlib import Path
HERE=Path(__file__).resolve().parent
PREVIOUS=HERE.parent/'workdori-readable-light-v1'
sys.path.insert(0,str(PREVIOUS))
spec=importlib.util.spec_from_file_location('readability_v10',PREVIOUS/'app.py')
base=importlib.util.module_from_spec(spec);sys.modules[spec.name]=base;spec.loader.exec_module(base)
from grid_tokens import COLORS as C,GRID,stylesheet
prior=base.prior;SCREENS=base.SCREENS
from PySide6.QtCore import Qt,QPoint,QPointF,QRect,QEvent
from PySide6.QtGui import (QFont,QFontDatabase,QFontMetricsF,QTextLayout,QTextOption,QPainter,QColor,QPen)
from PySide6.QtWidgets import (QApplication,QWidget,QPushButton,QPlainTextEdit,QTableWidget,
    QVBoxLayout,QHBoxLayout,QGridLayout,QFormLayout,QLayout,QStyle,QStyleOptionViewItem)

@lru_cache(maxsize=2048)
def text_plan(text,font_string,width,height,alignment):
    """Reserve semibold geometry for BOTH states, so selecting never rewraps text."""
    font=QFont();font.fromString(font_string);font.setWeight(QFont.Weight.DemiBold)
    metrics=QFontMetricsF(font);opt=QTextOption();opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout=QTextLayout(text.replace('\n','\u2028'),font);layout.setTextOption(opt);layout.beginLayout()
    ranges=[];total=0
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

class GridDelegate(base.ReadableDelegate):
    @staticmethod
    def paint_font(option,selected):
        f=QFont(option.font);f.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Normal);return f
    def colors(self,index,selected=False,hover=False):
        bg,fg,kind=super().colors(index,selected,hover)
        brush=index.data(Qt.ItemDataRole.BackgroundRole)
        if brush is not None:
            name=brush.color().name().lower()
            # Legacy fixture brushes still represent the same existing states.
            if name in ('#fff3c4',C['warning_bg'].lower()):return C['warning_bg'],C['warning'],'warning'
            if name in ('#e7e9ee',C['success_bg'].lower()):return C['success_bg'],C['success'],'complete'
        return bg,fg,kind
    def plan(self,index,option):
        a=index.data(Qt.ItemDataRole.TextAlignmentRole) or int(Qt.AlignmentFlag.AlignLeft)
        return text_plan(str(index.data() or ''),option.font.toString(),max(1,option.rect.width()-32),max(1,option.rect.height()-16),int(a))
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

def visible_branch(w,root):
    # Hidden tabs are outside the eight representative views being adjusted.
    return w is root or w.isVisibleTo(root)

from workdori_ui.layout import normalize_layout

class GridFilter(base.ReviewFilter):
    def paint_calendar(self,w):
        p=QPainter(w);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected=w.day==w.window_surface.schedule_date.date().toPython();today=w.day==prior.TODAY
        other=w.day.month!=w.window_surface.schedule_date.date().month()
        p.setBrush(QColor(C['selected'] if selected else C['auxiliary'] if other else C['surface']))
        p.setPen(QPen(QColor(C['blue'] if selected else C['control']),3 if selected else 1));p.drawRoundedRect(w.rect().adjusted(2,2,-2,-2),5,5)
        f=QFont(w.font());f.setPixelSize(18);f.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Normal);p.setFont(f)
        p.setPen(QColor(C['helper'] if other else C['text']))
        caption=str(w.day.day)+(' 오늘' if today else '')+(' 선택' if selected else '')
        available=max(1,(w.height()-32)//24);shown=min(2,available,len(w.titles));hidden=len(w.titles)-shown
        p.drawText(QRect(8,4,w.width()-(48 if hidden else 16),24),Qt.AlignmentFlag.AlignVCenter,caption)
        if hidden:
            f.setPixelSize(16);p.setFont(f);p.drawText(QRect(w.width()-44,4,36,24),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,'+'+str(hidden))
        if today:p.setPen(QPen(QColor(C['blue']),2));p.drawLine(8,29,min(w.width()-8,72),29)
        f.setPixelSize(16);f.setWeight(QFont.Weight.Normal);p.setFont(f)
        for i,title in enumerate(w.titles[:shown]):
            r=QRect(8,32+i*24,w.width()-16,24);p.fillRect(r,QColor(C['selected']));p.setPen(QColor(C['text']))
            p.drawText(r.adjusted(4,0,-4,0),Qt.AlignmentFlag.AlignVCenter,p.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,max(1,r.width()-8)))
        if w.hasFocus():
            p.setPen(QPen(QColor(C['blue']),1,Qt.PenStyle.DashLine));p.setBrush(Qt.BrushStyle.NoBrush);p.drawRect(w.rect().adjusted(6,6,-6,-6))
        p.end()

class Surface(base.Surface):
    def __init__(self):
        self._grid_ready=False
        super().__init__()
        self._grid_ready=True
        self.grid_filter=GridFilter(self)
        for w in self.findChildren(prior.CalendarCell):
            w.removeEventFilter(self.review_filter);w.installEventFilter(self.grid_filter)
        main=self.stack.parentWidget();main.layout().setContentsMargins(32,24,32,16);main.layout().setSpacing(16)
        for lab in self.findChildren(base.QLabel):
            if '고가시성 라이트 v1.0' in lab.text():lab.setText(lab.text().replace('v1.0','v1.1'))
        self.apply_grid(self)
    def set_theme(self,theme):self.theme='light';self.setStyleSheet(stylesheet())
    def apply_grid(self,root):
        if not self._grid_ready or root is None:return
        for w in [root,*root.findChildren(QWidget)]:
            if not visible_branch(w,root):continue
            normalize_layout(w)
            if isinstance(w,QPushButton):
                if w.property('role')=='navigation':w.setFixedHeight(56)
                elif not isinstance(w,prior.CalendarCell):w.setMinimumHeight(48)
            if isinstance(w,QPlainTextEdit) and w.document().documentMargin()!=16:
                blocked=w.blockSignals(True);w.document().setDocumentMargin(16);w.blockSignals(blocked)
            if isinstance(w,QTableWidget):
                if not isinstance(w.itemDelegate(),GridDelegate):w.setItemDelegate(GridDelegate(w))
                w.horizontalHeader().setFixedHeight(64);w.verticalHeader().setDefaultSectionSize(max(80,8*round(w.verticalHeader().defaultSectionSize()/8)))
            if isinstance(w,prior.CalendarCell):
                w.removeEventFilter(self.review_filter);w.installEventFilter(self.grid_filter)
        root.update()
    def apply_skin(self,root):
        super().apply_skin(root)
        if getattr(self,'_grid_ready',False):self.apply_grid(root)
    def resize_items(self,count):
        super().resize_items(count)
        if getattr(self,'_grid_ready',False):
            for col,width in ((1,168),(2,128),(3,96),(4,192)):self.item_table.setColumnWidth(col,width)
    def show_screen(self,code):
        super().show_screen(code);self.apply_grid(self)
        if self.active_editor and code=='N05':
            self.item_table.setMinimumHeight(256)
            for col,width in ((1,168),(2,128),(3,96),(4,192)):self.item_table.setColumnWidth(col,width)

class Window(base.Window):
    def __init__(self):
        # The preceding window structure, but this isolated v1.1 surface.
        base.QMainWindow.__init__(self);self.setWindowTitle('업무돌이 · 대표 8화면 공통 규칙 v1.1')
        self.surface=Surface();container=QWidget();v=QVBoxLayout(container)
        choose=base.QComboBox();choose.addItems([k+' · '+val[1] for k,val in SCREENS.items()]);choose.currentTextChanged.connect(lambda t:self.surface.show_screen(t.split(' · ')[0]))
        v.addWidget(choose);area=base.QScrollArea();area.setWidget(self.surface);v.addWidget(area,1);self.setCentralWidget(container);self.resize(1500,950)

def main():
    app=QApplication.instance() or QApplication([]);fid=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf')
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgunbd.ttf');app.setFont(QFont(QFontDatabase.applicationFontFamilies(fid)[0],12))
    w=Window();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
