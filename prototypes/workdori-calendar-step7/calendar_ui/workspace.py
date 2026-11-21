"""N12-N14 prototype controller. No DB, recurrence engine or production imports."""
from datetime import date
from PySide6.QtCore import Signal,QDate,Qt,QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QTabWidget
from uni_ui.design import label,button,panel,row,date_edit,apply_design,Prompt,line_edit
from .views import MonthView,WeekView,DayView
from .tasks import TodoPanel
from .editor import EventDialog

SCREENS={'N12':'달력 및 할 일','N13':'주력','N14':'일력'}
FAIL='시연용 저장 오류가 발생했습니다. 오류 원인은 확인되지 않았습니다.\n입력 내용을 유지했으며 다른 화면으로 이동하지 않았습니다.'


class CalendarWorkspace(QWidget):
    screen_changed=Signal(str)

    def __init__(self,ports):
        super().__init__();self.ports=ports;self.dialog=None;self.editor=None;self.current_code='N12';self.current_day=date(2026,11,19)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        layout=QVBoxLayout(self);layout.setContentsMargins(32,32,32,24);layout.setSpacing(24)
        layout.addWidget(label('달력 및 할 일','title'))
        layout.addWidget(label('N12~N14 UI 단독 검토 · 합성 자료 · 반복 계산·DB 저장은 연결하지 않았습니다.','muted'))
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        self.calendar_region,cal=panel('일정');self.todo_region,tasks=panel('할 일')
        columns.addWidget(self.calendar_region,2);columns.addWidget(self.todo_region,1);layout.addWidget(body,1)
        self.date=date_edit(self.current_day);self.today=button('오늘',lambda:self.date.setDate(QDate(2026,11,19)))
        self.new=button('일정',lambda:self.edit_event(None),icon_name='plus')
        cal.addWidget(row(self.date,self.today,self.new,stretch=True))
        self.tabs=QTabWidget();self.month=MonthView();self.week=WeekView();self.day=DayView()
        for name,widget in zip(('월력','주력','일력'),(self.month,self.week,self.day)):self.tabs.addTab(widget,name)
        cal.addWidget(self.tabs,1);self.todo=TodoPanel();tasks.addWidget(self.todo,1)
        self.date.dateChanged.connect(self.date_changed);self.tabs.currentChanged.connect(self.view_changed)
        self.month.picked.connect(self.pick_day);self.month.shift.connect(lambda delta:self.date.setDate(self.date.date().addMonths(delta)))
        self.week.changed.connect(lambda:self.refresh(keep_day=True))
        self.week.edit_requested.connect(lambda:self.edit_event(self.week.selected(),'dense' if self.week.scene.currentIndex()==1 else 'normal'))
        self.week.delete_requested.connect(lambda:self.delete_event(self.week.selected(),'dense' if self.week.scene.currentIndex()==1 else 'normal'))
        self.day.edit_requested.connect(lambda:self.edit_event(self.day.selected()));self.day.delete_requested.connect(lambda:self.delete_event(self.day.selected()))
        self.day.complete_requested.connect(self.complete)
        self.todo.add_requested.connect(self.add_task);self.todo.edit_requested.connect(self.edit_task)
        self.todo.delete_requested.connect(self.delete_task);self.todo.done_requested.connect(self.complete_task)
        apply_design(self);self.refresh();self.todo.fill(self.ports.tasks())

    @property
    def busy(self):return self.editor is not None or self.dialog is not None

    def show_screen(self,code):
        if code not in SCREENS:raise ValueError('Unknown calendar preview screen')
        if self.busy:return False
        self.tabs.setCurrentIndex(tuple(SCREENS).index(code));return True

    def view_changed(self,index):
        if self.busy:
            with QSignalBlocker(self.tabs):self.tabs.setCurrentIndex(tuple(SCREENS).index(self.current_code))
            return
        self.current_code=tuple(SCREENS)[index];self.screen_changed.emit(self.current_code)

    def date_changed(self,value):
        if self.busy:
            with QSignalBlocker(self.date):self.date.setDate(QDate(self.current_day.year,self.current_day.month,self.current_day.day))
            return
        self.current_day=value.toPython();self.refresh()
        self.day.listing.verticalScrollBar().setValue(0);self.week.listing.verticalScrollBar().setValue(0)

    def pick_day(self,day):
        self.date.setDate(QDate(day.year,day.month,day.day));self.show_screen('N14')

    def refresh(self,*,keep_day=False,key=None):
        normal=self.ports.events('normal');weekly=self.ports.events('dense' if self.week.scene.currentIndex()==1 else 'normal')
        self.month.fill(self.current_day,normal);self.week.fill(self.current_day,weekly,keep_day=keep_day);self.day.fill(self.current_day,normal,key)

    def edit_event(self,event,scene='normal'):
        if self.busy:return
        editor=EventDialog(self,event);self.editor=editor;day=self.current_day.isoformat()
        def save(after):
            try:key=self.ports.save_event(event.key if event else None,day,editor.title_input.text().strip(),editor.body_input.toPlainText(),scene)
            except Exception:editor.error.setText(FAIL);editor.error.show();return
            editor.saved();self.refresh(keep_day=True,key=key)
            if after is not None:after()
        editor.save_requested.connect(save)
        def finished(*_):self.editor=None;editor.deleteLater()
        editor.finished.connect(finished);editor.open()

    def complete(self):
        event=self.day.selected()
        if event is None or self.busy:return
        scroll=self.day.listing.verticalScrollBar().value()
        try:self.ports.set_event_done(event.key,not event.done)
        except Exception:self.prompt('저장 실패',FAIL);return
        self.refresh(keep_day=True,key=event.key);self.day.listing.verticalScrollBar().setValue(scroll)

    def delete_event(self,event,scene='normal'):
        if event is None or self.busy:return
        def picked(choice):
            if choice!='confirm':return
            try:self.ports.remove_event(event.key,scene)
            except Exception:self.prompt('저장 실패',FAIL);return
            self.refresh(keep_day=True)
        self.prompt('일정 삭제 시연',event.title+'\n이 합성 표시 항목만 삭제합니다. 반복 일정 수정 범위는 연결하지 않았습니다.',(('취소','cancel'),('삭제','confirm')),picked)

    def add_task(self):
        value=self.todo.input.text().strip()
        if not value:self.todo.notice.setText('할 일을 입력한 뒤 추가해 주세요.');return
        try:self.ports.save_task(None,value)
        except Exception:self.todo.notice.setText(FAIL);return
        self.todo.fill(self.ports.tasks());self.todo.input.clear()

    def complete_task(self,task,done):
        card=self.todo.cards[task.key]
        try:self.ports.set_task_done(task.key,done)
        except Exception:
            with QSignalBlocker(card.check):card.check.setChecked(card.saved_done)
            self.todo.notice.setText(FAIL);return
        card.saved_done=done
        self.todo.notice.setText('완료 표시를 바꿨습니다. 시제품 실행 중에만 유지됩니다.')

    def edit_task(self,task):
        self.todo.cards[task.key].more.setChecked(False)
        if self.busy:return
        d=Prompt(self,'할 일 수정','업무명을 수정하세요.',(('취소','cancel'),('저장','save')));field=line_edit(task.title);self.task_edit=field;d.add_content(field)
        field.textChanged.connect(lambda text:d.buttons['save'].setEnabled(bool(text.strip())))
        def save():
            if not field.text().strip():return
            try:self.ports.save_task(task.key,field.text().strip())
            except Exception:d.message.setText(FAIL);return
            self.todo.fill(self.ports.tasks());d.pick('save')
        d.buttons['save'].clicked.disconnect();d.buttons['save'].clicked.connect(save)
        self.open_dialog(d,None)

    def delete_task(self,task):
        self.todo.cards[task.key].more.setChecked(False)
        def picked(choice):
            if choice=='confirm':
                try:self.ports.remove_task(task.key)
                except Exception:self.todo.notice.setText(FAIL);return
                self.todo.fill(self.ports.tasks())
        self.prompt('할 일 삭제',task.title+'\n선택한 합성 할 일을 삭제할까요?',(('취소','cancel'),('삭제','confirm')),picked)

    def prompt(self,title,body,actions=(('닫기','close'),),callback=None):
        if self.busy:return
        self.open_dialog(Prompt(self,title,body,actions),callback)

    def open_dialog(self,dialog,callback):
        self.dialog=dialog
        def finished(*_):
            choice=dialog.choice;self.dialog=None;dialog.deleteLater()
            if callback is not None:callback(choice)
        dialog.finished.connect(finished);dialog.open()
