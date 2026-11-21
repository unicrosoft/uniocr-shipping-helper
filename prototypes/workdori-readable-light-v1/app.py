"""Eight-screen high-visibility LIGHT review; synthetic, in-memory and isolated."""
import importlib.util
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'workdori-style-v1'
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('prior_dark_review',OLD/'app.py')
dark=importlib.util.module_from_spec(spec);sys.modules[spec.name]=dark;spec.loader.exec_module(dark)
prior=dark.round1
from light_tokens import COLORS as C,stylesheet
from PySide6.QtCore import Qt,QObject,QEvent,QRect,QSize
from PySide6.QtGui import QColor,QFont,QFontDatabase,QPainter,QPen,QPalette
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QLineEdit,QPlainTextEdit,
    QTableWidget,QHeaderView,QComboBox,QCheckBox,QFrame,QMainWindow,QVBoxLayout,QScrollArea,QSizePolicy)

# Only the imported painter's visual tokens, local to this separate review process.
# The preceding prototype files and data are never rewritten.
dark.P={**dark.P,'surface':C['surface'],'text':C['text'],'divider':C['line'],'blue':C['blue']}
SCREENS={'N01':('홈','홈'),'N02':('출고','출고 조회'),'N05':('출고','출고 등록'),
    'N08':('파레트','AJ 전표 목록'),'N10':('파레트','KPP 관리'),'N11':('마감·정산','마감·정산'),
    'N12':('일정·업무','달력·할 일'),'N16':('기준정보','거래처 관리')}

class ReadableDelegate(dark.CalmDelegate):
    def paint(self,painter,option,index):
        painter.save();painter.setClipRect(option.rect);super().paint(painter,option,index);painter.restore()
    def colors(self,index,selected=False,hover=False):
        brush=index.data(Qt.ItemDataRole.BackgroundRole);bg=C['surface'];fg=C['text'];kind='normal'
        if brush is not None and brush.style()!=Qt.BrushStyle.NoBrush:
            color=brush.color();name=color.name().lower()
            if index.data(Qt.ItemDataRole.UserRole)=='aj-adjusted':
                a=color.alphaF();bg=QColor(round(color.red()*a+255*(1-a)),round(color.green()*a+255*(1-a)),round(color.blue()*a+255*(1-a))).name();kind='adjusted'
            elif name in ('#4d4329','#413a28'):bg=C['warning_bg'];fg=C['warning'];kind='warning'
            elif name in ('#343b47','#2e323b'):bg=C['success_bg'];fg=C['success'];kind='complete'
            elif name=='#2b3039':bg=C['cancelled_bg'];fg=C['cancelled'];kind='cancelled'
            elif name=='#22364a':bg=C['info_bg'];fg=C['info'];kind='active'
        if selected and kind=='normal':bg=C['selected']
        elif hover and not selected and kind=='normal':bg='#F1F5F9'
        return bg,fg,kind

class ReviewFilter(QObject):
    def eventFilter(self,obj,event):
        if obj.property('reviewTable'):
            t=obj.parentWidget()
            if event.type()==QEvent.Type.MouseMove:
                t.setProperty('styleHoverRow',t.indexAt(event.position().toPoint()).row());obj.update()
            elif event.type()==QEvent.Type.Leave:t.setProperty('styleHoverRow',-1);obj.update()
        if obj.property('readableCalendar') and event.type()==QEvent.Type.Paint:
            self.paint_calendar(obj);return True
        return False
    def paint_calendar(self,w):
        p=QPainter(w);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected=w.day==w.window_surface.schedule_date.date().toPython();today=w.day==prior.TODAY
        other=w.day.month!=w.window_surface.schedule_date.date().month()
        p.setBrush(QColor(C['selected'] if selected else '#F1F5F9' if other else '#FFFFFF'))
        p.setPen(QPen(QColor(C['blue'] if selected else '#718096'),3 if selected else 1));p.drawRoundedRect(w.rect().adjusted(2,2,-2,-2),5,5)
        f=QFont(w.font());f.setPixelSize(18);f.setBold(True);p.setFont(f)
        p.setPen(QColor(C['helper'] if other else C['text']))
        caption=str(w.day.day)+(' 오늘' if today else '')+(' 선택' if selected else '')
        p.drawText(QRect(10,6,w.width()-(54 if len(w.titles)>2 else 20),27),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,caption)
        if len(w.titles)>2:
            f.setPixelSize(16);p.setFont(f);p.drawText(QRect(w.width()-48,6,38,27),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,'+'+str(len(w.titles)-2))
        if today:
            p.setPen(QPen(QColor(C['blue']),2));p.drawLine(10,33,min(w.width()-10,76),33)
        f.setPixelSize(16);f.setBold(False);p.setFont(f)
        for i,title in enumerate(w.titles[:2]):
            rect=QRect(8,39+i*25,w.width()-16,23)
            p.fillRect(rect,QColor('#E8F0FF'));p.setPen(QColor('#182230'))
            p.drawText(rect.adjusted(5,0,-5,0),Qt.AlignmentFlag.AlignVCenter,p.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,rect.width()-10))
        if w.hasFocus():
            p.setPen(QPen(QColor(C['blue']),1,Qt.PenStyle.DashLine));p.setBrush(Qt.BrushStyle.NoBrush);p.drawRect(w.rect().adjusted(6,6,-6,-6))
        p.end()

