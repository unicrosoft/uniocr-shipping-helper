"""Explicit master selection for the current shipment/review; Apply is not Save."""
from copy import deepcopy
from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QComboBox
from uni_ui.design import apply_design, label, button, row, line_edit
from uni_data.reference_data import empty_snapshot, select_company
from shipping_store import ShippingError
from reference_ui import confirm, customer_caption, place_caption


class PlacePicker(QDialog):
    def __init__(self, editor):
        super().__init__(editor); self.editor = editor; self.result_reference = None
        self.setWindowTitle('거래처 · 납품 장소 선택'); self.resize(700, 420)
        outer = QVBoxLayout(self); form = QFormLayout()
        self.customer = QComboBox(); self.customer.addItem('거래처 선택', None)
        self.place = QComboBox()
        for r in editor.store.references.list('customers'):
            if r['state'] == 'ready' and r['active']: self.customer.addItem(customer_caption(r), r['id'])
        form.addRow('거래처', self.customer); form.addRow('납품 장소', self.place); outer.addLayout(form)
        self.preview = label(''); outer.addWidget(self.preview, 1)
        self.apply = button('현재 출고에 적용', self.accept_selection, primary=True)
        outer.addWidget(row(button('취소', self.reject), self.apply))
        self.customer.currentIndexChanged.connect(self.reload); self.place.currentIndexChanged.connect(self.preview_place)
        self.reload()
        current = editor.reference_value or {}
        self.customer.setCurrentIndex(max(0, self.customer.findData(current.get('customer_id'))))
        self.place.setCurrentIndex(max(0, self.place.findData(current.get('place_id'))))
        apply_design(self)

    def reload(self):
        self.place.blockSignals(True); self.place.clear(); self.place.addItem('장소 미선택', None)
        if self.customer.currentData():
            for r in self.editor.store.references.list('places', customer_id=self.customer.currentData()):
                if r['state'] == 'ready' and r['active']: self.place.addItem(place_caption(r), r['id'])
        self.place.blockSignals(False); self.preview_place()

    def candidate(self):
        return self.editor.store.references.select(self.editor.value(), customer_id=self.customer.currentData(), place_id=self.place.currentData())

    def preview_place(self):
        self.apply.setEnabled(bool(self.customer.currentData()))
        try:
            r = self.candidate()
            self.preview.setText('선택한 거래처: ' + r['customer_name'] + '\n\n납품 장소: ' + ((r['place_name'] or r['place_address']) if r['place_id'] else '미선택') + '\n주소: ' + r['place_address']
                + '\n담당자: ' + r['selected_contact'] + '\n연락처: ' + r['selected_phone'] + '\n\n현재 출고에만 적용합니다. 최종 저장은 출고 창의 저장 버튼으로 처리합니다.')
        except ShippingError as exc: self.preview.setText(str(exc)); self.apply.setEnabled(False)

    def accept_selection(self):
        try:
            proposal = self.candidate(); d = self.editor; before = d.value()
            delta = ['거래처: ' + before.customer + ' → ' + proposal['customer_name']]
            if proposal['place_id']:
                delta += ['하차지: ' + before.unloading_place + ' → ' + proposal['place_address'],
                          '담당자: ' + d.reference_contact.text() + ' → ' + proposal['contact'],
                          '연락처: ' + d.reference_phone.text() + ' → ' + proposal['phone']]
            elif (d.reference_value or {}).get('place_id'):
                delta += ['기존 납품 장소 연결은 해제합니다. 현재 입력된 주소·담당자·연락처는 유지합니다.']
            if not confirm(self, '현재 출고에 적용', '\n\n'.join(delta) + '\n\n원문과 다른 출고는 변경하지 않습니다.', '입력 반영'): return
            d.reference_value = proposal
            d.inputs['customer'].setText(proposal['customer_name'])
            if proposal['place_id']:
                d.inputs['unloading_place'].setText(proposal['place_address'])
                d.reference_contact.setText(proposal['contact']); d.reference_phone.setText(proposal['phone'])
            self.result_reference = proposal; d.reference_status.setText('기준정보 선택 · 이번 출고의 값은 저장 전에 수정할 수 있습니다.')
            self.accept()
        except ShippingError as exc: self.preview.setText(str(exc))


