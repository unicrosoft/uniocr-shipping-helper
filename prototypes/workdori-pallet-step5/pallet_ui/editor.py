"""Existing sixteen AJ fields, fixed actions and independently scrolling form."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget,QVBoxLayout
from uni_ui.design import label,button,fields,panel,row,scroll

GROUPS=(
    ('전표 기본 정보',('전표 번호','파레트 유형','발송일','도착일','수량','이동 방향')),
    ('발송처 · 도착처',('발송처 회사명','도착처 회사명','발송처 담당자·연락처','도착처 담당자·연락처')),
    ('운송 정보',('운송회사','차량번호','운송 담당자','운송 연락처')),
    ('품목 · 비고',('품목','비고')),
)


class AJEditor(QWidget):
    save_requested=Signal()
    cancel_requested=Signal()
    demo_requested=Signal(str,str)

    def __init__(self,values,parent=None):
        super().__init__(parent);self.inputs={}
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(16)
        layout.addWidget(label('입력 시연 · 저장한 값은 이 시제품 실행 중에만 유지됩니다.','muted'))
        form=QWidget();body=QVBoxLayout(form);body.setContentsMargins(0,0,0,0);body.setSpacing(24)
        scan=button('스캔 예시 보기',lambda:self.demo_requested.emit('스캔 입력 예시','별도 합성 스캔 후보를 표시하는 위치입니다. 실제 OCR은 실행하지 않습니다.'),icon_name='scan-line')
        body.addWidget(row(label('스캔 후보를 확인한 뒤 입력값을 수정할 수 있습니다. 비고 외 항목 필수.','muted'),scan))
        for heading,captions in GROUPS:
            group,content=panel(heading);controls,inputs=fields([(key,values.get(key,'')) for key in captions])
            content.addWidget(controls);body.addWidget(group);self.inputs.update(inputs)
        body.addStretch();self.initial=self.values()
        self.area=scroll(form);layout.addWidget(self.area,1)
        self.dirty_label=label('변경 없음','muted');layout.addWidget(self.dirty_label)
        self.cancel=button('취소',self.cancel_requested.emit,icon_name='x')
        self.save=button('저장',self.save_requested.emit,primary=True,icon_name='save')
        self.footer=row(label('시제품 내부 저장 · 실제 출고·마감 상태는 바뀌지 않습니다.','muted'),self.cancel,self.save)
        self.footer.layout().setStretch(0,1);layout.addWidget(self.footer)
        for control in self.inputs.values():control.textChanged.connect(self.changed)

    def values(self):return {key:control.text() for key,control in self.inputs.items()}

    @property
    def dirty(self):return self.values()!=self.initial

    def changed(self):self.dirty_label.setText('미저장 변경 있음' if self.dirty else '변경 없음')

    def validate(self):
        missing=[key for key,control in self.inputs.items() if key!='비고' and not control.text().strip()]
        for key,control in self.inputs.items():
            control.setProperty('invalid',key in missing);control.style().unpolish(control);control.style().polish(control)
        return missing

    def accept_saved(self):self.initial=self.values();self.changed()
