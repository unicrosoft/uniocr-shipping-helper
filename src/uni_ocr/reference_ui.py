"""Real reference forms; UI borrows the independently testable reference repository."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QComboBox, QCheckBox, QSplitter, QTableWidgetItem)
import _uni_ui_library
from uni_ui.design import apply_design, label, button, line_edit, multiline_edit, row, scroll, table, Prompt
from uni_ui.design import field_label,AutomaticSaveState
from shipping_store import ShippingError
from uni_data.reference_data import MASTER_FIELDS, business_key

TITLES = {'companies': '우리 업체', 'customers': '거래처', 'places': '납품 장소'}
CAPTIONS = {'name': '이름', 'display_name': '문서 표기명', 'business_number': '사업자번호', 'address': '주소',
    'contact': '담당자', 'phone': '연락처', 'memo': '메모', 'related_record': '관련 기록', 'customer_id': '거래처'}
CUSTOMER_REQUIRED = ('name', 'business_number')


def required_fields(kind,record=None):
    if kind=='companies':
        return ('name','display_name') if record and record['id'] in ('jiwoo','hyundai') else ('name','display_name','business_number')
    return CUSTOMER_REQUIRED if kind=='customers' else ('customer_id','address','contact','phone')


def customer_caption(record):
    name = record['name'] or '이름 미입력 · 임시'
    return name + (' · ' + record['business_number'] if record['business_number'] else '')


def place_caption(record):
    return record['name']+' · '+record['address'] if record['name'] else record['address'] or '주소 미입력 · 임시'


def duplicate_text(matches):
    return '같은 사업자번호의 다른 거래처 '+str(len(matches))+'건이 있습니다. 기존 거래처와 납품 장소를 확인해 주세요.' if matches else ''


def confirm(parent, title, body, action):
    dialog = Prompt(parent, title, body, (('취소', 'cancel'), (action, 'confirm')))
    dialog.exec()
    return dialog.choice == 'confirm'


class ReferenceEditor(QDialog):
    def __init__(self, owner, kind, record=None, *, customer_id=None, parent=None):
        super().__init__(parent)
        self.owner = owner; self.kind = kind; self.record = record; self.saved = None
        self.required_fields=required_fields(kind,record)
        # This form already opts into the common light design. Keep the shell's
        # dialog theme from replacing only its text/input colors on show.
        self.setProperty('uniDesignDialogRoot', True)
        self.setWindowTitle(TITLES[kind] + (' 수정' if record else ' 등록'))
        self.resize(760, 680); self.setMinimumSize(480, 360)
        outer = QVBoxLayout(self)
        outer.addWidget(label(self.windowTitle(), 'section'))
        self.inputs = {}; self.field_labels = {}; body = QWidget(); form = QFormLayout(body)
        form.setSpacing(16); form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for key in MASTER_FIELDS[kind]:
            if key == 'customer_id':
                control = QComboBox()
                for customer in owner.references.list('customers'):
                    control.addItem(customer_caption(customer), customer['id'])
                control.setCurrentIndex(control.findData(record[key] if record else customer_id))
                control.setEnabled(record is None)
            else:
                control = line_edit(record[key] if record else '')
            caption = {'companies':'업체명','customers':'거래처명','places':'장소명'}[kind] if key == 'name' else CAPTIONS[key]
            required = key in self.required_fields
            control.setAccessibleName(TITLES[kind] + ' ' + caption + (' 필수' if required else ''))
            caption_label = field_label(caption,control,required=required)
            self.field_labels[key] = caption_label
            self.inputs[key] = control; form.addRow(caption_label, control)
        self.state = QComboBox(); self.state.addItem('임시 저장', 'draft'); self.state.addItem('정식 저장', 'ready')
        self.state.setCurrentIndex(self.state.findData(record['state'] if record else 'draft'))
        self.active = QCheckBox('사용 중'); self.active.setChecked(bool(record['active']) if record else True)
        form.addRow('저장 구분 (자동)', self.state); form.addRow(self.active)
        outer.addWidget(scroll(body), 1)
        self.notice = label('새 업체 정식 저장: 업체명·문서 표기명·사업자번호 필수. 기존 두 업체의 선택 자격은 유지합니다.' if kind == 'companies'
            else '빨간 *는 필수 항목입니다. 하나라도 비어 있으면 임시 저장, 모두 입력하면 정식 저장으로 구분합니다. 실제 반영은 저장 버튼을 눌러 주세요. 사업자번호 형식과 중복은 저장 시 확인합니다.' if kind == 'customers'
            else '거래처 선택 전에도 입력 사본을 임시 보관할 수 있습니다. 장소명은 선택이며 실제 등록은 주소·담당자·연락처와 연결을 검증합니다.', 'muted')
        outer.addWidget(self.notice)
        if kind!='customers':self.notice.setText(self.notice.text()+' 빨간 *가 비어 있으면 임시, 모두 입력하면 정식으로 구분합니다. 저장 버튼을 눌러야 반영됩니다.')
        self.duplicate_notice=label('', 'muted');self.duplicate_notice.setStyleSheet('color:#9A5700')
        outer.addWidget(self.duplicate_notice)
        self.save_button = button('저장', self.save, primary=True, icon_name='save')
        outer.addWidget(row(button('취소', self.reject, icon_name='x'), self.save_button))
        self.auto_save_state=AutomaticSaveState(self.state,[self.inputs[k] for k in self.required_fields],self)
        from uni_ui.design import MissingFieldsNotice
        self.missing_notice=MissingFieldsNotice(self,self.auto_save_state.missing,changed=self.auto_save_state.changed)
        outer.insertWidget(outer.count()-1,self.missing_notice)
        from work_action_boundary import install
        install(self,outer,'reference')
        if kind == 'customers':
            self.inputs['business_number'].textChanged.connect(self.refresh_number_notice)
            self.refresh_save_state()
        self.initial = self.value(); apply_design(self)
        area = self.screen().availableGeometry()
        self.resize(min(760, area.width()-48), min(680, area.height()-48))
        self.refresh_number_notice()
        if kind=='places':
            from work_link_drafts import attach
            attach(self,'place_form')

    def refresh_save_state(self, *_):
        self.auto_save_state.refresh()

    def refresh_number_notice(self):
        try:
            matches=self.owner.references.customer_number_matches(self.inputs['business_number'].text(),exclude=self.record['id'] if self.record else None) if self.kind=='customers' else []
            self.duplicate_notice.setText(duplicate_text(matches))
            self.duplicate_notice.setToolTip('\n'.join(customer_caption(r) for r in matches))
            self.duplicate_notice.setVisible(bool(matches))
        except ShippingError as exc:
            self.duplicate_notice.setText(str(exc));self.duplicate_notice.show()

    def value(self):
        return ({k: (c.currentData() or '') if isinstance(c, QComboBox) else c.text() for k, c in self.inputs.items()},
                self.state.currentData(), self.active.isChecked())

    def save(self):
        if hasattr(self,'link_drafts') and self.link_drafts.save_instead():return
        self.refresh_save_state()
        values, state, active = self.value()
        try:
            if self.kind=='customers' and state=='ready' and (not self.record or self.record['state']!='ready' or business_key(values['business_number'])!=self.record['business_key']):
                matches=self.owner.references.customer_number_matches(values['business_number'],exclude=self.record['id'] if self.record else None)
                if matches and not any(r['state']=='ready' for r in matches):
                    if not confirm(self,'같은 사업자번호 확인',duplicate_text(matches)+'\n\n현재 자료를 정식 저장하고 다른 임시 자료는 보존합니다. 자동 병합하지 않습니다.','정식 저장'):return
            if hasattr(self,'draft_session') and not self.draft_session.begin():return
            self.saved = self.owner.references.save(self.kind, values,
                identifier=self.record['id'] if self.record else None,
                revision=self.record['revision'] if self.record else 0, state=state, active=active)
        except ShippingError as exc:
            self.notice.setStyleSheet('color:#B42318'); self.notice.setText('저장하지 못했습니다. ' + str(exc)); return
        if hasattr(self,'draft_session'):self.draft_session.finished(self.saved['id'])
        self.accept()

    def reject(self):
        from work_input_guard import leave_once
        with leave_once(self) as allowed:
            if not allowed:return
            if self.value() != self.initial and not confirm(self, '미저장 입력', '저장하지 않은 입력을 버리고 닫을까요?', '변경 버리기'):return
            super().reject()


class ReferencePage(QWidget):
    changed = Signal()
    def __init__(self, store, parent=None):
        super().__init__(parent); self.store = store; self.editor = None; self.rows = []; self.selected_id = None
        self.setObjectName('referenceWorkspace')
        outer = QVBoxLayout(self); outer.setContentsMargins(24, 24, 24, 24); outer.setSpacing(16)
        outer.addWidget(label('기준정보', 'title'))
        self.kind = QComboBox()
        for key, title in TITLES.items(): self.kind.addItem(title, key)
        self.query = line_edit(placeholder='이름 · 사업자번호 · 주소 · 연락처 검색')
        self.add = button('등록', lambda: self.edit(), primary=True, icon_name='plus')
        outer.addWidget(row(self.kind, self.query, self.add))
        split = QSplitter(Qt.Orientation.Horizontal)
        self.table = table(('이름', '저장 구분 · 사용 상태', '참고 정보'), [])
        self.detail = multiline_edit(read_only=True)
        split.addWidget(self.table); split.addWidget(self.detail); split.setStretchFactor(0, 11); split.setStretchFactor(1, 9)
        outer.addWidget(split, 1)
        self.notice = label('저장한 기준정보는 기존 출고에 자동 전파되지 않습니다.', 'muted'); outer.addWidget(self.notice)
        self.edit_button = button('수정', lambda: self.edit(self.selected_id), icon_name='pencil')
        self.place_button = button('장소 추가', self.add_place, icon_name='plus')
        self.active_button = button('사용 중지 / 다시 사용', self.toggle)
        self.history_button = button('변경 이력', self.history, icon_name='history')
        outer.addWidget(row(self.place_button, self.edit_button, self.active_button, self.history_button))
        self.kind.currentIndexChanged.connect(self.reload); self.query.textChanged.connect(self.reload)
        self.table.currentCellChanged.connect(self.selected)
        apply_design(self); self.reload()

    def reload(self, *_ , select=None):
        old = select or self.selected_id
        try:
            self.rows = self.store.references.list(self.kind.currentData(), query=self.query.text())
            customers=self.store.references.list('customers') if self.kind.currentData() in ('customers','places') else []
            self.customer_names = {r['id']:r['name'] for r in customers}
            self.number_groups={}
            for r in customers:
                if r['business_key']:self.number_groups.setdefault(r['business_key'],[]).append(r)
        except ShippingError as exc: self.notice.setText(str(exc)); return
        self.table.blockSignals(True)
        try:
            self.table.setRowCount(len(self.rows)); self.table.setCurrentCell(-1, -1)
            for i, r in enumerate(self.rows):
                hint = r.get('business_number') or r.get('address') or r.get('phone') or '미입력'
                if self.kind.currentData() == 'places': hint = self.customer_names.get(r['customer_id'],'거래처 확인 필요')+' / '+hint
                values = (r.get('name') or r.get('address') or '이름 미입력 · 임시',
                          ('정식 저장' if r['state'] == 'ready' else '임시 저장') + (' · 사용 중' if r['active'] else ' · 사용 중지'), hint)
                if self.kind.currentData()=='customers' and len(self.number_groups.get(r['business_key'],[]))>1:
                    values=(values[0],values[1]+' · 사업자번호 중복',values[2])
                for j, value in enumerate(values):
                    item = QTableWidgetItem(value); item.setToolTip(value); self.table.setItem(i, j, item)
            index = next((i for i, r in enumerate(self.rows) if r['id'] == old), 0 if self.rows else -1)
            if index >= 0: self.table.setCurrentCell(index, 0); self.table.selectRow(index)
        finally: self.table.blockSignals(False)
        self.selected(self.table.currentRow(), 0, -1, -1)
        self.notice.setText('조회된 내용이 없습니다.' if not self.rows else '출고에는 사용자가 선택한 당시 값이 별도로 보존됩니다.')

    def selected(self, index, *_):
        record = self.rows[index] if 0 <= index < len(self.rows) else None
        self.selected_id = record['id'] if record else None
        self.edit_button.setEnabled(record is not None); self.active_button.setEnabled(record is not None)
        self.history_button.setEnabled(record is not None)
        self.place_button.setEnabled(record is not None and self.kind.currentData() == 'customers')
        lines = [CAPTIONS[k] + ': ' + record[k] for k in MASTER_FIELDS[self.kind.currentData()] if k != 'customer_id'] if record else ['조회된 내용이 없습니다.']
        if record and self.kind.currentData() == 'places':lines.insert(0,'거래처: '+self.customer_names.get(record['customer_id'],'확인 필요'))
        if record and self.kind.currentData() == 'customers':
            places = self.store.references.list('places', customer_id=record['id'])
            lines += ['납품 장소'] + [place_caption(p) + ' / ' + p['contact'] + ' / ' + p['phone'] for p in places]
            matches=[r for r in self.number_groups.get(record['business_key'],[]) if r['id']!=record['id']]
            if matches:lines += [duplicate_text(matches)]+[customer_caption(r)+' · '+('정식 저장' if r['state']=='ready' else '임시 저장') for r in matches]
        self.detail.setPlainText('\n\n'.join(lines))

    def edit(self, identifier=None, *, kind=None, customer_id=None):
        kind = kind or self.kind.currentData()
        try:
            record = self.store.references.get(kind, identifier) if identifier else None
            self.editor = ReferenceEditor(self.store, kind, record, customer_id=customer_id, parent=self)
            if self.editor.exec() == QDialog.DialogCode.Accepted:
                saved = self.editor.saved; self.reload(select=saved['id']); self.changed.emit()
        except ShippingError as exc: self.notice.setText(str(exc))
        finally:
            if self.editor is not None: self.editor.deleteLater(); self.editor = None

    def add_place(self):
        if self.kind.currentData() == 'customers' and self.selected_id:
            self.edit(kind='places', customer_id=self.selected_id)

    def toggle(self):
        if not self.selected_id: return
        try:
            kind = self.kind.currentData(); r = self.store.references.get(kind, self.selected_id)
            action = '사용 중지' if r['active'] else '다시 사용'
            if not confirm(self, action, (r['name'] or r.get('address', '')) + '\n기존 출고·증빙·변경 이력은 유지합니다.', action): return
            self.store.references.save(kind, {k: r[k] for k in MASTER_FIELDS[kind]}, identifier=r['id'], revision=r['revision'], active=not bool(r['active']))
            self.reload(select=r['id']); self.changed.emit()
        except ShippingError as exc: self.notice.setText(str(exc))

    def may_leave(self):
        if self.editor is not None and self.editor.isVisible():
            self.editor.reject()
            return not self.editor.isVisible()
        return True

    def history(self):
        if not self.selected_id: return
        import json
        try:
            events = self.store.references.history(self.kind.currentData(), self.selected_id)
            lines=[]
            for event in events:
                before=json.loads(event['before_json']) or {}; after=json.loads(event['after_json']) or {}
                lines.append(event['at']+' · '+event['action'])
                for key in MASTER_FIELDS[self.kind.currentData()]:
                    if key != 'customer_id' and before.get(key,'') != after.get(key,''):
                        lines.append(CAPTIONS[key]+': '+(before.get(key) or '미입력')+' → '+(after.get(key) or '미입력'))
                if before.get('active') != after.get('active'): lines.append('사용 중' if after.get('active') else '사용 중지')
                if before.get('state') != after.get('state'): lines.append('저장 구분: '+('정식 저장' if after.get('state')=='ready' else '임시 저장'))
            d=QDialog(self); d.setWindowTitle('기준정보 변경 이력'); d.resize(760,560)
            layout=QVBoxLayout(d); view=multiline_edit(read_only=True); view.setPlainText('\n\n'.join(lines) or '변경 이력이 없습니다.')
            layout.addWidget(view,1);layout.addWidget(button('닫기',d.accept));apply_design(d);d.exec();d.deleteLater()
        except ShippingError as exc:self.notice.setText(str(exc))
