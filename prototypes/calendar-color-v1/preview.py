"""Review-only color layer over current calendar UI. No SQLite or network."""
from pathlib import Path
from dataclasses import replace
from argparse import ArgumentParser
import os,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
for key in ('LOCALAPPDATA','APPDATA','TEMP','TMP'):
    p=ROOT/'.local/calendar-color-v1/profile'/key;p.mkdir(parents=True,exist_ok=True);os.environ[key]=str(p)
def isolate(event,args):
    if event in ('sqlite3.connect','socket.connect','socket.bind'):
        raise PermissionError('Color UI prototype does not open databases or network.')
sys.addaudithook(isolate)
sys.path.insert(0,str(ROOT/'src/uni_ocr'))
import _uni_ui_library
from PySide6.QtCore import Qt,QDate,QRect,QRectF,QSignalBlocker
from PySide6.QtGui import QColor,QFont,QFontDatabase,QPen,QPainter,QTextCursor,QTextCharFormat
from PySide6.QtWidgets import QApplication,QWidget,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,QButtonGroup,QStyle,QFormLayout
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
from work_calendar.rules import Event,CalendarError,dates
from work_calendar.store import Occurrence
from work_calendar.views import OccurrenceDelegate,CalendarMonthDelegate
from uni_ui.workspace import THEMES
PALETTE=[('yellow','노랑','#F4D76B'),('pink','분홍','#F0A5BC'),('blue','파랑','#8DBBF3'),('green','초록','#9CD8B1'),('purple','보라','#C1A8EF'),('orange','주황','#F5B889'),('gray','회색','#C3C7D0')]
COLORS={k:v for k,n,v in PALETTE};INK='#202735'
def fonts(app):
    for name in ('malgun.ttf','malgunbd.ttf','segoeui.ttf'):
        p=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/name
        if p.exists():QFontDatabase.addApplicationFont(str(p))
    f=QFont('Malgun Gothic');f.setPixelSize(14);app.setFont(f)
class SyntheticStore:
    def __init__(self):
        self.rows=[];self.colors={};self.write_attempts=0
        names=['합성 · 매월 자료 확인 및 보고','합성 · 요청 자료와 전달 내용을 빠짐없이 확인하고 원문을 보존하는 긴 일정 제목','합성 · 회의 자료 준비','합성 · 정기 점검','합성 · 제출 자료 확인','합성 · 일정 공유','합성 · 기록 정리']
        for i in range(25):
            e=Event(names[i%7]+('' if i<7 else f' {i+1:02}'),'2026-10-15','합성 본문입니다. 실제 업무 자료가 아닙니다.\n원문·반복·완료 시각은 색상과 별도로 보존합니다.\n'* (35 if i==1 else 2),kind='monthly')
            version=i+1;self.colors[version]=None if i==24 else PALETTE[i%7][0]
            self.rows.append(Occurrence(i+1,version,1,'2026-11-15',e,i in (2,5,8,11,14,17,20,23),'2026-11-15T09:30:00+09:00' if i in (2,5,8,11,14,17,20,23) else ''))
        # Same synthetic series, different display-version window. Real DB is absent.
        self.colors[101]='blue';self.colors[1]='yellow'
    def occurrences(self,first,last):
        out=[]
        for row in self.rows:
            for value in dates(row.event,first,last,missing_day='last_day'):
                if row.series==1 and value>='2026-12-15':r=replace(row,version=101)
                else:r=row
                out.append(replace(r,date=value,done=r.done if value=='2026-11-15' else False,completed_at=r.completed_at if value=='2026-11-15' else ''))
        # Other dates in the selected week, retaining the seven-column board.
        for i in range(6):
            value=f'2026-11-{9+i:02}'
            if first<=value<=last:
                e=Event(f'합성 · 주간 확인 {i+1}',value,'합성 주간 일정입니다.')
                self.colors[200+i]=PALETTE[(i+1)%7][0];out.append(Occurrence(200+i,200+i,1,value,e,i==2,'2026-11-11T10:00:00+09:00' if i==2 else ''))
        return sorted(out,key=lambda r:(r.date,r.series))
    def color(self,row):return COLORS.get(self.colors.get(row.version),COLORS['blue'])
    def key(self,row):return self.colors.get(row.version) or 'blue'
    def blocked(self,*a,**kw):
        self.write_attempts+=1;raise CalendarError('UI 시안입니다. 실제 저장·완료·삭제는 연결하지 않았습니다. 입력은 유지됩니다.')
    add=change=remove=set_done=blocked
