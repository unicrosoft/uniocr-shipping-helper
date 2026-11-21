"""Month grid, approved seven-row weekly preview, and list/detail daily view."""
import calendar
from datetime import date,timedelta
from PySide6.QtCore import Signal,Qt,QSize,QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QPushButton,QSizePolicy,QListWidget,QListWidgetItem,QComboBox
from uni_ui.design import label,button,row,table,scroll,multiline_edit,RowDelegate
from uni_ui.design.tables import TableHover


def agenda():
    view=QListWidget();view.setMinimumSize(0,0);view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    view.setItemDelegate(RowDelegate(view));view.setMouseTracking(True);view.viewport().setMouseTracking(True);view._hover=TableHover(view)
    return view


def fill_agenda(view,events,two_lines=False,key=None):
    previous=key if key is not None else (view.currentItem().data(Qt.ItemDataRole.UserRole) if view.currentItem() else None)
    with QSignalBlocker(view):
        view.clear()
        for event in events:
            text=('완료 · ' if event.done else '미완료 · ')+event.time+ ('\n' if two_lines else '  ')+event.title
            item=QListWidgetItem(text);item.setData(Qt.ItemDataRole.UserRole,event.key);item.setToolTip(event.title);item.setSizeHint(QSize(0,80));view.addItem(item)
    chosen=next((i for i,event in enumerate(events) if event.key==previous),0)
    if events:view.setCurrentRow(chosen)


def event_text(event):
    return event.title+'\n\n'+event.day.replace('-','.')+' · '+event.time+'\n'+event.repeat+(' · 완료' if event.done else ' · 미완료')+'\n\n'+event.body


class MonthCell(QPushButton):
    def __init__(self,day,titles,selected,callback):
        super().__init__();self.day=day;self.titles=titles
        self.setMinimumSize(0,112);self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Expanding)
        self.setToolTip('\n'.join(titles) or day.isoformat());self.clicked.connect(lambda:callback(day))
        self.setStyleSheet('text-align:left;padding:8px;'+('background:#E8F0FF;border:2px solid #155EEF;' if day==selected else 'background:#EFF8FF;' if titles else ''))
        self.refresh_text()

    def resizeEvent(self,event):super().resizeEvent(event);self.refresh_text()

    def refresh_text(self):
        lines=[str(self.day.day)]+[self.fontMetrics().elidedText(t,Qt.TextElideMode.ElideRight,max(20,self.width()-20)) for t in self.titles[:2]]
        if len(self.titles)>2:lines.append('+'+str(len(self.titles)-2)+'건')
        self.setText('\n'.join(lines))


class MonthView(QWidget):
    picked=Signal(object)
    shift=Signal(int)

    def __init__(self):
        super().__init__();layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(16)
        self.heading=label('','section');layout.addWidget(row(button('이전 달',lambda:self.shift.emit(-1),icon_name='chevron-left'),self.heading,button('다음 달',lambda:self.shift.emit(1),icon_name='chevron-right'),stretch=True))
        self.grid_widget=QWidget();self.grid=QGridLayout(self.grid_widget);self.grid.setContentsMargins(0,0,0,0);self.grid.setHorizontalSpacing(12);self.grid.setVerticalSpacing(8)
        for i,name in enumerate(('월','화','수','목','금','토','일')):self.grid.addWidget(label(name,'muted'),0,i);self.grid.setColumnStretch(i,1)
        self.cells=[];self.area=scroll(self.grid_widget);layout.addWidget(self.area,1)
        layout.addWidget(label('날짜를 누르면 일력에서 해당 날짜의 전체 일정을 확인합니다.','muted'))

    def fill(self,selected,events):
        self.heading.setText(f'{selected.year}년 {selected.month}월')
        for cell in self.cells:self.grid.removeWidget(cell);cell.hide();cell.deleteLater()
        for row_index in range(1,self.grid.rowCount()):self.grid.setRowMinimumHeight(row_index,0)
        self.cells=[]
        for row,week in enumerate(calendar.Calendar(0).monthdatescalendar(selected.year,selected.month),1):
            # Keep date + two previews + overflow count readable even when the
            # shared button stylesheet supplies a smaller minimum height.
            self.grid.setRowMinimumHeight(row,112)
            for col,day in enumerate(week):
                cell=MonthCell(day,[e.title for e in events if e.day==day.isoformat()],selected,self.picked.emit)
                self.cells.append(cell);self.grid.addWidget(cell,row,col)


