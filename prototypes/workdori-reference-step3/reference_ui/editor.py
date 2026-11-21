"""Existing customer/product field groups with fixed save/cancel controls."""
from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout
from uni_ui.design import label, button, fields, panel, row, scroll

CUSTOMER_GROUPS = (
    ('거래처 기본 정보', ('거래처명','사업자번호','저장 구분','대표 연락처')),
    ('납품 장소', ('장소명','주소','담당자','연락처')),
    ('비고', ('메모','관련 기록')),
)
PRODUCT_GROUPS = (
    ('제품 기본 정보', ('제품명','규격','박스당 제품 수량','단위')),
    ('라벨 정보', ('라벨 종류','칸 수','한 줄당 제품 수량','폼텍9 파일')),
    ('적재 기준 · 비고', ('적재 기준','비고')),
)


class ReferenceEditor(QWidget):
    save_requested = Signal()
    cancel_requested = Signal()
    dirty_changed = Signal(bool)

    def __init__(self, kind, values, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.inputs = {}
        layout = QVBoxLayout(self); layout.setContentsMargins(0,0,0,0); layout.setSpacing(16)
        layout.addWidget(label('입력 시연 · 저장한 값은 이 시제품 실행 중에만 유지됩니다.', 'muted'))
        form = QWidget(); body = QVBoxLayout(form)
        body.setContentsMargins(0,0,0,0); body.setSpacing(24)
        groups = PRODUCT_GROUPS if kind.startswith('제품') else CUSTOMER_GROUPS
        for heading, captions in groups:
            group, content = panel(heading)
            controls, inputs = fields([(caption, values.get(caption,'')) for caption in captions])
            content.addWidget(controls); body.addWidget(group); self.inputs.update(inputs)
        body.addStretch()
        self.initial = self.values()
        for control in self.inputs.values(): control.textChanged.connect(self._changed)
        self.area = scroll(form); layout.addWidget(self.area,1)
        self.dirty_label = label('변경 없음','muted'); layout.addWidget(self.dirty_label)
        self.save = button('저장', self.save_requested.emit, primary=True, icon_name='save')
        self.cancel = button('취소', self.cancel_requested.emit, icon_name='x')
        self.footer = row(label('시제품 내부 저장 · 실제 출고·마감 상태는 바뀌지 않습니다.','muted'),self.cancel,self.save)
        self.footer.layout().setStretch(0,1); layout.addWidget(self.footer)

    def values(self):
        return {caption: control.text() for caption,control in self.inputs.items()}

    @property
    def dirty(self):
        return self.values() != self.initial

    def _changed(self):
        self.dirty_label.setText('미저장 변경 있음' if self.dirty else '변경 없음')
        self.dirty_changed.emit(self.dirty)

    def accept_saved(self):
        self.initial = self.values(); self._changed()