class ColorDelegate(OccurrenceDelegate):
    def __init__(self,parent,store):super().__init__(parent);self.store=store
    def paint(self,p,option,index):
        row=index.data(Qt.ItemDataRole.UserRole);theme=self.parent().theme
        p.save();r=option.rect.adjusted(0,1,-1,-1);selected=bool(option.state & QStyle.StateFlag.State_Selected);hover=bool(option.state & QStyle.StateFlag.State_MouseOver)
        p.fillRect(r,QColor(theme.selection if selected else theme.bar if row.done else theme.surface))
        if selected or hover:
            p.setPen(QPen(QColor(theme.accent if selected else theme.muted),2 if selected else 1));p.setBrush(Qt.BrushStyle.NoBrush);p.drawRoundedRect(QRectF(r.adjusted(1,1,-1,-1)),4,4)
        if selected:p.fillRect(QRect(r.x(),r.y(),3,r.height()),QColor(theme.accent))
        q=self.check_rect(r);p.setPen(QPen(QColor(theme.accent if row.done else theme.muted),1.3));p.setBrush(QColor(theme.accent) if row.done else Qt.BrushStyle.NoBrush);p.drawRoundedRect(QRectF(q),4,4)
        if row.done:
            p.setPen(QPen(QColor('#10244B' if theme.name=='dark' else '#FFFFFF'),1.7));p.drawLine(q.x()+4,q.y()+9,q.x()+8,q.y()+13);p.drawLine(q.x()+8,q.y()+13,q.x()+14,q.y()+5)
        t=r.adjusted(38,4,-10,-4);f=QFont('Malgun Gothic');f.setPixelSize(14);f.setStrikeOut(row.done);p.setFont(f)
        lines=self.title_lines(row.event.title,f,max(1,t.width()-8),2 if self.parent().two_lines else 1)
        bg=QRect(t.x(),t.y(),t.width(),18*len(lines)+2);p.fillRect(bg,QColor(self.store.color(row)));p.setPen(QColor(INK))
        for n,line in enumerate(lines):p.drawText(t.x()+4,t.y()+16+n*18,line)
        f.setPixelSize(12);f.setStrikeOut(False);p.setFont(f);p.setPen(QColor(theme.muted))
        from work_calendar.rules import description
        caption=('완료 기록 보존 · ' if row.archived else '완료 · ' if row.done else '')+description(row.event)
        p.drawText(t.x(),t.y()+33+(len(lines)-1)*18,p.fontMetrics().elidedText(caption,Qt.TextElideMode.ElideRight,t.width()));p.restore()