def install(editor, form):
    editor.reference_value = deepcopy(editor.record.reference)
    ref = editor.reference_value or {}
    editor.reference_contact = line_edit(ref.get('contact', '')); editor.reference_contact.setAccessibleName('납품 담당자')
    editor.reference_phone = line_edit(ref.get('phone', '')); editor.reference_phone.setAccessibleName('납품 연락처')
    editor.reference_select = button('거래처 · 납품 장소 선택', lambda: choose(editor))
    editor.reference_unlink = button('기준정보 연결 해제', lambda: unlink(editor))
    editor.reference_status = label('선택 당시 값 보존 · 이번 출고에서 수정 가능' if ref and ref.get('customer_id') else '기존 자유 입력 유지 · 기준정보 연결 없음', 'muted')
    editor.reference_controls = (editor.reference_select, editor.reference_unlink, editor.reference_status, editor.reference_contact, editor.reference_phone)
    def company_changed():
        try:
            editor.reference_value = select_company(editor.store, editor.reference_value, editor.shipping_company.currentData())
            editor.reference_status.setText('출고 회사: ' + (editor.reference_value['company_name'] or '미지정') + ' · 저장 전 입력 상태')
        except ShippingError as exc:
            editor.reference_status.setText(str(exc))
    editor.shipping_company.currentIndexChanged.connect(company_changed)
    if editor.record.reference is None and editor.shipping_company.currentData(): company_changed()
    def differences():
        r=editor.reference_value or {}
        if not r.get('customer_id'):return
        changed=[]
        for caption,current,source in (
            ('거래처',editor.inputs['customer'].text(),r['customer_name']),
            ('하차지',editor.inputs['unloading_place'].text(),r['place_address']),
            ('담당자',editor.reference_contact.text(),r['selected_contact']),
            ('연락처',editor.reference_phone.text(),r['selected_phone'])):
            if current!=source and (r.get('place_id') or caption=='거래처'):changed.append(caption)
        editor.reference_status.setText('이번 출고에서 수정: '+', '.join(changed)+' · 기준정보 원래 값은 유지합니다.' if changed else '기준정보 선택 · 선택 당시 값 보존')
    for control in (editor.inputs['customer'],editor.inputs['unloading_place'],editor.reference_contact,editor.reference_phone):control.textChanged.connect(differences)
    form.addRow(row(editor.reference_select, editor.reference_unlink)); form.addRow(editor.reference_status)
    form.addRow('납품 담당자', editor.reference_contact); form.addRow('납품 연락처', editor.reference_phone)


def value(editor, record):
    record.reference = deepcopy(editor.reference_value)
    if record.reference is None and (editor.reference_contact.text() or editor.reference_phone.text()): record.reference = empty_snapshot()
    if record.reference is not None:
        record.reference.update(contact=editor.reference_contact.text(), phone=editor.reference_phone.text())


def choose(editor):
    dialog = PlacePicker(editor); dialog.exec(); dialog.deleteLater()


def unlink(editor):
    if not confirm(editor, '기준정보 연결 해제', '거래처·납품 장소 연결을 해제할까요? 입력된 이름·주소·담당자·연락처는 그대로 둡니다.', '연결 해제'): return
    ref = deepcopy(editor.reference_value) if editor.reference_value else empty_snapshot()
    ref.update(customer_id=None, customer_revision=0, customer_name='', place_id=None, place_revision=0,
               place_name='', place_address='', selected_contact='', selected_phone='')
    editor.reference_value = ref; editor.reference_status.setText('연결 해제 · 입력값은 유지하며 저장을 눌러야 반영됩니다.')
