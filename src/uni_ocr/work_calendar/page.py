"""A generic calendar. Human-facing editing stays local and explicit."""
from collections import defaultdict
from PySide6.QtCore import Qt,QDate,QSignalBlocker,QTimer,QItemSelectionModel
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QDateEdit,
    QComboBox,QStackedWidget,QSplitter,QLabel)
from ui_layout import ElidingLabel
from .rules import CalendarError,description,first_date
from .editor import EventEditor,ask
from .views import MonthGrid,WeekBoard,OccurrenceList
from .detail import OccurrenceDetail
from .density import CalendarDensity,DEFAULT_STATUS


class CalendarPage(QWidget):
    def __init__(self,store):
        super().__init__();self.store=store;self.editor=None;self.selected=None;self.rows=[]
        self.positions={};self.scroll_epoch=0;self.layout_small=None;self.view_context=None
        self.setObjectName('workCalendar')
        from uni_ui.workspace import THEMES
        self.theme=THEMES['dark']
        outer=QVBoxLayout(self);outer.setContentsMargins(16,12,16,8);outer.setSpacing(8)
        self.header=QWidget();self.header_layout=QVBoxLayout(self.header);self.header_layout.setContentsMargins(0,0,0,0);self.header_layout.setSpacing(8)
        outer.addWidget(self.header)
        top=QHBoxLayout();self.top_row=top;self.title_label=self.label('달력','calendarTitle');top.addWidget(self.title_label);top.addStretch()
        self.mode=QComboBox();self.mode.setAccessibleName('달력 보기')
        for text,value in [('월력','month'),('주력','week'),('일력','day')]:self.mode.addItem(text,value)
        top.addWidget(self.mode);self.new_button=self.button('+ 일정 등록',self.new);self.new_button.setObjectName('workspacePrimary');top.addWidget(self.new_button);self.header_layout.addLayout(top)
        nav=QHBoxLayout();self.nav_row=nav;self.previous=self.button('‹',lambda:self.move(-1));self.previous.setAccessibleName('이전 기간')
        self.next=self.button('›',lambda:self.move(1));self.next.setAccessibleName('다음 기간')
        self.date=QDateEdit(QDate.currentDate());self.date.setDateRange(QDate(1,1,1),QDate(9999,12,31))
        self.date.setCalendarPopup(True);self.date.setDisplayFormat('yyyy-MM-dd');self.date.setAccessibleName('달력 선택 날짜')
        self.today=self.button('오늘',lambda:self.date.setDate(QDate.currentDate()))
        for widget in (self.previous,self.date,self.next,self.today):nav.addWidget(widget)
        self.period=ElidingLabel('');nav.addWidget(self.period,1);self.header_layout.addLayout(nav)
        self.views=QStackedWidget();outer.addWidget(self.views,1)
        self.month_page=QSplitter(Qt.Orientation.Horizontal);self.month=MonthGrid()
        self.month_side=QSplitter(Qt.Orientation.Vertical)
        side=QWidget();side.setObjectName('calendarListPanel');side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        side_layout=QVBoxLayout(side);self.month_list_layout=side_layout;side_layout.setContentsMargins(10,8,10,8);side_layout.setSpacing(6)
        self.month_list_caption=self.label('선택 날짜 일정','calendarSection');side_layout.addWidget(self.month_list_caption)
        self.day_heading=self.label('');side_layout.addWidget(self.day_heading)
        self.month_list=OccurrenceList();side_layout.addWidget(self.month_list,1)
        self.month_detail=OccurrenceDetail();self.month_side.addWidget(side);self.month_side.addWidget(self.month_detail)
        self.month_page.addWidget(self.month);self.month_page.addWidget(self.month_side)
        self.week_page=QWidget();week_layout=QVBoxLayout(self.week_page);week_layout.setContentsMargins(0,0,0,0);week_layout.setSpacing(8)
        self.week=WeekBoard();self.week_detail=OccurrenceDetail(weekly=True)
        week_layout.addWidget(self.week,1);week_layout.addWidget(self.week_detail)
        self.week_detail.folded.connect(self.size_week_detail)
        self.day_page=QSplitter();day_box=QWidget();day_layout=QVBoxLayout(day_box);day_layout.setContentsMargins(0,0,0,0);day_layout.setSpacing(6)
        self.day_caption=self.label('','calendarCaption');self.day_list=OccurrenceList(two_lines=True)
        day_layout.addWidget(self.day_caption);day_layout.addWidget(self.day_list,1)
        self.day_detail=OccurrenceDetail();self.day_page.addWidget(day_box);self.day_page.addWidget(self.day_detail)
        for split in (self.month_page,self.month_side,self.day_page):
            for index in range(2):split.setCollapsible(index,False)
        for widget in (self.month_page,self.week_page,self.day_page):self.views.addWidget(widget)
        self.empty=self.label('');outer.addWidget(self.empty)
        for detail in self.detail_panels:
            detail.edit_requested.connect(self.edit);detail.delete_requested.connect(self.remove)
        self.status=self.label(DEFAULT_STATUS,'calendarStatus');outer.addWidget(self.status)
        self.density=CalendarDensity(self)
        self.month.picked.connect(self.date.setDate);self.week.picked.connect(self.date.setDate)
        self.lists=(self.month_list,self.day_list,*self.week.columns)
        for listing in self.lists:listing.chosen.connect(self.choose);listing.toggled.connect(self.complete)
        self.mode.currentIndexChanged.connect(self.view_changed);self.date.dateChanged.connect(self.date_changed)
        self.apply_workspace_theme(self.theme);self.relayout();self.refresh();self.density.update();QTimer.singleShot(0,self.seed_ratios)
        if getattr(store,'migration_backup',None):
            self.message('달력 표시 색상을 사용할 수 있습니다. 이전 자료의 백업을 보관했습니다.')
            self.status.setToolTip(str(store.migration_backup))

    @property
    def detail_panels(self):return (self.month_detail,self.week_detail,self.day_detail)

    @property
    def active_detail(self):return self.detail_panels[self.mode.currentIndex()]

    @property
    def edit_button(self):return self.active_detail.edit

    @property
    def delete_button(self):return self.active_detail.delete

    @property
    def details(self):return self.active_detail.document

    @property
    def subject(self):return self.active_detail.document

    def relayout(self):
        state=(self.width()<1100,self.width()<760)
        if self.layout_small!=state:
            self.layout_small=state;month_small,day_small=state
            self.month_page.setOrientation(Qt.Orientation.Vertical if month_small else Qt.Orientation.Horizontal)
            self.month_side.setOrientation(Qt.Orientation.Horizontal if month_small else Qt.Orientation.Vertical)
            self.day_page.setOrientation(Qt.Orientation.Vertical if day_small else Qt.Orientation.Horizontal)
            self.month_page.setSizes([140,180] if month_small else [1360,500])
            self.month_side.setSizes([200,400] if month_small else [600,400])
            self.day_page.setSizes([120,200] if day_small else [350,650])
        self.size_week_detail()
        self.sync_month_minimum()

    def sync_month_minimum(self):
        self.month_detail.sync_minimum()
        self.month_side.setMinimumHeight(0)
        if self.density.compact and self.month_side.orientation()==Qt.Orientation.Vertical:
            self.month_side.setMinimumHeight(self.month_side.minimumSizeHint().height())

    def seed_ratios(self):
        self.relayout()
        if self.month_side.orientation()==Qt.Orientation.Vertical:self.month_side.setSizes([600,400])
        if self.day_page.orientation()==Qt.Orientation.Horizontal:self.day_page.setSizes([350,650])

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'density'):self.density.update()
        if hasattr(self,'week_detail'):self.relayout();QTimer.singleShot(0,self.size_week_detail)
        if self.property('commonCalendarDesign'):
            from .design import fit_page
            fit_page(self)

    def size_week_detail(self):
        available=max(220,self.views.height())
        height=min(300,max(118,int(available*.34))) if self.week_detail.expanded else 46
        if self.property('commonCalendarDesign'):
            height=min(320,max(128,int(available*.34))) if self.week_detail.expanded else 72
        if self.views.currentWidget() is self.week_page:self.week_detail.setFixedHeight(height)
        else:
            # An inactive weekly detail must not impose its former large-window
            # fixed height on month/day when the user makes the window smaller.
            self.week_detail.setMinimumHeight(0);self.week_detail.setMaximumHeight(height)

    def scroll_snapshot(self):
        return ([w.verticalScrollBar().value() for w in self.lists],self.week.horizontalScrollBar().value())

    def restore_scroll(self,positions):
        self.scroll_epoch+=1;epoch=self.scroll_epoch
        def restore():
            if epoch!=self.scroll_epoch:return
            for listing,value in zip(self.lists,positions[0]):
                listing.doItemsLayout();listing.verticalScrollBar().setValue(value)
            self.week.horizontalScrollBar().setValue(positions[1])
        QTimer.singleShot(0,restore)

    def date_changed(self):
        self.scroll_epoch+=1
        previous=self.selected;previous_date=self.view_context[1] if self.view_context else None
        if self.selected is not None and self.selected.date!=self.date.date().toString(Qt.DateFormat.ISODate):self.selected=None
        if self.refresh(reset_scroll=True):self.positions.clear();self.message('선택한 날짜의 목록을 처음부터 표시합니다.')
        elif previous_date:
            with QSignalBlocker(self.date):self.date.setDate(QDate.fromString(previous_date,Qt.DateFormat.ISODate))
            self.choose(previous)

    def view_changed(self):
        if self.view_context is not None:self.positions[self.view_context]=self.scroll_snapshot()
        target=(self.mode.currentData(),self.date.date().toString(Qt.DateFormat.ISODate))
        self.refresh()
        if target in self.positions:self.restore_scroll(self.positions[target])
        self.size_week_detail()

    @staticmethod
    def label(text,name=''):
        result=QLabel(text);result.setTextFormat(Qt.TextFormat.PlainText);result.setWordWrap(True);result.setObjectName(name);return result

    @staticmethod
    def button(text,callback):
        result=QPushButton(text);result.clicked.connect(callback);return result

    def bounds(self):
        value=self.date.date();mode=self.mode.currentData()
        if mode=='month':
            first=QDate(value.year(),value.month(),1);begin=first.addDays(1-first.dayOfWeek());end=begin.addDays(41)
        elif mode=='week':begin=value.addDays(1-value.dayOfWeek());end=begin.addDays(6)
        else:begin=end=value
        begin=max(begin,QDate(1,1,1));end=min(end,QDate(9999,12,31))
        return begin.toString(Qt.DateFormat.ISODate),end.toString(Qt.DateFormat.ISODate)

    def move(self,amount):
        value=self.date.date();mode=self.mode.currentData()
        target=value.addMonths(amount) if mode=='month' else value.addDays(amount*(7 if mode=='week' else 1))
        if QDate(1,1,1)<=target<=QDate(9999,12,31):self.date.setDate(target)

    def refresh(self,*_,reset_scroll=False):
        positions=self.scroll_snapshot()
        key=self.selected.key if self.selected else None
        try:
            first,last=self.bounds();rows=self.store.occurrences(first,last)
        except CalendarError as exc:self.show_error(str(exc));return False
        self.rows=rows;by_day=defaultdict(list)
        for row in rows:by_day[row.date].append(row)
        selected=self.date.date();value=selected.toString(Qt.DateFormat.ISODate)
        mode=self.mode.currentData();self.views.setCurrentIndex(self.mode.currentIndex())
        self.period.setText(selected.toString('yyyy년 M월') if mode=='month' else first+' ~ '+last if mode=='week' else selected.toString('yyyy년 M월 d일'))
        if mode=='month':self.month.fill(selected,by_day,self.theme);self.month_list.fill(by_day[value],self.theme,key)
        elif mode=='week':self.week.fill(selected,by_day,self.theme,key)
        else:self.day_list.fill(by_day[value],self.theme,key)
        pending=sum(not r.done for r in by_day[value]);completed=len(by_day[value])-pending
        self.day_heading.setText(value+' · 미완료 '+str(pending)+' · 완료 '+str(completed))
        self.day_caption.setText(self.day_heading.text())
        self.empty.setText('등록된 일정이 없습니다. + 일정 등록으로 추가하세요.' if not rows else ('주력은 월~일 7열입니다. 좁은 창에서는 가로로 스크롤하세요.' if mode=='week' else '체크하면 이 회차만 저장됩니다. 완료는 실제 입금 확인과 별개입니다.'))
        self.density.set_summary(selected,pending,completed,bool(rows if mode=='week' else by_day[value]))
        visible=rows if mode=='week' else by_day[value]
        self.choose(next((r for r in visible if r.key==key),None))
        self.view_context=(mode,value)
        self.restore_scroll(([0]*len(self.lists),0) if reset_scroll else positions)
        return True

    def choose(self,item):
        self.selected=item
        for listing in self.lists:
            with QSignalBlocker(listing):
                current=None
                for index in range(listing.count()):
                    row=listing.item(index)
                    selected=item is not None and row.data(Qt.ItemDataRole.UserRole).key==item.key
                    row.setSelected(selected)
                    if selected:current=row
                # Focus restored after a modal must use the highlighted occurrence,
                # rather than Qt's previously current (but unselected) row.
                listing.setCurrentItem(current,QItemSelectionModel.SelectionFlag.NoUpdate)
        for detail in self.detail_panels:detail.fill(item,self.theme)

    def show_error(self,text):
        self.status.setText(text);self.status.setProperty('failed',True);self.status.style().unpolish(self.status);self.status.style().polish(self.status)
        self.density.sync_status()

    def message(self,text):
        self.status.setText(text);self.status.setProperty('failed',False);self.status.style().unpolish(self.status);self.status.style().polish(self.status)
        self.density.sync_status()

    def complete(self,item,done):
        if item is None:return
        positions=self.scroll_snapshot()
        try:self.store.set_done(item,done)
        except CalendarError as exc:
            for listing in self.lists:
                with QSignalBlocker(listing):
                    for index in range(listing.count()):
                        row=listing.item(index)
                        if row.data(Qt.ItemDataRole.UserRole).key==item.key:row.setCheckState(Qt.CheckState.Checked if item.done else Qt.CheckState.Unchecked)
            self.refresh();self.restore_scroll(positions);self.show_error(str(exc));return
        refreshed=self.refresh();self.restore_scroll(positions)
        if refreshed:self.message('이 회차의 완료 상태를 저장했습니다. 다른 날짜와 선택은 변경하지 않았습니다.')
        else:self.show_error('완료 상태 저장 후 목록을 갱신하지 못했습니다. 달력을 다시 열어 저장된 상태를 확인해 주세요.')

    def open_editor(self,item=None):
        if self.editor is not None:return
        original_date=self.date.date();positions=self.scroll_snapshot()
        editor=EventEditor(self.store,self.date.date().toString(Qt.DateFormat.ISODate),self,item=item);self.editor=editor
        try:
            editor.exec()
            if editor.saved:
                upcoming=first_date(editor.value(),item.date if item and item.event.kind!='once' else None)
                if upcoming:
                    with QSignalBlocker(self.date):self.date.setDate(QDate.fromString(upcoming,Qt.DateFormat.ISODate))
                self.refresh(reset_scroll=self.date.date()!=original_date)
                self.choose(next((r for r in self.rows if r.series==editor.saved_series and r.date==upcoming),None))
                if self.date.date()==original_date:self.restore_scroll(positions)
                self.message('일정을 저장했습니다.')
        finally:self.editor=None;editor.deleteLater()

    def new(self):self.open_editor()
    def edit(self):
        if self.selected is not None and not self.selected.archived:self.open_editor(self.selected)

    def remove(self):
        item=self.selected
        if item is None or item.archived:return
        text=(f'{item.date} 회차부터 이후의 반복 일정을 삭제할까요? 이전 회차와 완료 기록은 남습니다.' if item.event.kind!='once' else '선택한 일정을 삭제할까요? 완료한 기록은 남습니다.')
        if not ask(self,'일정 삭제',text,'삭제'):return
        try:self.store.remove(item,scope='following')
        except CalendarError as exc:self.show_error(str(exc));return
        self.refresh();self.message('선택한 일정의 삭제 범위를 적용했습니다. 이전 회차와 완료 기록은 보존했습니다.')

    def may_leave(self):return self.editor is None

    def prepare_close(self):
        if self.editor is None:return True
        from work_input_guard import leave_once
        with leave_once(self.editor) as allowed:
            if not allowed:return False
            if self.editor.dirty() and not ask(self.editor,'미저장 일정','일정 입력을 버리고 종료할까요?','입력 버리기'):return False
            self.editor.done(0);return True

    def apply_workspace_theme(self,theme):
        if self.property('commonCalendarDesign'):
            self.apply_common_design()
            if hasattr(self,'status'):self.refresh()
            return
        self.theme=theme;self.setPalette(theme.palette())
        self.update_style()
        if hasattr(self,'status'):self.refresh()

    def update_style(self):
        if self.property('commonCalendarDesign'):
            from .design import style_page
            style_page(self);return
        theme=self.theme
        self.setStyleSheet(theme.content_style()+f'''
QWidget#workCalendar {{background:{theme.background};color:{theme.text};}}
QLabel {{color:{theme.text};}}
QLabel#calendarTitle {{font-size:23px;font-weight:600;}}
QLabel#calendarCaption {{font-size:12px;color:{theme.muted};}}
QLabel#calendarSection {{font-size:13px;font-weight:600;}}
QLabel#calendarStatus {{font-size:12px;color:{theme.muted};}}
QLabel#calendarStatus[failed="true"] {{color:{'#FFBCC5' if theme.name=='dark' else '#A4273A'};}}
QPushButton {{min-height:22px;padding:4px 10px;}}
QDateEdit,QComboBox {{padding:4px 8px;}}
QPushButton[selectedDay="true"] {{background:{theme.selection};border:1px solid {theme.accent};}}
QWidget#calendarDetail,QWidget#calendarListPanel {{background:{theme.surface};border-radius:7px;}}
QWidget#calendarWeekContent,QWidget#calendarWeekColumn {{background:{theme.background};}}
QTableWidget {{border:0;}}
QListWidget {{background:{theme.background};border:0;outline:0;}}
QListWidget::item {{padding:0;border:0;}}
QListWidget::item:selected {{background:{theme.selection};color:{theme.text};}}
QTableWidget::item:selected {{background:{theme.selection};color:{theme.text};border:1px solid {theme.accent};}}
QTextBrowser {{background:{theme.background};color:{theme.text};padding:8px;border:0;font-size:14px;}}
QSplitter::handle {{background:{theme.background};}}
QScrollArea {{border:0;}}
'''+self.density.style())
        self.sync_month_minimum()

    def apply_common_design(self):
        from .design import apply_calendar_design
        apply_calendar_design(self)
