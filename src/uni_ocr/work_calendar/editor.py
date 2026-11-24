"""Explicit calendar editing and input protection; no automatic completion."""
from dataclasses import asdict
from PySide6.QtCore import Qt,QDate
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLineEdit,QPlainTextEdit,
    QDateEdit,QComboBox,QDialogButtonBox,QMessageBox,QLabel,QScrollArea,QWidget)
from .color_picker import ColorPicker
from .rules import CalendarError,Event,KINDS,WEEKDAYS,description,first_date
from uni_ui.design import field_label,set_field_required


def ask(parent,title,text,action):
    from .design import common_owner,confirm
    if common_owner(parent) is not None:return confirm(parent,title,text,action)
    box=QMessageBox(QMessageBox.Icon.Question,title,text,parent=parent)
    box.setOption(QMessageBox.Option.DontUseNativeDialog,True)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setPalette(parent.palette())
    theme=getattr(parent,'theme',None)
    if theme is not None:box.setStyleSheet(theme.dialog_style())
    yes=box.addButton(action,QMessageBox.ButtonRole.AcceptRole)
    cancel=box.addButton('취소',QMessageBox.ButtonRole.RejectRole);box.setDefaultButton(cancel)
    box.exec();return box.clickedButton() is yes


class EventEditor(QDialog):
    def __init__(self,store,selected_day,parent,*,item=None):
        super().__init__(parent);self.store=store;self.item=item;self.saved=False
        self.theme=parent.theme;self.setPalette(self.theme.palette());self.setStyleSheet(self.theme.dialog_style())
        self.setWindowTitle('일정 수정' if item else '일정 등록');self.resize(600,570);self.setMinimumSize(420,360)
        screen=self.screen()
        if screen is not None:
            area=screen.availableGeometry()
            self.resize(max(420,min(600,area.width()-40)),max(360,min(570,area.height()-60)))
        outer=QVBoxLayout(self)
        notice=QLabel(f'{item.date} 회차부터 이후 일정에 적용합니다. 이전 회차와 완료 기록은 보존합니다.' if item and item.event.kind!='once' else '일정명과 날짜를 입력하세요. 완료 여부는 달력의 각 회차에서 직접 체크합니다.')
        notice.setWordWrap(True);outer.addWidget(notice)
        area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QScrollArea.Shape.NoFrame)
        form_widget=QWidget();form_widget.setObjectName('ownedDialogForm');form=QFormLayout(form_widget);form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        event=item.event if item else Event('',selected_day,weekday=QDate.fromString(selected_day,Qt.DateFormat.ISODate).dayOfWeek()-1)
        self.title=QLineEdit(event.title);self.title.setAccessibleName('일정명')
        self.date=QDateEdit(QDate.fromString(event.anchor,Qt.DateFormat.ISODate));self.date.setCalendarPopup(True)
        self.date.setDateRange(QDate(1,1,1),QDate(9999,12,31));self.date.setDisplayFormat('yyyy-MM-dd');self.date.setAccessibleName('일정 기준 날짜')
        self.kind=QComboBox();self.kind.setAccessibleName('반복 주기')
        for key,value in KINDS.items():self.kind.addItem(value,key)
        self.kind.setCurrentIndex(self.kind.findData(event.kind))
        self.weekday=QComboBox();self.weekday.addItems(WEEKDAYS);self.weekday.setCurrentIndex(event.weekday);self.weekday.setAccessibleName('매주 반복 요일')
        self.details=QPlainTextEdit(event.details);self.details.setAccessibleName('일정 상세 내용');self.details.setMinimumHeight(140)
        self.colors=ColorPicker(event.color_key,self.theme,title=event.title,done=bool(item and item.done))
        self.title.textChanged.connect(self.colors.set_title)
        self.rule_text=QLabel();self.rule_text.setWordWrap(True)
        self.required_labels={self.title:field_label('일정명',self.title,required=True),self.date:field_label('기준 날짜',self.date,required=True)}
        self.weekday_label=field_label('요일',self.weekday)
        form.addRow(self.required_labels[self.title],self.title);form.addRow(self.required_labels[self.date],self.date)
        form.addRow('반복',self.kind);form.addRow(self.weekday_label,self.weekday);form.addRow('표시 색상',self.colors);form.addRow(self.rule_text)
        form.addRow('내용',self.details);area.setWidget(form_widget);outer.addWidget(area,1)
        self.status=QLabel();self.status.setWordWrap(True);self.status.setAccessibleName('일정 저장 안내');outer.addWidget(self.status)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        self.save_button=buttons.button(QDialogButtonBox.StandardButton.Save);self.save_button.setText('저장');self.save_button.setObjectName('workspacePrimary')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('취소')
        buttons.accepted.connect(self.save);buttons.rejected.connect(self.reject);outer.addWidget(buttons)
        self.title.textChanged.connect(self.update_rule);self.kind.currentIndexChanged.connect(self.update_rule)
        self.date.dateChanged.connect(self.update_rule);self.weekday.currentIndexChanged.connect(self.update_rule)
        self.original=asdict(self.value());self.update_rule()
        tab=(self.title,self.date,self.kind,self.weekday,*self.colors.buttons.values(),self.details,self.save_button)
        for a,b in zip(tab,tab[1:]):QWidget.setTabOrder(a,b)
        from .design import common_owner,style_editor
        if common_owner(parent) is not None:style_editor(self)
        from work_drafts import attach_calendar
        attach_calendar(self,buttons)

    def value(self):
        return Event(self.title.text(),self.date.date().toString(Qt.DateFormat.ISODate),self.details.toPlainText(),self.kind.currentData(),self.weekday.currentIndex(),self.colors.key)

    def dirty(self):return asdict(self.value())!=self.original

    def update_rule(self,*_):
        value=self.value();self.weekday.setEnabled(value.kind=='weekly')
        set_field_required(self.weekday_label,'요일',self.weekday,required=value.kind=='weekly')
        self.save_button.setEnabled(bool(value.title.strip()))
        upcoming=first_date(value,self.item.date if self.item and self.item.event.kind!='once' else None)
        self.rule_text.setText(description(value)+'\n'+('적용 첫 일정: '+upcoming if upcoming else '적용 가능한 날짜를 확인해 주세요.')+'\n지정일이 없는 달은 그달 말일에 표시합니다. 격월은 기준 월의 간격을 유지합니다.')

    def save(self):
        try:
            if self.draft_session.defer_incomplete():return
            if not self.draft_session.begin():return
            if self.item:self.store.change(self.item,self.value(),scope='following')
            else:self.saved_series=self.store.add(self.value())
        except CalendarError as exc:
            self.status.setText(str(exc));return
        if self.item:self.saved_series=self.item.series
        self.draft_session.finished(self.saved_series)
        self.saved=True;super().accept()

    def reject(self):
        from work_input_guard import leave_once
        with leave_once(self) as allowed:
            if not allowed:return
            if self.dirty() and not ask(self,'미저장 일정','저장하지 않은 입력이 있습니다. 입력을 버리고 닫을까요?','입력 버리기'):return
            super().reject()