class ColorMonthDelegate(CalendarMonthDelegate):
    def __init__(self,parent,store):super().__init__(parent);self.store=store
    def paint(self,p,option,index):
        super().paint(p,option,index)
        if not self.parent().context:return
        rows=index.data(Qt.ItemDataRole.UserRole+1) or [];pending=[r for r in rows if not r.done];r=option.rect.adjusted(1,1,-1,-1)
        slots=min(3 if r.width()>=140 and r.height()>=122 else 2,max(0,(r.height()-55)//20))
        p.save();f=QFont('Malgun Gothic');f.setPixelSize(13);p.setFont(f)
        for n,row in enumerate(pending[:slots]):
            rect=QRect(r.x()+7,r.y()+34+n*20,r.width()-14,19);p.fillRect(rect,QColor(self.store.color(row)));p.setPen(QColor(INK));text=p.fontMetrics().elidedText(row.event.title,Qt.TextElideMode.ElideRight,max(1,rect.width()-8));p.drawText(rect.x()+4,rect.y()+15,text)
        p.restore()
class Swatch(QPushButton):
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.isChecked():
            p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setPen(QPen(QColor(INK),2.5));p.drawLine(9,16,14,21);p.drawLine(14,21,23,11);p.end()
class ColorEditor(EventEditor):
    def __init__(self,store,day,parent,*,item=None):
        self.color_key=store.key(item) if item else 'blue';self.original_color=self.color_key
        super().__init__(store,day,parent,item=item)
        self.setWindowTitle(('일정 수정' if item else '일정 등록')+' · 색상 시안 / 저장 없음');self.resize(650,750)
        form=self.findChild(QFormLayout);self.palette_widget=QWidget();box=QVBoxLayout(self.palette_widget);box.setContentsMargins(0,0,0,0);box.setSpacing(8)
        row=QHBoxLayout();row.setSpacing(8);self.swatches={};self.group=QButtonGroup(self);self.group.setExclusive(True)
        for key,name,color in PALETTE:
            b=Swatch();b.setFixedSize(32,32);b.setCheckable(True);b.setToolTip(name);b.setAccessibleName('표시 색상 '+name);self.group.addButton(b);self.swatches[key]=b;b.clicked.connect(lambda checked=False,k=key:self.select_color(k));row.addWidget(b)
        row.addStretch();box.addLayout(row);self.color_name=QLabel();box.addWidget(self.color_name);self.preview_label=QLabel();self.preview_label.setWordWrap(True);self.preview_label.setContentsMargins(8,8,8,8);box.addWidget(self.preview_label)
        form.insertRow(4,'표시 색상',self.palette_widget);self.title.textChanged.connect(self.sync_color);self.select_color(self.color_key)
        self.status.setText('UI 시안 · 색상 선택과 미리보기만 동작합니다. 실제 저장은 연결하지 않았습니다.')
    def select_color(self,key):self.color_key=key;self.sync_color()
    def sync_color(self,*_):
        for key,name,color in PALETTE:
            b=self.swatches[key]
            with QSignalBlocker(b):b.setChecked(key==self.color_key)
            b.setText('')
            b.setStyleSheet(f'QPushButton{{background:{color};color:{INK};border:3px solid {self.theme.accent if key==self.color_key else color};border-radius:4px;padding:0;font-weight:700;}} QPushButton:focus{{border:3px solid {self.theme.accent};}}')
        name=next(n for k,n,c in PALETTE if k==self.color_key);self.color_name.setText(name+(' · 기본색 (선택하지 않아도 사용)' if self.color_key=='blue' else '')+' / 중요도·완료와 무관')
        self.preview_label.setText(('✓ 완료 예시 · ' if self.item and self.item.done else '')+(self.title.text() or '일정 제목 미리보기'))
        self.preview_label.setStyleSheet(f'background:{COLORS[self.color_key]};color:{INK};border-radius:4px;font-size:14px;')
    def dirty(self):return super().dirty() or self.color_key!=self.original_color
    def save(self):self.status.setText('UI 시안: 저장하지 않았습니다. 현재 입력과 색상 선택은 창 안에 유지됩니다.')
class ColorPage(CalendarPage):
    def __init__(self,store,*,colored=True,theme='dark'):
        self.color_layer=colored;super().__init__(store);self.setWindowTitle('업무돌이 0.2.27 달력 · 색상 UI 시안 / DB 연결 없음')
        if colored:
            self.month.setItemDelegate(ColorMonthDelegate(self.month,store))
            for listing in self.lists:listing.setItemDelegate(ColorDelegate(listing,store));listing.setMouseTracking(True);listing.viewport().setMouseTracking(True)
        self.date.setDate(QDate(2026,11,15));self.apply_workspace_theme(THEMES[theme]);self.message('UI 시안 · 합성 자료만 표시 / 실제 DB·설정·완료 저장 연결 없음')
    def choose(self,item):
        super().choose(item)
        if not self.color_layer or item is None:return
        color=self.store.color(item)
        for detail in self.detail_panels:
            c=QTextCursor(detail.document.document());c.setPosition(0);c.setPosition(len(item.event.title),QTextCursor.MoveMode.KeepAnchor);fmt=QTextCharFormat();fmt.setForeground(QColor(INK));fmt.setBackground(QColor(color));c.mergeCharFormat(fmt)
            if detail.weekly:detail.summary.setStyleSheet(f'background:{color};color:{INK};padding:2px 4px;border-radius:3px;')
    def open_editor(self,item=None):
        if self.editor:return
        editor=ColorEditor(self.store,self.date.date().toString('yyyy-MM-dd'),self,item=item);self.editor=editor
        try:editor.exec()
        finally:self.editor=None;editor.deleteLater()
def main():
    parser=ArgumentParser();parser.add_argument('--theme',choices=['dark','light'],default='dark');parser.add_argument('--view',choices=['month','week','day'],default='month');a=parser.parse_args()
    app=QApplication([]);fonts(app);page=ColorPage(SyntheticStore(),theme=a.theme);page.resize(1500,900);page.mode.setCurrentIndex(['month','week','day'].index(a.view));page.show();app.exec()
if __name__=='__main__':main()