class WeekView(QWidget):
    changed=Signal()
    edit_requested=Signal()
    delete_requested=Signal()

    def __init__(self):
        super().__init__();self.events=();self.day=None;self.dates=[]
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(16)
        self.heading=label('','section');self.heading.setWordWrap(False)
        self.scene=QComboBox();self.scene.addItems(('일정 적음','11/19 일정 20건'));self.scene.setMinimumHeight(48)
        layout.addWidget(row(self.heading,self.scene,stretch=True))
        self.table=table(('날짜','시간 · 일정 미리보기','전체 일정'),[],numeric_columns=(2,));self.table.verticalHeader().setDefaultSectionSize(80)
        layout.addWidget(self.table,3)
        self.listing=agenda();self.detail=multiline_edit(read_only=True);self.detail.setMinimumSize(0,0)
        right=QWidget();rv=QVBoxLayout(right);rv.setContentsMargins(0,0,0,0);rv.setSpacing(16);rv.addWidget(self.detail,1)
        self.edit=button('선택 일정 수정',self.edit_requested.emit,icon_name='pencil');self.delete=button('삭제',self.delete_requested.emit,role='danger',icon_name='trash-2')
        rv.addWidget(row(self.edit,self.delete));bottom=QWidget();bh=QHBoxLayout(bottom);bh.setContentsMargins(0,0,0,0);bh.setSpacing(24)
        bh.addWidget(self.listing,4);bh.addWidget(right,6);layout.addWidget(bottom,2)
        self.table.cellClicked.connect(lambda r,c:self.select_day(self.dates[r]));self.listing.currentRowChanged.connect(self.render_detail)
        self.scene.currentIndexChanged.connect(self.changed)

    def fill(self,selected,events,keep_day=False):
        self.events=events;start=selected-timedelta(days=selected.weekday());self.dates=[start+timedelta(days=i) for i in range(7)]
        self.heading.setText(start.strftime('%m.%d')+' 월요일 — '+self.dates[-1].strftime('%m.%d')+' 일요일')
        self.table.setRowCount(7)
        from PySide6.QtWidgets import QTableWidgetItem
        for r,day in enumerate(self.dates):
            rows=[e for e in events if e.day==day.isoformat()]
            preview='\n'.join(e.time+'  '+e.title[:28] for e in rows[:2]) or '일정 없음'
            if len(rows)>2:preview+='  외 '+str(len(rows)-2)+'건'
            for c,text in enumerate((f'{day.month}/{day.day}  '+('월화수목금토일'[r]),preview,f'{len(rows)}건')):
                item=QTableWidgetItem(text);item.setToolTip('\n'.join(e.time+' '+e.title for e in rows));item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c==2 else Qt.AlignmentFlag.AlignLeft));self.table.setItem(r,c,item)
        self.select_day(self.day if keep_day and self.day in self.dates else selected)

    def select_day(self,day):
        self.day=day;self.table.setCurrentCell(self.dates.index(day),0);self.table.selectRow(self.dates.index(day))
        self.rows=tuple(e for e in self.events if e.day==day.isoformat());fill_agenda(self.listing,self.rows);self.render_detail()

    def selected(self):
        i=self.listing.currentRow();return self.rows[i] if 0<=i<len(getattr(self,'rows',())) else None

    def render_detail(self,*_):
        selected=self.selected();self.detail.setPlainText(event_text(selected) if selected else f'{self.day.month}월 {self.day.day}일 · 일정이 없습니다.' if self.day else '')
        self.edit.setEnabled(selected is not None);self.delete.setEnabled(selected is not None)


class DayView(QWidget):
    edit_requested=Signal()
    delete_requested=Signal()
    complete_requested=Signal()

    def __init__(self):
        super().__init__();self.rows=()
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(16);layout.addWidget(label('선택 날짜의 일정 → 선택 일정 상세','muted'))
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        left=QWidget();lv=QVBoxLayout(left);lv.setContentsMargins(0,0,0,0);lv.setSpacing(16);lv.addWidget(label('일정 목록','section'));self.listing=agenda();lv.addWidget(self.listing,1)
        right=QWidget();rv=QVBoxLayout(right);rv.setContentsMargins(0,0,0,0);rv.setSpacing(16);rv.addWidget(label('선택 일정 상세','section'))
        self.detail=multiline_edit(read_only=True);self.detail.setMinimumSize(0,0);rv.addWidget(self.detail,1)
        self.complete=button('완료 표시 변경',self.complete_requested.emit);self.edit=button('수정',self.edit_requested.emit,icon_name='pencil');self.delete=button('삭제',self.delete_requested.emit,role='danger',icon_name='trash-2')
        rv.addWidget(row(self.complete,self.edit,self.delete));columns.addWidget(left,7);columns.addWidget(right,13);layout.addWidget(body,1)
        self.listing.currentRowChanged.connect(self.render_detail)

    def fill(self,selected,events,key=None):
        self.rows=tuple(e for e in events if e.day==selected.isoformat());fill_agenda(self.listing,self.rows,True,key);self.render_detail()

    def selected(self):
        i=self.listing.currentRow();return self.rows[i] if 0<=i<len(self.rows) else None

    def render_detail(self,*_):
        event=self.selected();self.detail.setPlainText(event_text(event) if event else '선택한 날짜에 일정이 없습니다.')
        for control in (self.complete,self.edit,self.delete):control.setEnabled(event is not None)