class Surface(prior.Surface):
    def __init__(self):
        self.review_filter=None
        super().__init__()
        self.review_filter=ReviewFilter(self)
        # These two pages are deliberately outside this eight-screen review.
        for key in ('문서 인식','설정'):
            self.nav_buttons[key].setEnabled(False)
            self.nav_buttons[key].setToolTip('이번 8개 대표 화면 검토 대상이 아닙니다. 기존 제품 기능은 그대로 유지됩니다.')
        for lab in self.findChildren(QLabel):
            if lab.text().startswith('UI 시제품 v0.2'):
                lab.setText('디자인 검토용 · 합성 자료 · 실제 업무 미연결  |  고가시성 라이트 v1.0 · 1920 × 1080')
        self.apply_skin(self)
    def set_theme(self,theme):
        self.theme='light';self.setStyleSheet(stylesheet())
    def apply_skin(self,root):
        if self.review_filter is None or root is None:return
        for w in [root,*root.findChildren(QWidget)]:
            if isinstance(w,QLabel) and '−' in w.text():
                original=w.text();w.setText(original.replace('−','-'));w.setToolTip(original)
            if isinstance(w,QPushButton):
                if w.property('role')=='navigation':w.setFixedHeight(54);w.setIcon(dark.icon(w.text(),C['helper']));w.setIconSize(QSize(24,24))
                elif w.objectName() in ('help','closeDialog'):w.setFixedSize(48,48)
                elif not isinstance(w,prior.CalendarCell):w.setMinimumHeight(48)
                if w.text() in ('삭제','선택 품목 삭제'):w.setProperty('danger',True)
            if isinstance(w,(QLineEdit,QComboBox)):
                w.setMinimumHeight(48)
                if isinstance(w,QLineEdit):
                    pal=w.palette();pal.setColor(QPalette.ColorRole.PlaceholderText,QColor('#475467'));w.setPalette(pal)
                    w.setToolTip(w.text() or w.placeholderText())
            if isinstance(w,QPlainTextEdit) and w.document().documentMargin()!=14:
                blocked=w.blockSignals(True);w.document().setDocumentMargin(14);w.blockSignals(blocked)
            if isinstance(w,QTableWidget):
                w.setItemDelegate(ReadableDelegate(w));w.setMouseTracking(True);w.viewport().setMouseTracking(True)
                if not w.viewport().property('reviewTable'):
                    w.viewport().setProperty('reviewTable',True);w.viewport().installEventFilter(self.review_filter)
                w.horizontalHeader().setMinimumHeight(50)
                w.verticalHeader().setDefaultSectionSize(max(76,w.verticalHeader().defaultSectionSize()))
                blocked=w.blockSignals(True)
                for col in range(w.columnCount()):
                    head=w.horizontalHeaderItem(col)
                    numeric=bool(head) and any(s in head.text() for s in ('수량','単価','단가','합계','운임','잔량','장수')) and not any(s in head.text() for s in ('유형','정보','상태'))
                    a=Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if numeric else Qt.AlignmentFlag.AlignLeft)
                    if head:head.setTextAlignment(a)
                    for r in range(w.rowCount()):
                        it=w.item(r,col)
                        if it:it.setTextAlignment(a);it.setToolTip(it.text())
                w.blockSignals(blocked)
            if isinstance(w,prior.CalendarCell) and not w.property('readableCalendar'):
                w.setStyleSheet('');w.setProperty('readableCalendar',True);w.window_surface=self;w.installEventFilter(self.review_filter)
        root.update()
    def navigate(self,key,*,force=False):
        super().navigate(key,force=force)
        if hasattr(self,'pages') and key in self.pages:self.apply_skin(self.pages[key])
    def home(self):
        p=super().home()
        for lab in p.findChildren(QLabel):
            if lab.text().startswith('진행 중 · 블루'):
                lab.setText('진행 · 파랑   증빙 확인 · 노랑   완료 · 초록   취소 · 회색   |   ★ 긴급')
        return p
    def open_editor(self,kind):
        super().open_editor(kind)
        self.apply_skin(self.active_editor)
        if self.active_editor and kind.startswith('출고'):
            self.item_table.setMinimumHeight(250)
            # Only visual column sizing. The same six fields and raw cell values remain.
            for c,width in ((1,170),(2,130),(3,100),(4,190)):self.item_table.setColumnWidth(c,width)
    def return_editor(self):super().return_editor();self.apply_skin(self.stack.currentWidget())
    def prompt(self,*args,**kwargs):
        d=super().prompt(*args,**kwargs)
        if d:d.resize(max(800,d.width()),max(320,d.height()));self.apply_skin(d)
        return d
    def open_custom(self,d,callback):self.apply_skin(d);super().open_custom(d,callback)
    def refresh_lists(self,*args):
        super().refresh_lists(*args)
        if hasattr(self,'month_table'):self.apply_skin(self.month_table);self.apply_skin(self.day_table)
    def refresh_aj(self):super().refresh_aj();self.apply_skin(self.aj_table)
    def filter_customers(self):super().filter_customers();self.apply_skin(self.customer_table)
    def refresh_month(self):
        super().refresh_month()
        if hasattr(self,'calendar_views'):self.apply_skin(self.calendar_views.widget(0))
    def add_todo(self,*args):
        super().add_todo(*args)
        if hasattr(self,'todo_entries'):
            for frame in self.todo_entries.findChildren(QFrame):
                if frame.objectName()=='panel':frame.setMaximumHeight(16777215);frame.setMinimumHeight(144)
            self.apply_skin(self.todo_entries)
    def resize_items(self,count):
        super().resize_items(count);self.apply_skin(self.item_table)
    def show_screen(self,code):
        nav,_=SCREENS[code];self.navigate(nav)
        if self.editor_dirty:return
        if code=='N02':self.shipping_tabs.setCurrentIndex(0)
        elif code=='N05':self.open_editor('출고 등록')
        elif code in ('N08','N10'):self.pages['파레트'].setCurrentIndex(0 if code=='N08' else 1)
        elif code=='N12':self.pages['일정·업무'].setCurrentIndex(0);self.calendar_views.setCurrentIndex(0)
        elif code=='N16':self.pages['기준정보'].setCurrentIndex(0)
        self.page_title.setText(SCREENS[code][1]);self.apply_skin(self.stack.currentWidget())

class Window(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 대표 8화면 라이트 디자인 검토')
        self.surface=Surface();container=QWidget();v=QVBoxLayout(container)
        choose=QComboBox();choose.addItems([k+' · '+val[1] for k,val in SCREENS.items()]);choose.currentTextChanged.connect(lambda t:self.surface.show_screen(t.split(' · ')[0]))
        v.addWidget(choose);viewport=QScrollArea();viewport.setWidget(self.surface);v.addWidget(viewport,1)
        self.setCentralWidget(container);self.resize(1500,950)
    def closeEvent(self,event):
        if self.surface.editor_dirty:event.ignore();self.surface.ask_leave(self.close)
        else:event.accept()

def main():
    app=QApplication.instance() or QApplication([])
    font_id=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf')
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0],12))
    w=Window();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
