"""Explicit dispatch preparation overrides; advisory suggestion never completes work."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QPlainTextEdit,QMessageBox
from shipping_ui import OptionalDate,button,combo,plain_label
from shipping_store import ShippingError
from dispatch_plan import suggest,needs_review,history_text
from uni_ui.design import field_label,set_field_required


class DispatchEditor(QDialog):
    def __init__(self,store,record,parent=None,*,regional_result=None):
        super().__init__(parent)
        self.store,self.record=store,record
        self.plan=store.dispatch_plan(record.id)
        self.saved=False
        self.setWindowTitle('배차 요청 예정 · 준비 시각')
        self.setMinimumSize(440,360)
        area=self.screen().availableGeometry()
        self.resize(min(650,area.width()-24),min(560,area.height()-48))
        layout=QVBoxLayout(self)
        recommendation=suggest(record)
        if regional_result is not None:
            from dispatch_plan import Suggestion
            recommendation=Suggestion(regional_result['day'],regional_result['clock'],regional_result['reason_text'])
        self.recommendation=plain_label('권장: '+(recommendation.day+' '+recommendation.clock+'경' if recommendation.day else '제안 없음'))
        layout.addWidget(self.recommendation)
        reason=plain_label(recommendation.reason if regional_result is None else '지역·업무시간 규칙의 계산 근거는 아래 기록에서 확인할 수 있습니다.')
        reason.setToolTip(recommendation.reason);layout.addWidget(reason)
        layout.addWidget(plain_label('준비 권장 시각이며 마감이 아닙니다. 저장하거나 시간이 지나도 체크리스트·출고 상태는 자동으로 바뀌지 않습니다.'))
        custom=bool(self.plan and self.plan.day)
        self.mode=combo({'suggested':'권장 시각만 표시','custom':'예정 시각 직접 지정'},'custom' if custom else 'suggested')
        layout.addWidget(self.mode)
        self.schedule=OptionalDate(self.plan.day if custom else recommendation.day,with_time=True,
                                   time_value=self.plan.clock if custom else recommendation.clock)
        row=self.schedule.layout()
        while row.count():row.takeAt(0)
        stacked=QVBoxLayout();stacked.setContentsMargins(0,0,0,0)
        day_row=QHBoxLayout();day_row.addWidget(self.schedule.known);day_row.addWidget(self.schedule.day);day_row.addStretch()
        clock_row=QHBoxLayout();clock_row.addWidget(self.schedule.time_known);clock_row.addWidget(self.schedule.time);clock_row.addStretch()
        stacked.addLayout(day_row);stacked.addLayout(clock_row);row.addLayout(stacked)
        self.date_caption=field_label('직접 지정 날짜',self.schedule.day);layout.addWidget(self.date_caption)
        layout.addWidget(self.schedule)
        self.changed=plain_label('상차 일정이 변경되었습니다. 저장된 예정 시각은 그대로입니다. 확인 후 저장하면 새 상차 일정을 기준으로 확인한 기록을 남깁니다.' if needs_review(record,self.plan) else '')
        self.changed.setStyleSheet('color:#a44520;');layout.addWidget(self.changed)
        layout.addWidget(plain_label('권장만 표시로 바꿔 저장하면 직접 지정한 값을 해제합니다. 이전 변경 이력은 유지됩니다.'))
        self.history=QPlainTextEdit();self.history.setReadOnly(True)
        self.history.setPlaceholderText('아직 직접 지정한 이력이 없습니다.')
        self.history.setPlainText((recommendation.reason+'\n\n배차 예정 변경 이력\n' if regional_result is not None else '')+history_text(store.dispatch_history(record.id)))
        layout.addWidget(self.history,1)
        self.error=plain_label();self.error.setStyleSheet('color:#b42318;');layout.addWidget(self.error)
        actions=QHBoxLayout();actions.addStretch()
        self.save_button=button('저장',self.save);actions.addWidget(self.save_button)
        actions.addWidget(button('취소',self.reject));layout.addLayout(actions)
        self.mode.currentIndexChanged.connect(self.update_mode)
        self.update_mode();self.initial=self.value()

    def update_mode(self):
        custom=self.mode.currentData()=='custom';self.schedule.setEnabled(custom)
        set_field_required(self.date_caption,'직접 지정 날짜',self.schedule.day,required=custom)

    def value(self):
        custom=self.mode.currentData()=='custom'
        return (self.mode.currentData(),self.schedule.value() if custom else '',self.schedule.time_value() if custom else '')

    def save(self):
        if self.saved:return
        mode,day,clock=self.value()
        if mode=='custom' and not day:
            self.error.setText('직접 지정하려면 날짜를 선택해 주세요. 시각은 미정으로 둘 수 있습니다.');return
        self.save_button.setEnabled(False)
        try:
            self.plan=self.store.save_dispatch_plan(self.record.id,day,clock,
                revision=self.plan.revision if self.plan else 0,shipment_version=self.record.version)
        except ShippingError as exc:
            self.error.setText(str(exc));self.save_button.setEnabled(True);return
        self.saved=True;self.accept()

    def reject(self):
        if self.value()!=self.initial:
            answer=QMessageBox.question(self,'배차 예정 편집 취소','저장하지 않은 예정 시각 변경을 버릴까요?',
                QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)
            if answer!=QMessageBox.StandardButton.Discard:return
        super().reject()
