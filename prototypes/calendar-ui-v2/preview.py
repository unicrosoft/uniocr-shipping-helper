"""Calendar layout proposal only. Synthetic RAM rows; no product store, file writes or network."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys


def isolated(event,args):
    if event in {'sqlite3.connect','socket.connect','socket.bind'}:
        raise PermissionError('This UI proposal cannot open a database or network connection.')


sys.addaudithook(isolated)
from PySide6.QtCore import Qt,QDate,QSize,QRect,QRectF,QSignalBlocker,QEvent,QTimer
from PySide6.QtGui import QColor,QFont,QPen,QPainter,QTextLayout,QTextOption
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,
    QLabel,QPushButton,QComboBox,QDateEdit,QStackedWidget,QSplitter,QListWidget,
    QListWidgetItem,QAbstractItemView,QStyledItemDelegate,QStyle,QTableWidget,
    QTableWidgetItem,QHeaderView,QScrollArea,QPlainTextEdit,QMessageBox,QSizePolicy)

TODAY=QDate(2026,11,14)
COLORS={
 'dark':dict(bg='#171B23',bar='#222733',surface='#303846',text='#F1F3F8',muted='#A9B3C5',border='#3D4759',blue='#699BF7',selection='#253750',error='#FFBCC5'),
 'light':dict(bg='#F3F5F9',bar='#E8ECF3',surface='#FFFFFF',text='#202735',muted='#5C687C',border='#D6DDE8',blue='#366AC5',selection='#E7EFFF',error='#A4273A')}


def label(text='',name='',wrap=False):
    w=QLabel(text);w.setObjectName(name);w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(wrap);w.setMinimumWidth(0);return w


def button(text,call,name=''):
    w=QPushButton(text);w.setObjectName(name);w.clicked.connect(call);w.setMinimumHeight(30);return w


def key(row):return row['series'],row['date']
def title(row):return row['event']['title']
def repeat(row):return row.get('repeat','반복 없음')


def fixture(scene):
    data=json.loads(Path(__file__).with_name('baseline-fixture.json').read_text(encoding='utf-8'))
    assert data['synthetic_only']
    rows=data['rows']
    for r in rows:
        e=r['event'];a=QDate.fromString(e['anchor'],'yyyy-MM-dd');kind=e['kind']
        r['repeat']=({'once':'반복 없음','daily':'매일','weekly':'매주 '+('월','화','수','목','금','토','일')[e['weekday']]+'요일',
                      'monthly':f'매월 {a.day()}일','month_end':'매월 말일','bimonthly':f'2개월마다 {a.day()}일 · 기준 {a.year()}.{a.month():02}'})[kind]
    if scene=='baseline':return rows,QDate(2026,11,15),(1,'2026-11-15')
    if scene=='empty':return rows,QDate(2020,2,29),None
    rows=[]
    plan=(0,1,10,24,3,6,0)
    for day,count in enumerate(plan):
        date=QDate(2026,11,9).addDays(day).toString('yyyy-MM-dd')
        for n in range(count):
            done=n%4==3
            text=(f'합성 일정 {n+1:02} · 자료 확인 및 요청 내용 정리' if n else '요청 자료를 확인하고 다음 회의에 전달할 내용을 정리합니다')
            if n==5:text='거래처 문의 내용과 전달 자료를 다시 확인하고 추가로 요청받은 항목을 빠짐없이 정리하여 관련 문서를 확인하는 긴 일정 제목 · 합성'
            body='전달받은 내용과 확인할 항목을 그대로 기록합니다.\n\n• 공유 자료 확인\n• 추가 확인 사항 정리\n• 기록 원문 유지\n'
            rows.append(dict(series=1000+day*100+n,version=1,revision=1,date=date,
                event=dict(title=text,details=body,kind='once',anchor=date,weekday=day),
                repeat='반복 없음',done=done,completed_at='2026-11-13T10:25:00+09:00' if done else '',archived=False))
    selected=next(r for r in rows if r['date']=='2026-11-12' and r['series']==1305)
    if scene=='long':
        selected['event']['title']='관련 자료와 회의 전달 사항을 빠짐없이 확인하고 처리 결과 및 추가 요청 내용을 원문 그대로 남기는 매우 긴 일정 제목 · 합성 자료'
        selected['event']['details']=('합성 긴 본문 — 원문 내용을 임의로 줄이지 않습니다.\n확인할 항목과 전달받은 문장을 여러 줄로 그대로 표시합니다.\n\n'*65)
    return rows,QDate(2026,11,12),key(selected)


class RowDelegate(QStyledItemDelegate):
    HEIGHT=46
    @staticmethod
    def check_rect(rect):return QRect(rect.x()+10,rect.y()+(rect.height()-18)//2,18,18)

    def sizeHint(self,option,index):return QSize(80,self.HEIGHT)

    def paint(self,painter,option,index):
        row=index.data(Qt.ItemDataRole.UserRole);c=self.parent().owner.c
        selected=bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save();r=option.rect.adjusted(0,1,-1,-1)
        painter.fillRect(r,QColor(c['selection'] if selected else c['bar'] if row['done'] else c['surface']))
        if selected:painter.fillRect(QRect(r.x(),r.y(),3,r.height()),QColor(c['blue']))
        q=self.check_rect(r);painter.setPen(QPen(QColor(c['blue'] if row['done'] else c['muted']),1.3))
        painter.setBrush(QColor(c['blue']) if row['done'] else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(q),4,4)
        if row['done']:
            painter.setPen(QPen(QColor('#10244B' if self.parent().owner.theme=='dark' else '#FFFFFF'),1.7))
            painter.drawLine(q.x()+4,q.y()+9,q.x()+8,q.y()+13);painter.drawLine(q.x()+8,q.y()+13,q.x()+14,q.y()+5)
        text_rect=r.adjusted(38,4,-10,-4)
        font=QFont('Malgun Gothic');font.setPixelSize(14);font.setStrikeOut(row['done']);painter.setFont(font)
        painter.setPen(QColor(c['muted'] if row['done'] else c['text']))
        painter.drawText(text_rect.x(),text_rect.y()+16,painter.fontMetrics().elidedText(title(row),Qt.TextElideMode.ElideRight,text_rect.width()))
        font.setPixelSize(12);font.setStrikeOut(False);painter.setFont(font);painter.setPen(QColor(c['muted']))
        caption=('완료 기록 보존 · ' if row.get('archived') else '완료 · ' if row['done'] else '')+repeat(row)
        painter.drawText(text_rect.x(),text_rect.y()+33,painter.fontMetrics().elidedText(caption,Qt.TextElideMode.ElideRight,text_rect.width()))
        painter.restore()

    def editorEvent(self,event,model,option,index):
        if event.type()==QEvent.Type.MouseButtonRelease and event.button()==Qt.MouseButton.LeftButton and self.check_rect(option.rect).adjusted(-4,-4,4,4).contains(event.position().toPoint()):
            row=index.data(Qt.ItemDataRole.UserRole);QTimer.singleShot(0,lambda:self.parent().owner.toggle(row));return True
        if event.type()==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Space:
            row=index.data(Qt.ItemDataRole.UserRole);QTimer.singleShot(0,lambda:self.parent().owner.toggle(row));return True
        return super().editorEvent(event,model,option,index)


class Listing(QListWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner
        self.setItemDelegate(RowDelegate(self));self.setMinimumSize(0,0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel);self.setSpacing(1)
        self.currentItemChanged.connect(lambda item,_:owner.choose(item.data(Qt.ItemDataRole.UserRole)) if item else None)

    def fill(self,rows,selected):
        position=self.verticalScrollBar().value()
        with QSignalBlocker(self):
            self.clear()
            for row in sorted(rows,key=lambda r:bool(r['done'])):
                item=QListWidgetItem(title(row));item.setData(Qt.ItemDataRole.UserRole,row)
                item.setToolTip(title(row)+'\n'+row['date']+' · '+repeat(row)+'\n'+('완료' if row['done'] else '미완료'))
                self.addItem(item)
                if key(row)==selected:self.setCurrentItem(item)
        self.verticalScrollBar().setValue(position)


class MonthDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        data=index.data(Qt.ItemDataRole.UserRole)
        if not data:return
        owner=self.parent().owner;c=owner.c;date=data['date'];rows=data['rows']
        pending=[r for r in rows if not r['done']];done=len(rows)-len(pending)
        selected=date==owner.date.date();same=date.month()==owner.date.date().month()
        painter.save();r=option.rect.adjusted(1,1,-1,-1)
        painter.fillRect(r,QColor(c['selection'] if selected else c['bg'] if not same else c['surface']))
        painter.setPen(QPen(QColor(c['blue'] if selected else c['border']),1))
        painter.drawRect(r)
        f=QFont('Malgun Gothic');f.setPixelSize(15);f.setBold(True);painter.setFont(f)
        painter.setPen(QColor(c['text'] if same else c['muted']))
        if date==TODAY:
            pill=QRect(r.x()+8,r.y()+7,26,24)
            painter.fillRect(pill,QColor(c['blue']));painter.setPen(QColor('#10244B' if owner.theme=='dark' else '#FFFFFF'))
            painter.drawText(pill,Qt.AlignmentFlag.AlignCenter,str(date.day()))
        else:painter.drawText(r.x()+11,r.y()+25,str(date.day()))
        f.setBold(False);f.setPixelSize(12);painter.setFont(f);painter.setPen(QColor(c['muted']))
        if rows:painter.drawText(r.adjusted(37,7,-8,0),Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignRight,str(len(rows))+'건')
        slots=3 if r.width()>=140 and r.height()>=122 else 2
        # Reserve separate date/header, title lines and the completion/overflow caption.
        slots=min(slots,max(0,(r.height()-55)//20))
        f.setPixelSize(13);painter.setFont(f);painter.setPen(QColor(c['text'] if same else c['muted']))
        for n,row in enumerate(pending[:slots]):
            text=painter.fontMetrics().elidedText('• '+title(row),Qt.TextElideMode.ElideRight,max(0,r.width()-18))
            painter.drawText(r.x()+9,r.y()+49+n*20,text)
        extra=len(pending)-min(len(pending),slots)
        caption=('+'+str(extra)+'건' if extra else '')+('  ·  ' if extra and done else '')+(f'✓ 완료 {done}' if done else '')
        if caption:
            f.setPixelSize(12);painter.setFont(f);painter.setPen(QColor(c['muted']))
            painter.drawText(r.x()+9,r.bottom()-9,painter.fontMetrics().elidedText(caption,Qt.TextElideMode.ElideRight,r.width()-18))
        painter.restore()


class MonthBoard(QTableWidget):
    def __init__(self,owner):
        super().__init__(6,7);self.owner=owner;self.setItemDelegate(MonthDelegate(self))
        self.setHorizontalHeaderLabels(list('월화수목금토일'));self.verticalHeader().hide()
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().setMinimumSectionSize(88)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.setShowGrid(False)
        self.setMinimumSize(0,0)
        self.cellClicked.connect(lambda r,c:owner.date.setDate(self.item(r,c).data(Qt.ItemDataRole.UserRole)['date']))

    def fill(self):
        selected=self.owner.date.date();first=QDate(selected.year(),selected.month(),1)
        start=first.addDays(1-first.dayOfWeek())
        with QSignalBlocker(self):
            for i in range(42):
                date=start.addDays(i);rows=self.owner.on(date)
                item=QTableWidgetItem();item.setData(Qt.ItemDataRole.UserRole,dict(date=date,rows=rows))
                item.setToolTip(date.toString('yyyy.MM.dd')+'\n'+'\n'.join(('완료 · ' if r['done'] else '미완료 · ')+title(r) for r in rows))
                self.setItem(i//7,i%7,item)
                if date==selected:self.setCurrentItem(item)
        self.viewport().update()


class ClampedTitle(QLabel):
    """Two readable lines, with ellipsis rather than a partially clipped last line."""
    def __init__(self):
        super().__init__('일정을 선택하세요');self.setObjectName('detailTitle');self.lines=2
        self.setMinimumWidth(0);self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.setFixedHeight(48)

    def set_lines(self,count):
        self.lines=count;self.setFixedHeight(24*count);self.update()

    def paintEvent(self,event):
        painter=QPainter(self);painter.setFont(self.font());painter.setPen(QColor(self.parentWidget().palette().windowText().color()))
        content=self.text();layout=QTextLayout(content,self.font());option=QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere);layout.setTextOption(option)
        layout.beginLayout()
        for n in range(self.lines):
            line=layout.createLine()
            if not line.isValid():break
            line.setLineWidth(max(1,self.width()))
            start=line.textStart()
            part=content[start:start+line.textLength()] if n<self.lines-1 else painter.fontMetrics().elidedText(content[start:],Qt.TextElideMode.ElideRight,self.width())
            painter.drawText(0,n*24+painter.fontMetrics().ascent(),part)
        layout.endLayout()


class Detail(QWidget):
    def __init__(self,owner,horizontal=False):
        super().__init__();self.owner=owner;self.horizontal=horizontal;self.setObjectName('detailPanel')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        self.setMinimumSize(0,0);outer=QHBoxLayout(self) if horizontal else QVBoxLayout(self)
        outer.setContentsMargins(14,10,14,10);outer.setSpacing(8)
        summary=QWidget();self.summary=summary;meta=QVBoxLayout(summary);meta.setContentsMargins(0,0,0,0);meta.setSpacing(4)
        self.subject=ClampedTitle()
        self.when=label('','secondary',True);self.state=label('','secondary',True)
        meta.addWidget(self.subject);meta.addWidget(self.when);meta.addWidget(self.state)
        if horizontal:meta.addStretch();summary.setMinimumWidth(140);summary.setMaximumWidth(300)
        outer.addWidget(summary,2 if horizontal else 0)
        self.body=QPlainTextEdit();self.body.setReadOnly(True);self.body.setMinimumSize(0,0)
        self.body.setPlaceholderText('선택한 일정의 상세 내용');outer.addWidget(self.body,5 if horizontal else 1)
        actions=QVBoxLayout() if horizontal else QHBoxLayout();actions.setContentsMargins(0,0,0,0)
        if horizontal:actions.addStretch()
        else:actions.addStretch()
        self.edit=button('수정',lambda:owner.edit_preview());self.delete=button('삭제',lambda:owner.delete_preview())
        actions.addWidget(self.edit);actions.addWidget(self.delete);outer.addLayout(actions)

    def fit_summary(self):
        width=max(1,self.summary.width())
        heights=[max(w.fontMetrics().height(),w.heightForWidth(width)) for w in (self.when,self.state)]
        self.summary.setMinimumHeight(self.subject.height()+sum(heights)+8)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.fit_summary()

    def fill(self,row):
        self.edit.setEnabled(bool(row and not row.get('archived')));self.delete.setEnabled(bool(row and not row.get('archived')))
        if not row:
            self.subject.setText('일정을 선택하세요');self.when.clear();self.state.clear();self.body.clear();return
        self.subject.setText(title(row));self.subject.setToolTip(title(row))
        self.when.setText(row['date'].replace('-','.')+' · '+repeat(row))
        self.state.setText(('완료 · '+row['completed_at'].replace('T',' ')[:16] if row['done'] else '미완료')+(' · 완료 기록 보존' if row.get('archived') else ''))
        if self.body.toPlainText()!=row['event']['details']:self.body.setPlainText(row['event']['details'])
        self.fit_summary()


class WeekBoard(QScrollArea):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.setWidgetResizable(True);self.setMinimumSize(0,0)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content=QWidget();self.content.setObjectName('weekContent');self.content.setMinimumWidth(7*176+6*6)
        layout=QHBoxLayout(self.content);layout.setContentsMargins(0,0,0,0);layout.setSpacing(6)
        self.columns=[];self.headings=[];self.counts=[]
        for i in range(7):
            column=QWidget();column.setMinimumWidth(0);column.setObjectName('weekColumn')
            rows=QVBoxLayout(column);rows.setContentsMargins(0,0,0,0);rows.setSpacing(4)
            heading=button('',lambda _=False,n=i:owner.date.setDate(owner.date.date().addDays(1-owner.date.date().dayOfWeek()+n)))
            count=label('','secondary');listing=Listing(owner)
            rows.addWidget(heading);rows.addWidget(count);rows.addWidget(listing,1);layout.addWidget(column,1)
            self.headings.append(heading);self.counts.append(count);self.columns.append(listing)
        self.setWidget(self.content)

    def fill(self):
        start=self.owner.date.date().addDays(1-self.owner.date.date().dayOfWeek())
        for i,(heading,count,listing) in enumerate(zip(self.headings,self.counts,self.columns)):
            date=start.addDays(i);rows=self.owner.on(date);n=sum(not r['done'] for r in rows)
            heading.setText(date.toString('M.d')+' '+list('월화수목금토일')[i]+(' · 오늘' if date==TODAY else ''))
            heading.setProperty('selectedDay',date==self.owner.date.date())
            heading.style().unpolish(heading);heading.style().polish(heading)
            count.setText(f'미완료 {n} · 완료 {len(rows)-n}' if rows else '일정 없음')
            listing.setAccessibleName(date.toString('yyyy-MM-dd')+' 일정')
            listing.fill(rows,self.owner.selected)


class Preview(QMainWindow):
    def __init__(self,theme='dark',scene='baseline',mode='month'):
        super().__init__();self.theme=theme;self.scene=scene;self.rows,self.start_day,self.selected=fixture(scene)
        self.source_rows=deepcopy(self.rows);self.layout_small=None;self.positions={};self.fail_next=False;self.window_state={}
        self.setWindowTitle('업무돌이 0.2.22 · 달력 UI 2차 시안 · 합성 자료');self.resize(1280,850);self.setMinimumSize(640,480)
        container=QWidget();container.setObjectName('canvas');outer=QVBoxLayout(container);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        chrome=QWidget();chrome.setObjectName('chrome');nav=QHBoxLayout(chrome);nav.setContentsMargins(14,6,14,6);nav.setSpacing(10)
        nav.addWidget(label('업무돌이','brand'))
        for text in ('홈','출고도우미','UniOCR','업무일지','달력'):
            b=button(text,lambda:None,'moduleTab');b.setEnabled(text=='달력');nav.addWidget(b)
        nav.addStretch();self.theme_choice=QComboBox();self.theme_choice.addItems(['다크','라이트']);self.theme_choice.setFixedWidth(96);nav.addWidget(self.theme_choice);outer.addWidget(chrome)
        page=QWidget();main=QVBoxLayout(page);main.setContentsMargins(14,10,14,6);main.setSpacing(7)
        header=QHBoxLayout();header.addWidget(label('달력','pageTitle'));header.addStretch();self.mode_buttons=[]
        for name,value in (('월력','month'),('주력','week'),('일력','day')):
            b=button(name,lambda _=False,v=value:self.change_mode(v));b.setCheckable(True);self.mode_buttons.append(b);header.addWidget(b)
        self.new_button=button('+ 일정 등록',self.new_preview,'primary');header.addWidget(self.new_button);main.addLayout(header)
        period=QHBoxLayout();self.previous=button('‹',lambda:self.move(-1));self.next=button('›',lambda:self.move(1));self.today_button=button('오늘',lambda:self.date.setDate(TODAY))
        self.date=QDateEdit(self.start_day);self.date.setDisplayFormat('yyyy.MM.dd');self.date.setCalendarPopup(True);self.date.setFixedWidth(156)
        self.caption=label('','secondary')
        for w in (self.previous,self.date,self.next,self.today_button):period.addWidget(w)
        period.addWidget(self.caption,1);main.addLayout(period)
        self.views=QStackedWidget();main.addWidget(self.views,1)
        self.month_split=QSplitter();self.month=MonthBoard(self);self.month_side=QSplitter(Qt.Orientation.Vertical)
        month_list_box=QWidget();ml=QVBoxLayout(month_list_box);ml.setContentsMargins(0,0,0,0);ml.setSpacing(5)
        self.month_heading=label('','listTitle',True);self.month_list=Listing(self);ml.addWidget(self.month_heading);ml.addWidget(self.month_list,1)
        self.month_detail=Detail(self);self.month_side.addWidget(month_list_box);self.month_side.addWidget(self.month_detail)
        self.month_split.addWidget(self.month);self.month_split.addWidget(self.month_side);self.views.addWidget(self.month_split)
        week_page=QWidget();week_layout=QVBoxLayout(week_page);week_layout.setContentsMargins(0,0,0,0);week_layout.setSpacing(8)
        self.week=WeekBoard(self);self.week_detail=Detail(self,True);week_layout.addWidget(self.week,1);week_layout.addWidget(self.week_detail);self.views.addWidget(week_page)
        self.day_split=QSplitter();day_box=QWidget();dl=QVBoxLayout(day_box);dl.setContentsMargins(0,0,0,0);dl.setSpacing(5)
        self.day_heading=label('','listTitle',True);self.day_list=Listing(self);self.empty=label('이날 일정이 없습니다.\n+ 일정 등록으로 추가할 수 있습니다.','secondary',True)
        dl.addWidget(self.day_heading);dl.addWidget(self.empty);dl.addWidget(self.day_list,1);self.day_detail=Detail(self)
        self.day_split.addWidget(day_box);self.day_split.addWidget(self.day_detail);self.views.addWidget(self.day_split)
        for split in (self.month_split,self.month_side,self.day_split):
            for i in range(2):split.setCollapsible(i,False)
        self.status=label('시안 · 완료 체크는 메모리에서만 반영되며 실제 저장하지 않습니다.','secondary',True);main.addWidget(self.status)
        outer.addWidget(page,1)
        footer=QWidget();footer.setObjectName('chrome');fr=QHBoxLayout(footer);fr.setContentsMargins(12,3,12,3)
        version=label('0.2.22 기반 · 달력 UI 시안 · 합성 자료','secondary');version.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);fr.addWidget(version,1)
        backup=button('백업·복원',lambda:None);backup.setEnabled(False);backup.setToolTip('이번 달력 시안에서는 기존 백업을 실행하지 않습니다.');fr.addWidget(backup);outer.addWidget(footer)
        self.setCentralWidget(container)
        self.mode=mode;self.date.dateChanged.connect(self.date_changed);self.theme_choice.currentIndexChanged.connect(self.theme_changed)
        self.apply_theme(theme);self.relayout();self.refresh()

    @property
    def c(self):return COLORS[self.theme]
    def on(self,date):return [r for r in self.rows if r['date']==date.toString('yyyy-MM-dd')]
    def listings(self):return (self.month_list,self.day_list,*self.week.columns)
    def details(self):return (self.month_detail,self.week_detail,self.day_detail)

    def apply_theme(self,name):
        self.theme=name;c=self.c
        with QSignalBlocker(self.theme_choice):self.theme_choice.setCurrentIndex(0 if name=='dark' else 1)
        self.setStyleSheet(f'''
QWidget {{font-family:"Malgun Gothic";font-size:14px;color:{c['text']};}}
QWidget#canvas,QWidget#weekContent {{background:{c['bg']};}}
QWidget#chrome {{background:{c['bar']};}}
QLabel {{background:transparent;}}
QLabel#brand {{font-size:16px;font-weight:600;}}
QLabel#pageTitle {{font-size:23px;font-weight:600;}}
QLabel#secondary {{font-size:12px;color:{c['muted']};}}
QLabel#listTitle {{font-size:13px;color:{c['muted']};}}
QLabel#detailTitle {{font-size:18px;font-weight:600;}}
QPushButton,QComboBox,QDateEdit {{background:{c['surface']};border:1px solid {c['border']};border-radius:6px;padding:4px 10px;}}
QPushButton {{font-size:13px;}}
QPushButton:checked,QPushButton[selectedDay="true"] {{background:{c['selection']};border-color:{c['blue']};}}
QPushButton#primary {{background:{c['blue']};color:{'#10244B' if name=='dark' else '#FFFFFF'};border-color:{c['blue']};}}
QPushButton#moduleTab {{background:transparent;border:0;padding:4px 5px;}}
QPushButton#moduleTab:enabled {{color:{c['blue']};}}
QPushButton:disabled {{color:{c['muted']};}}
QListWidget,QTableWidget {{background:{c['bg']};border:0;outline:0;}}
QHeaderView::section {{background:{c['bar']};border:0;color:{c['muted']};padding:5px;}}
QPlainTextEdit {{background:{c['bg']};color:{c['text']};border:0;font-size:14px;padding:5px;}}
QWidget#detailPanel {{background:{c['surface']};border-radius:7px;}}
QSplitter::handle {{background:{c['bg']};}}
QScrollArea {{border:0;background:{c['bg']};}}
QScrollBar:vertical {{width:9px;background:{c['bg']};}}
QScrollBar:horizontal {{height:10px;background:{c['bg']};}}
QScrollBar::handle {{background:{c['border']};border-radius:4px;min-height:24px;min-width:24px;}}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {{width:0;}}
QToolTip {{background:{c['surface']};color:{c['text']};border:1px solid {c['border']};}}
''')
        for listing in self.listings():listing.viewport().update()
        self.month.viewport().update()

    def theme_changed(self):self.apply_theme('dark' if self.theme_choice.currentIndex()==0 else 'light')

    def relayout(self):
        month_small=self.width()<1100;day_small=self.width()<760;week_small=self.width()<1000
        state=(month_small,day_small,week_small)
        if self.layout_small==state:return
        self.layout_small=state
        self.month_split.setOrientation(Qt.Orientation.Vertical if month_small else Qt.Orientation.Horizontal)
        self.month_side.setOrientation(Qt.Orientation.Horizontal if month_small else Qt.Orientation.Vertical)
        self.day_split.setOrientation(Qt.Orientation.Vertical if day_small else Qt.Orientation.Horizontal)
        self.month_split.setSizes([180,140] if month_small else [1360,500]);self.month_side.setSizes([200,400] if month_small else [430,300])
        self.day_split.setSizes([120,200] if day_small else [650,1210])
        self.week_detail.setFixedHeight(132 if week_small else 158)
        self.month_detail.subject.set_lines(1 if month_small else 2)
        self.day_detail.subject.set_lines(2)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'month_split'):self.relayout()

    def remember_scroll(self):
        self.positions[self.mode,self.date.date().toString('yyyy-MM-dd')]=[w.verticalScrollBar().value() for w in self.listings()]

    def change_mode(self,mode):
        self.remember_scroll();self.mode=mode;self.refresh()
        positions=self.positions.get((mode,self.date.date().toString('yyyy-MM-dd')),[])[:]
        def restore_positions():
            for listing,value in zip(self.listings(),positions):
                listing.doItemsLayout();listing.verticalScrollBar().setValue(value)
        QTimer.singleShot(0,restore_positions)

    def date_changed(self):
        rows=self.on(self.date.date())
        if not any(key(r)==self.selected for r in rows):self.selected=None
        self.refresh()

    def move(self,amount):
        date=self.date.date();self.date.setDate(date.addMonths(amount) if self.mode=='month' else date.addDays(amount*(7 if self.mode=='week' else 1)))

    def refresh(self):
        index=('month','week','day').index(self.mode);self.views.setCurrentIndex(index)
        for i,b in enumerate(self.mode_buttons):b.setChecked(i==index)
        date=self.date.date();rows=self.on(date);pending=sum(not r['done'] for r in rows)
        caption=date.toString('M월 d일')+f' · 미완료 {pending} · 완료 {len(rows)-pending}'
        self.month_heading.setText(caption);self.day_heading.setText(caption)
        self.caption.setText(date.toString('yyyy년 M월') if self.mode=='month' else date.toString('yyyy.MM.dd'))
        self.month.fill();self.month_list.fill(rows,self.selected);self.day_list.fill(rows,self.selected);self.week.fill()
        self.empty.setVisible(not rows);self.day_list.setVisible(bool(rows))
        selected=next((r for r in self.rows if key(r)==self.selected),None)
        for detail in self.details():detail.fill(selected)

    def choose(self,row):
        if row is None:return
        self.selected=key(row)
        # Selection never changes the source order or the completion state.
        for listing in self.listings():
            with QSignalBlocker(listing):
                for i in range(listing.count()):listing.item(i).setSelected(key(listing.item(i).data(Qt.ItemDataRole.UserRole))==self.selected)
        for detail in self.details():detail.fill(row)

    def toggle(self,row):
        # QVariant returns a copy of Python dictionaries. Resolve the RAM occurrence by key.
        row=next(r for r in self.rows if key(r)==key(row))
        self.selected=key(row)
        if self.fail_next:
            self.fail_next=False;self.status.setText('저장 실패 예시 · 이전 완료 상태와 선택을 유지합니다. 실제 자료는 사용하지 않습니다.');return
        row['done']=not row['done'];row['completed_at']='2026-11-13T10:30:00+09:00' if row['done'] else ''
        self.refresh();self.status.setText('시안의 선택 회차만 임시 변경했습니다. 다른 날짜와 실제 자료는 변경하지 않습니다.')

    def new_preview(self):self.status.setText('일정 등록은 기존 입력창을 유지할 자리입니다. 이번 시안은 등록·저장을 연결하지 않습니다.')
    def edit_preview(self):self.status.setText('선택 일정의 기존 수정창을 유지할 자리입니다. 이번 시안은 입력·저장을 연결하지 않습니다.')
    def delete_preview(self):
        row=next((r for r in self.rows if key(r)==self.selected),None)
        if row is None:return
        box=QMessageBox(self);box.setWindowTitle('일정 삭제 · UI 시안');box.setTextFormat(Qt.TextFormat.PlainText)
        box.setOption(QMessageBox.Option.DontUseNativeDialog,True)
        box.setText(row['date']+' 회차부터 이후의 반복 일정을 삭제할까요? 이전 회차와 완료 기록은 남습니다.' if row['event']['kind']!='once' else '선택한 일정을 삭제할까요? 완료한 기록은 남습니다.')
        yes=box.addButton('삭제',QMessageBox.ButtonRole.AcceptRole);cancel=box.addButton('취소',QMessageBox.ButtonRole.RejectRole);box.setDefaultButton(cancel)
        box.setStyleSheet('QMessageBox {background:'+self.c['bg']+';}');box.exec()
        self.status.setText('시안에서 삭제 확인 절차만 살펴봤습니다. 일정 데이터는 그대로 유지합니다.' if box.clickedButton() is yes else '삭제를 취소했습니다. 일정과 선택은 유지합니다.')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--theme',choices=COLORS,default='dark')
    parser.add_argument('--scene',choices=('baseline','density','long','empty'),default='baseline')
    parser.add_argument('--view',choices=('month','week','day'),default='month');args=parser.parse_args()
    app=QApplication(sys.argv);window=Preview(args.theme,args.scene,args.view);window.show();sys.exit(app.exec())
