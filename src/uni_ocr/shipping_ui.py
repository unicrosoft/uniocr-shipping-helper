"""Daily shipping workspace. Human-readable forms; no automatic business decisions."""
from copy import deepcopy
from dataclasses import asdict
from datetime import date,datetime,timedelta
import json
from pathlib import Path

from PySide6.QtCore import Qt, QDate, QTime, QTimer, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QDateEdit, QTimeEdit, QCheckBox, QLineEdit, QComboBox, QSplitter, QListWidget,
    QListWidgetItem, QTabWidget, QPlainTextEdit, QScrollArea, QFormLayout, QDialog,
    QDialogButtonBox, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog, QLayout,
    QFrame, QStackedWidget, QButtonGroup, QSizePolicy, QMenu, QToolButton,QApplication)

from shipping_store import (Shipment, Item, Task, ShippingError, STATUSES, TASK_STATES, EDITABLE)
from visit_shipping import SHIPMENT_TYPES,is_visit,locked_task
from shipping_widgets import CountBadge, ShipmentCardDelegate, ShipmentDetails
from shipping_style import SHIPPING_STYLE, shipping_style
from shipping_summary import missing_information,next_work,work_signals,arrival_caption,priority_work,calendar_caption,shipment_title
from ui_layout import FlowLayout
from uni_ui.widgets import plain_label, button, combo, scroll
from uni_ui.theme import DEFAULT_THEME
from shipping_input import ShippingLineEdit
from dispatch_calendar import preparation_caption,reason_caption
from PySide6.QtGui import QFont,QAction,QActionGroup


TRANSPORT = {'unknown': '미정', 'own': '자차', 'hired': '용차'}
FIELD_LABELS = {
    'shipping_company':'출고 회사','dispatch_method':'배차 수단',
    'request_date': '요청일', 'recipient': '수신인', 'customer': '거래처',
    'loading_place': '상차지', 'unloading_place': '하차지', 'loading_date': '상차일',
    'loading_time': '상차시간', 'unloading_date': '하차일', 'unloading_time': '하차시간',
    'arrival_request': '도착 요청시간', 'transport': '자차/용차', 'driver': '기사명',
    'vehicle': '차량 정보', 'dispatch_note': '배차 메모', 'special': '특이사항',
    'urgent': '긴급', 'status': '출고 상태', 'cancel_reason': '취소 사유', 'memo': '자유 메모',
    'shipment_type':'출고 유형','visit_date':'방문 예정일','visit_start':'방문 시작시간','visit_end':'방문 종료시간','visit_place':'방문 장소'}


class OptionalDate(QWidget):
    def __init__(self, value='', *, with_time=False, time_value=''):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.known = QCheckBox('날짜 지정')
        self.known.setChecked(bool(value))
        self.day = QDateEdit(QDate.fromString(value, 'yyyy-MM-dd') if value else QDate.currentDate())
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat('yyyy-MM-dd')
        row.addWidget(self.known)
        row.addWidget(self.day)
        self.day.setEnabled(bool(value))
        self.known.toggled.connect(self.day.setEnabled)
        self.time_known = None
        if with_time:
            self.time_known = QCheckBox('시간 지정')
            self.time_known.setChecked(bool(time_value))
            self.time = QTimeEdit(QTime.fromString(time_value, 'HH:mm') if time_value else QTime(9, 0))
            self.time.setDisplayFormat('HH:mm')
            row.addWidget(self.time_known)
            row.addWidget(self.time)
            self.known.toggled.connect(self.update_time)
            self.time_known.toggled.connect(self.update_time)
            self.update_time()
        row.addStretch()

    def update_time(self):
        self.time_known.setEnabled(self.known.isChecked())
        self.time.setEnabled(self.known.isChecked() and self.time_known.isChecked())

    def value(self):
        return self.day.date().toString('yyyy-MM-dd') if self.known.isChecked() else ''

    def time_value(self):
        return self.time.time().toString('HH:mm') if self.value() and self.time_known.isChecked() else ''


class OptionalClock(QWidget):
    def __init__(self,value=''):
        super().__init__()
        row=QHBoxLayout(self);row.setContentsMargins(0,0,0,0)
        self.known=QCheckBox('시각 지정');self.known.setChecked(bool(value))
        self.time=QTimeEdit(QTime.fromString(value,'HH:mm') if value else QTime(9,0));self.time.setDisplayFormat('HH:mm')
        self.time.setEnabled(bool(value));self.known.toggled.connect(self.time.setEnabled)
        row.addWidget(self.known);row.addWidget(self.time);row.addStretch()
    def value(self):return self.time.time().toString('HH:mm') if self.known.isChecked() else ''


class ShipmentEditor(QDialog):
    def __init__(self, store, record, parent=None, *, grouped=True,customer_required=None):
        super().__init__(parent)
        self.store, self.record = store, deepcopy(record)
        self.customer_required=(not (record.version and store.has_request(record.id))) if customer_required is None else customer_required
        self.visit_confirmation=None
        self.saved = None
        self.setWindowTitle('출고 수정' if record.version else '출고 수동 등록')
        self.resize(760, 650)
        self.setMinimumSize(540, 400)
        outer = QVBoxLayout(self)
        self.intro=plain_label('거래처명만 필수입니다. 미정인 정보는 비워 두세요. 저장을 눌러야 반영됩니다.')
        if record.version and store.has_request(record.id):
            self.intro.setText('요청서에서 읽지 못한 정보는 미정으로 두어도 됩니다. 원문은 별도로 보관됩니다.')
        outer.addWidget(self.intro)
        self.tabs = self.create_tabs()
        outer.addWidget(self.tabs, 1)
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.inputs = {}
        for name in ('customer', 'recipient', 'loading_place', 'unloading_place', 'arrival_request',
                     'driver', 'vehicle', 'dispatch_note','visit_place'):
            edit = ShippingLineEdit(getattr(record, name))
            edit.setAccessibleName(FIELD_LABELS[name])
            self.inputs[name] = edit
            form.addRow(FIELD_LABELS[name], edit)
        self.inputs['arrival_request'].setPlaceholderText('예: 오전 중 / 10:30까지 — 요청 표현 그대로')
        from jl_dispatch import COMPANIES,METHODS
        self.shipping_company=combo(store.company_choices(record,selectable=True),record.shipping_company)
        self.shipping_company.setAccessibleName('출고 회사')
        self.dispatch_method=combo(METHODS,record.dispatch_method)
        self.dispatch_method.setAccessibleName('배차 수단')
        form.addRow('출고 회사',self.shipping_company);form.addRow('배차 수단',self.dispatch_method)
        from reference_selection import install as install_reference
        install_reference(self, form)
        if not record.version:self.intro.setText('거래처와 출고 회사를 선택해 주세요. 나머지는 미정으로 두어도 됩니다. OCR로 출고 회사는 추측하지 않습니다.')
        self.request_date = OptionalDate(record.request_date)
        self.loading = OptionalDate(record.loading_date, with_time=True, time_value=record.loading_time)
        self.unloading = OptionalDate(record.unloading_date, with_time=True, time_value=record.unloading_time)
        form.addRow('요청일', self.request_date)
        form.addRow('상차 예정', self.loading)
        form.addRow('하차 예정', self.unloading)
        self.shipment_type=combo(SHIPMENT_TYPES,record.shipment_type)
        self.visit_date=OptionalDate(record.visit_date)
        self.visit_start=OptionalClock(record.visit_start);self.visit_end=OptionalClock(record.visit_end)
        form.addRow('출고 유형',self.shipment_type)
        form.addRow('방문 예정일',self.visit_date);form.addRow('방문 시작시간',self.visit_start);form.addRow('방문 종료시간',self.visit_end)
        self.visit_notice=plain_label('방문출고로 저장하면 배차 접수는 해당 없음입니다. 기존 배차 상태는 보존하며 일반 출고로 돌아오면 복원합니다.')
        form.addRow(self.visit_notice)
        self.original_form=form
        self.transport = combo(TRANSPORT, record.transport)
        self.status = combo(STATUSES, record.status)
        self.urgent = QCheckBox('★ 긴급 출고')
        self.urgent.setChecked(record.urgent)
        self.cancel_reason = ShippingLineEdit(record.cancel_reason)
        self.cancel_reason.setPlaceholderText('취소 시 필수 · 이전 내역은 삭제되지 않습니다.')
        form.addRow('운송', self.transport)
        form.addRow('상태', self.status)
        form.addRow('', self.urgent)
        form.addRow('취소 사유', self.cancel_reason)
        from uni_ui.design import mark_form_required,set_field_required,mark_required_columns
        self.required_labels=mark_form_required(form,[*([self.inputs['customer']] if self.customer_required else []),*([self.shipping_company] if not record.version else [])])
        self.required_labels[self.cancel_reason]=form.labelForField(self.cancel_reason)
        def required_status(*_):set_field_required(self.required_labels[self.cancel_reason],'취소 사유',self.cancel_reason,required=self.status.currentData()=='cancelled')
        self.status.currentIndexChanged.connect(required_status);required_status()
        self.tabs.addTab(scroll(form_widget), '출고 정보')

        items_page = QWidget()
        items_layout = QVBoxLayout(items_page)
        items_layout.addWidget(plain_label('품목별 진행 상태는 관리하지 않습니다. 수량은 입력한 표현 그대로 보관합니다.'))
        self.items = QTableWidget(0, 5)
        self.items.setHorizontalHeaderLabels(['품목', '수량', '단위', '규격', '품목별 비고'])
        mark_required_columns(self.items,{0:('품목','')},purpose='품목 행이 있을 때 필수')
        self.items.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.items.setAccessibleName('출고 품목과 수량')
        items_layout.addWidget(self.items)
        item_buttons = QHBoxLayout()
        self.add_item_button = button('품목 추가', self.add_item)
        item_buttons.addWidget(self.add_item_button)
        self.remove_item_button = button('선택 품목 제거', self.remove_item)
        self.undo_item_button = button('제거 취소', lambda: self.assistance.restore_item())
        self.undo_item_button.setEnabled(False)
        item_buttons.addWidget(self.remove_item_button)
        item_buttons.addWidget(self.undo_item_button)
        items_layout.addLayout(item_buttons)
        for item in record.items:
            self.add_item(item)
        self.tabs.addTab(items_page, '품목·수량')

        tasks_page = QWidget()
        tasks_layout = QVBoxLayout(tasks_page)
        tasks_layout.addWidget(plain_label('항목을 자유롭게 추가·수정하세요. 제외해도 이력은 남습니다. 제외 체크를 풀면 복원됩니다.'))
        self.tasks = QTableWidget(0, 3)
        self.tasks.setHorizontalHeaderLabels(['업무명', '상태', '목록에서 제외'])
        mark_required_columns(self.tasks,{0:('업무명','')},purpose='체크리스트 항목이 있을 때 필수')
        self.tasks.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tasks.setColumnWidth(1, 120)
        self.tasks.setColumnWidth(2, 120)
        self.tasks.setAccessibleName('출고 체크리스트 편집')
        tasks_layout.addWidget(self.tasks)
        self.add_task_button = button('체크리스트 항목 추가', self.add_task)
        tasks_layout.addWidget(self.add_task_button)
        for task in record.tasks:
            self.add_task(task)
        self.shipment_type.currentIndexChanged.connect(self.update_visit_fields)
        self.update_visit_fields()
        self.tabs.addTab(tasks_page, '체크리스트')

        notes_page = QWidget()
        notes_layout = QVBoxLayout(notes_page)
        notes_layout.addWidget(plain_label('특이사항'))
        self.special = QPlainTextEdit(record.special)
        self.special.setAccessibleName('특이사항')
        notes_layout.addWidget(self.special)
        notes_layout.addWidget(plain_label('자유 메모 — 저장할 때 작성·수정 시각을 기록합니다.'))
        self.memo = QPlainTextEdit(record.memo)
        self.memo.setAccessibleName('출고 자유 메모')
        notes_layout.addWidget(self.memo)
        self.tabs.addTab(notes_page, '특이사항·메모')
        self.error = plain_label()
        self.error.setStyleSheet('color:#b42318;')
        outer.addWidget(self.error)
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.save_button = actions.button(QDialogButtonBox.StandardButton.Save)
        self.save_button.setText('저장')
        actions.button(QDialogButtonBox.StandardButton.Cancel).setText('취소')
        actions.accepted.connect(self.save)
        actions.rejected.connect(self.reject)
        outer.addWidget(actions)
        from shipment_calculation_ui import CalculationPanel
        self.calculation_panel = CalculationPanel(self, items_page, expand=grouped)
        self.initial = asdict(self.value())
        if grouped:
            from shipment_editor_layout import EditorLayout
            self.editor_layout=EditorLayout(self)
            self.install_assistance()
        if parent is not None and parent.property('shippingDesignEnabled'):
            from shipping_design import style_editor
            style_editor(self)
        if not hasattr(self,'packet'):
            from work_drafts import attach_shipment
            attach_shipment(self,actions)

    def create_tabs(self):
        return QTabWidget()

    def install_assistance(self):
        from editor_assistance import EditorAssistance
        self.assistance=EditorAssistance(self)

    def add_item(self, item=None):
        item = item if isinstance(item, Item) else Item()
        row = self.items.rowCount()
        self.items.insertRow(row)
        for column, value in enumerate((item.name, item.quantity, item.unit, item.specification, item.note)):
            self.items.setItem(row, column, QTableWidgetItem(value))

    def remove_item(self):
        if hasattr(self,'assistance'):
            self.assistance.remove_item();return
        row = self.items.currentRow()
        if row >= 0:
            self.items.removeRow(row)

    def add_task(self, task=None):
        task = task if isinstance(task, Task) else Task('새 업무')
        row = self.tasks.rowCount()
        self.tasks.insertRow(row)
        title = QTableWidgetItem(task.title)
        title.setData(Qt.ItemDataRole.UserRole, task.id)
        self.tasks.setItem(row, 0, title)
        self.tasks.setCellWidget(row, 1, combo(TASK_STATES, task.state))
        excluded = QTableWidgetItem()
        excluded.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        excluded.setCheckState(Qt.CheckState.Checked if task.excluded else Qt.CheckState.Unchecked)
        self.tasks.setItem(row, 2, excluded)
        if hasattr(self,'draft_session'):
            self.tasks.cellWidget(row,1).currentIndexChanged.connect(self.draft_session.save_action.refresh)

    def value(self):
        from work_input_guard import commit_table_input
        commit_table_input(self.items);commit_table_input(self.tasks)
        record = deepcopy(self.record)
        record.shipping_company=self.shipping_company.currentData()
        record.dispatch_method=self.dispatch_method.currentData()
        from reference_selection import value as reference_value
        reference_value(self, record)
        for name, edit in self.inputs.items():
            setattr(record, name, edit.text())
        record.request_date = self.request_date.value()
        record.shipment_type=self.shipment_type.currentData()
        record.visit_date=self.visit_date.value();record.visit_start=self.visit_start.value();record.visit_end=self.visit_end.value()
        record.loading_date, record.loading_time = self.loading.value(), self.loading.time_value()
        record.unloading_date, record.unloading_time = self.unloading.value(), self.unloading.time_value()
        record.transport, record.status = self.transport.currentData(), self.status.currentData()
        record.urgent, record.cancel_reason = self.urgent.isChecked(), self.cancel_reason.text()
        record.special, record.memo = self.special.toPlainText(), self.memo.toPlainText()
        record.items = [Item(*(self.items.item(row, column).text() for column in range(5)))
                        for row in range(self.items.rowCount())]
        if hasattr(self, 'calculation_panel'):
            record.calculation = self.calculation_panel.value()
        previous = {task.id: task for task in record.tasks}
        record.tasks = []
        for row in range(self.tasks.rowCount()):
            title = self.tasks.item(row, 0)
            identifier = title.data(Qt.ItemDataRole.UserRole)
            record.tasks.append(Task(title.text(), identifier, self.tasks.cellWidget(row, 1).currentData(),
                previous[identifier].completed_at if identifier in previous else '',
                self.tasks.item(row, 2).checkState() == Qt.CheckState.Checked))
        return record

    def save(self):
        try:
            if hasattr(self,'draft_session') and self.draft_session.defer_incomplete():return
            if not self.approve_visit_change(self.value()):return
            if hasattr(self,'draft_session') and not self.draft_session.begin():return
            self.saved = self.store.save(self.value())
            if hasattr(self,'draft_session'):self.draft_session.finished(self.saved.id)
        except ShippingError as exc:
            self.error.setText(str(exc))
            return
        self.accept()

    def update_visit_fields(self):
        visiting=self.shipment_type.currentData()=='visit'
        if hasattr(self,'editor_layout'):
            self.editor_layout.update_type()
        elif not getattr(self,'_review_arranged',False):
            for control in (self.visit_date,self.visit_start,self.visit_end,self.inputs['visit_place'],self.visit_notice):
                self.original_form.setRowVisible(control,visiting)
        for row in range(self.tasks.rowCount()):
            task=Task(self.tasks.item(row,0).text(),self.tasks.item(row,0).data(Qt.ItemDataRole.UserRole))
            locked=visiting and (task.title.strip()=='배차 접수' or locked_task(task,self.record))
            self.tasks.cellWidget(row,1).setEnabled(not locked)
            self.tasks.cellWidget(row,1).setToolTip('방문출고로 저장하면 해당 없음 · 이전 상태는 보존' if locked else '')

    def approve_visit_change(self,record):
        if not self.record.version or is_visit(self.record) or not is_visit(record):return True
        handled=any(t.title.strip()=='배차 접수' and t.state=='done' for t in self.record.tasks)
        plan=self.store.dispatch_plan(self.record.id)
        if not handled and not (plan and plan.day):return True
        dialog=QMessageBox(self);dialog.setObjectName('visitTypeConfirmation');dialog.setWindowTitle('방문출고 변경 확인')
        dialog.setText('기존 배차 완료 또는 배차 예정 기록이 있습니다.\n방문출고로 바꾸면 배차 접수는 해당 없음이 됩니다. 이전 상태·완료 시각·예정 기록은 보존합니다. 계속할까요?')
        yes=dialog.addButton('방문출고로 변경',QMessageBox.ButtonRole.AcceptRole)
        cancel=dialog.addButton('취소',QMessageBox.ButtonRole.RejectRole);dialog.setDefaultButton(cancel);dialog.setEscapeButton(cancel)
        self.visit_confirmation=dialog
        try:dialog.exec();return dialog.clickedButton() is yes
        finally:self.visit_confirmation=None;dialog.deleteLater()

    def reject(self):
        from work_input_guard import leave_once
        with leave_once(self) as allowed:
            if not allowed:return
            expanded=getattr(getattr(self,'editor_layout',None),'expanded_dialog',None)
            if expanded is not None:
                expanded.reject()
                if expanded.isVisible():return
            dirty=hasattr(self,'initial') and self.initial!=asdict(self.value())
            if hasattr(self,'draft_session'):dirty=dirty or self.draft_session.dirty()
            if dirty:
                choice = QMessageBox.question(self, '입력 내용 보관', '아직 저장하지 않은 내용이 있습니다. 저장하지 않고 닫을까요?',
                    QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
                if choice != QMessageBox.StandardButton.Discard:return
            # Finish the discard question before ending the nested approval loop.
            if self.visit_confirmation is not None:self.visit_confirmation.reject()
            super().reject()


def history_text(entries):
    result = []
    for entry in entries:
        result.append(entry['at'] + '  ' + entry['action'])
        before = json.loads(entry['before_json']) if entry['before_json'] else {}
        after = json.loads(entry['after_json'])
        if set(after)=={'delivery_completed_at'}:
            result.append('  완료 확인 처리 시각: '+(after['delivery_completed_at'] or '완료 해제 · 이전 이력 보존'))
            continue
        for name in EDITABLE:
            if before.get(name, '') != after.get(name, ''):
                def show(value, snapshot):
                    from jl_dispatch import COMPANIES,METHODS
                    if name=='shipping_company':
                        ref=snapshot.get('reference') or {}
                        return ref.get('company_name') or COMPANIES.get(value,'회사 확인 필요')
                    if name=='dispatch_method':return METHODS.get(value,'미지정')
                    if name == 'status': return STATUSES.get(value, value) or '미정'
                    if name == 'transport': return TRANSPORT.get(value, value) or '미정'
                    if name == 'shipment_type':return SHIPMENT_TYPES.get(value,value) or '일반 출고'
                    if name == 'urgent': return '★ 긴급' if value else '일반'
                    return str(value) if value != '' else '미정'
                result.append(f"  {FIELD_LABELS[name]}: {show(before.get(name, ''), before)} → {show(after.get(name, ''), after)}")
        old_ref=before.get('reference') or {};new_ref=after.get('reference') or {}
        for key,caption in (('company_name','출고 회사 표시명'),('place_name','선택 납품 장소'),('contact','납품 담당자'),('phone','납품 연락처')):
            if old_ref.get(key,'')!=new_ref.get(key,''):
                result.append('  '+caption+': '+(old_ref.get(key) or '미정')+' → '+(new_ref.get(key) or '미정'))
        if any(old_ref.get(key)!=new_ref.get(key) for key in ('customer_id','place_id')):
            result.append('  기준정보 연결 변경 · 선택 당시 근거 보존')
        if before.get('items', []) != after['items']:
            def items_text(items):
                return ', '.join(' / '.join(value for value in (i['name'],i.get('specification',''),
                    (i['quantity']+' '+i['unit']).strip(),i.get('note','')) if value) for i in items) or '없음'
            result.append('  품목: ' + items_text(before.get('items', [])) + ' → ' + items_text(after['items']))
        if before.get('calculation') != after.get('calculation'):
            from uni_data.shipment_calculation import summary, TAX
            values=summary(after.get('calculation'),(after.get('reference') or {}).get('customer_id'))
            amounts=' / '.join(TAX[k]+': '+v+'원' for k,v in values['groups'].items()) or '확인된 금액 없음'
            result.append('  품목 계산 변경 · 당시 기준·수기값 보존 / '+amounts+' / 미확인 '+str(values['pending'])+'행')
        old = {task['id']: task for task in before.get('tasks', [])}
        for task in after['tasks']:
            previous = old.get(task['id'])
            if previous != task:
                def task_text(value):
                    if value is None: return '없음'
                    return value['title'] + ' / ' + TASK_STATES[value['state']] + (' / 제외' if value['excluded'] else '') + (
                        ' / 완료 ' + value['completed_at'] if value['completed_at'] else '')
                result.append('  업무: ' + task_text(previous) + ' → ' + task_text(task))
        if after['status'] == 'cancelled':
            result.append('  취소 시각: ' + after['cancelled_at'])
        result.append('')
    return '\n'.join(result)


class ShippingWorkspace(QWidget):
    mode_changed = Signal(str)
    request_requested = Signal()
    source_requested = Signal(str)
    review_requested = Signal(str)
    dictionary_requested = Signal()
    storage_requested = Signal()

    def __init__(self, store, parent=None, *, sort_settings=None,rule_settings=None,clock=None,ports=None,navigation_external=None):
        super().__init__(parent)
        self.ports = ports
        self.setObjectName('shippingWorkspace')
        self.setStyleSheet(shipping_style())
        self.store = store
        from shipping_sort_settings import SortSettings
        self.sort_settings=sort_settings if sort_settings is not None else SortSettings()
        self.sort_mode,self.sort_warning=self.sort_settings.load()
        from dispatch_rule_settings import RuleSettings
        self.rule_settings=rule_settings if rule_settings is not None else RuleSettings(self.sort_settings.storage.path)
        self.rules,self.rules_warning=self.rule_settings.load()
        self.clock=clock or datetime.now
        self.rules_editor=None
        self.next_dispatch_update=None
        self.editor = None
        self.dispatch_editor = None
        self.task_confirmation = None
        self.trash_dialog = None
        self.mode = 'day'
        self.selected_id = None
        self.current = None
        self.rows = []
        self.summary_text=''
        self.dashboard_filter='all'
        self.dashboard_groups={}
        self.selections = {'day':None,'search':None}
        self.expanded_id = None
        self.daily_sizes = None
        self.initial_layout_done = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8,2,8,4)
        outer.setSpacing(4)
        from product_version import DISPLAY_NAME
        self.dashboard_heading=plain_label('출고도우미')
        self.dashboard_heading.setToolTip(DISPLAY_NAME+' · 업무 현황')
        self.dashboard_heading.setStyleSheet('font-size:16px;font-weight:700;')
        from inquiry_ui import InquiryControls,navigation,WrappingPanel,WorkspaceNotice
        from ui_layout import ElidingLabel
        self.inquiry=InquiryControls(self)
        self.inquiry_navigation=navigation(self)
        for control in (self.dashboard_heading,self.inquiry_navigation):control.setFixedHeight(32)
        external = hasattr(self.window(),'shipping_button') if navigation_external is None else navigation_external
        self.heading_bar=WrappingPanel();header=self.heading_bar.layout()
        header.addWidget(self.dashboard_heading)
        if not external:header.addWidget(self.inquiry_navigation)
        outer.addWidget(self.heading_bar)
        self.pages = QStackedWidget()
        self.day_page, self.search_page = QWidget(), QWidget()
        self.pages.addWidget(self.day_page)
        self.pages.addWidget(self.search_page)
        day_layout, search_layout = QVBoxLayout(self.day_page), QVBoxLayout(self.search_page)
        for layout in (day_layout,search_layout):
            layout.setContentsMargins(0,0,0,0)
            layout.setSpacing(5)
        calendar = QFrame()
        calendar.setObjectName('dateCard')
        calendar_layout = QHBoxLayout(calendar)
        calendar_layout.setContentsMargins(0,0,0,0)
        calendar_layout.setSpacing(4)
        self.day = QDateEdit(QDate.currentDate())
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat('yyyy.MM.dd')
        self.day.setObjectName('dayPicker')
        self.day.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.day.setAccessibleName('출고 일력 날짜 선택')
        self.applied_day=self.day.date()
        self.previous = button('‹',lambda:self.move_day(-1))
        self.next = button('›',lambda:self.move_day(1))
        for control,caption in ((self.previous,'이전 날짜'),(self.next,'다음 날짜')):
            control.setObjectName('dayArrow')
            control.setFixedSize(26,28)
            control.setAccessibleName(caption)
        self.today = button('오늘',lambda:self.day.setDate(QDate.currentDate()))
        self.today.setObjectName('todayButton')
        self.weekday = plain_label()
        self.weekday.setObjectName('muted')
        self.weekday.setAlignment(Qt.AlignmentFlag.AlignCenter)
        calendar_layout.addWidget(self.previous)
        calendar_layout.addWidget(self.day)
        calendar_layout.addWidget(self.weekday)
        calendar_layout.addWidget(self.next)
        calendar_layout.addWidget(self.today)
        calendar_layout.addStretch()
        self.request_button=QToolButton();self.request_button.setText('+ 출고 등록')
        self.request_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.request_button.clicked.connect(lambda:self.request_requested.emit())
        registration=QMenu(self.request_button)
        request_action=registration.addAction('요청서로 등록 · OCR 자동 접수')
        request_action.triggered.connect(lambda:self.request_requested.emit())
        self.new_action=registration.addAction('수동 등록');self.new_action.triggered.connect(self.new_record)
        self.request_button.setMenu(registration)
        self.request_button.setObjectName('primaryAction')
        self.request_button.setAccessibleName('출고 등록 · 요청서 자동 접수 또는 수동 등록')
        self.tools_button=QToolButton();self.tools_button.setText('도구 ⋯')
        self.tools_button.setAccessibleName('새로고침·분류 사전·휴지통·백업 메뉴')
        self.tools_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.tools_menu=QMenu(self.tools_button)
        for key,caption,callback in (
                ('refresh','새로고침',self.refresh),
                ('dictionary','분류 사전',lambda:self.dictionary_requested.emit()),
                ('trash','휴지통',self.open_trash),
                ('closing','마감 자료 조회·출력 미리보기',self.open_closing),
                ('monthly_closing','월간 마감 자료 · 판매·운송비·AJ',self.open_monthly_closing),
                ('annual_closing','연간 마감 · 판매·운송비·AJ',self.open_annual_closing),
                ('customer_ledger','거래처별 판매 마감원장',self.open_customer_ledger),
                ('storage','저장 위치',lambda:self.storage_requested.emit()),
                ('backup','백업',self.backup),('restore','백업 복원',self.restore)):
            action=self.tools_menu.addAction(caption);action.triggered.connect(callback)
            setattr(self,key+'_action',action)
        self.tools_button.setMenu(self.tools_menu)
        for control in (self.request_button,self.tools_button):calendar_layout.addWidget(control)
        stats = FlowLayout()
        self.total_card = CountBadge('전체')
        self.total_card.setToolTip('선택한 날짜와 현재 일력 필터에 해당하는 출고 건수입니다. 같은 출고는 한 번만 셉니다.')
        self.pending_card = CountBadge('확인 필요','진행 중인 출고에서 상차일·상차시간·하차일·도착 요청시간 중 하나라도 미정인 건수. 완료·취소는 제외합니다.')
        self.active_card = CountBadge('진행 중','체크리스트와 별도로 지정한 출고 상태')
        for card in (self.total_card,self.pending_card,self.active_card):stats.addWidget(card)
        self.intake_queue_button=button('미검토 요청서',self.show_unreviewed)
        self.intake_queue_button.setToolTip('접수 날짜에 관계없이 미검토 요청서를 모두 찾습니다. 출고 상태와는 별도입니다.')
        self.intake_queue_button.setObjectName('quietAction')
        self.counts = plain_label()
        self.counts.setWordWrap(False)
        self.counts.setObjectName('muted')
        self.counts.setToolTip('선택한 카드의 조회 범위에 해당하는 출고를 한 번만 셉니다. 선택일 일정은 확인된 상차·하차·방문일, 배송 확인은 선택일까지 전체 미확인 건입니다. 배차 준비는 기존 직접 지정/권장 기준을 유지합니다.')
        stats.addWidget(self.counts);stats.addWidget(self.intake_queue_button)
        self.proof_queue_button=button('증빙 확인 필요 0건',self.show_proof_warnings)
        self.proof_queue_button.setObjectName('quietAction');self.proof_queue_button.setAccessibleName('전체 미처리 증빙 조회')
        stats.addWidget(self.proof_queue_button)
        # Keep the compact legacy summary available from the tools menu; the six
        # cards are the visible daily overview and always count the unfiltered day.
        self.summary_layout=stats
        day_layout.addLayout(stats)
        self.summary_controls=(self.total_card,self.pending_card,self.active_card,self.counts,self.intake_queue_button,self.proof_queue_button)
        summary_action=self.tools_menu.addAction('목록 요약 표시');summary_action.setCheckable(True)
        for control in self.summary_controls:control.hide()
        summary_action.toggled.connect(lambda shown:[control.setVisible(shown) for control in self.summary_controls])
        from dashboard_widgets import Dashboard
        self.dashboard=Dashboard();self.dashboard.selected.connect(self.set_dashboard_filter)
        day_layout.addWidget(self.dashboard)
        self.day_scope_caption=''
        self.day_scope_label=plain_label();self.day_scope_label.setObjectName('muted')
        self.day_scope_label.setAccessibleName('현재 일력 조회 범위')
        self.day_scope_label.setMinimumWidth(0)
        self.day_scope_label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        calendar_layout.insertWidget(5,self.day_scope_label,1)
        divider=QFrame();divider.setObjectName('workspaceDivider');divider.setFixedHeight(1)
        day_layout.addWidget(divider)
        self.daily_list = self.make_list(False)
        self.search_list = self.make_list(True)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        list_panel = QWidget();self.daily_list_panel=list_panel
        panel_layout = QVBoxLayout(list_panel)
        panel_layout.setContentsMargins(0,0,0,0)
        list_heading=QHBoxLayout()
        list_heading.addWidget(self.section_label('출고 목록'))
        list_heading.addStretch()
        self.proof_review_queue_button=button('증빙 연속 검수',self.open_proof_queue)
        self.proof_review_queue_button.setAccessibleName('현재 일력 조회 전체 증빙 연속 검수')
        list_heading.addWidget(self.proof_review_queue_button)
        from shipping_priority import SORT_MODES
        self.sort_button=QToolButton();self.sort_button.setObjectName('quietTool')
        self.sort_button.setAccessibleName('일력 목록 정렬');self.sort_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        sort_menu=QMenu(self.sort_button);self.sort_group=QActionGroup(self);self.sort_group.setExclusive(True);self.sort_actions={}
        for mode,caption in SORT_MODES.items():
            action=QAction(caption,self);action.setCheckable(True);action.setChecked(mode==self.sort_mode)
            action.triggered.connect(lambda checked,selected=mode:self.set_list_sort(selected))
            self.sort_group.addAction(action);sort_menu.addAction(action);self.sort_actions[mode]=action
        self.sort_button.setMenu(sort_menu);list_heading.addWidget(self.sort_button);self.render_sort()
        self.preparation_only=QAction('배차 준비 건만 보기',self);self.preparation_only.setCheckable(True)
        self.preparation_only.setToolTip('선택일의 기존 배차 준비 건과 익일 오전 도착 미배차 건을 표시합니다. 직접 지정 예정은 보존하며 방문출고는 배차 대상에서 제외합니다. 통합 검색에는 적용하지 않습니다.')
        self.filter_button=QToolButton();self.filter_button.setText('필터')
        self.filter_button.setObjectName('quietTool');self.filter_button.setAccessibleName('출고 목록 필터')
        self.filter_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        filters_menu=QMenu(self.filter_button);filters_menu.addAction(self.preparation_only);self.filter_button.setMenu(filters_menu)
        filters_menu.setToolTipsVisible(True)
        list_heading.addWidget(self.filter_button)
        self.daily_heading_bar=QWidget();self.daily_heading_bar.setLayout(list_heading)
        panel_layout.addWidget(self.daily_heading_bar)
        panel_layout.addWidget(self.daily_list)
        list_panel.setMinimumWidth(200)
        self.edit_button=button('수정',self.edit_record)
        self.edit_button.setObjectName('detailEdit')
        self.edit_button.setAccessibleName('선택 출고 수정')
        self.source_button=button('원본 요청서',lambda:self.source_requested.emit(self.selected_id) if self.selected_id else None)
        self.source_button.setEnabled(False)
        self.review_button=button('요청서 검토·수정',lambda:self.review_requested.emit(self.selected_id) if self.selected_id else None)
        self.review_button.setEnabled(False)
        document_controls=QWidget();documents_layout=QHBoxLayout(document_controls);documents_layout.setContentsMargins(0,0,0,0)
        documents_layout.addWidget(self.review_button);documents_layout.addWidget(self.source_button);documents_layout.addStretch()
        self.detail=ShipmentDetails(edit_control=self.edit_button,document_controls=document_controls)
        self.workbench=self.detail.workbench;self.workbench.owner=self
        self.detail.task_changed.connect(self.on_task_change)
        self.detail.dispatch_requested.connect(self.open_dispatch_editor)
        self.detail.work_requested.connect(self.navigate_work)
        self.detail_panel=QWidget();detail_layout=QVBoxLayout(self.detail_panel);detail_layout.setContentsMargins(0,0,0,0)
        self.search_detail_actions=QWidget();self.search_detail_actions.setObjectName('inquiryActions')
        heading=QHBoxLayout(self.search_detail_actions);heading.setContentsMargins(0,0,0,0)
        self.search_notice=ElidingLabel();self.search_notice.setObjectName('muted');heading.addWidget(self.search_notice,1)
        self.search_edit_button=button('수정',self.edit_button.click)
        self.search_edit_button.setAccessibleName('통합 조회 선택 출고 수정')
        self.search_review_button=button('원본·요청서 검수',self.review_button.click)
        self.search_review_button.setAccessibleName('통합 조회 선택 요청서 검토·수정')
        self.search_review_button.setEnabled(False)
        heading.addWidget(self.search_edit_button);heading.addWidget(self.search_review_button)
        self.close_detail = button('상세 닫기',self.collapse_search)
        self.close_detail.hide()
        heading.addWidget(self.close_detail)
        detail_layout.addWidget(self.workbench,1)
        detail_layout.addWidget(self.search_detail_actions);self.search_detail_actions.hide()
        self.splitter.addWidget(list_panel)
        self.splitter.addWidget(self.detail_panel)
        self.splitter.setCollapsible(0,False)
        self.splitter.setCollapsible(1,False)
        self.splitter.setSizes([380,1520])
        self.splitter.setStretchFactor(0,1)
        self.splitter.setStretchFactor(1,4)
        self.compact_bar=QWidget();compact_layout=QHBoxLayout(self.compact_bar);compact_layout.setContentsMargins(0,0,0,0)
        self.compact_record=QComboBox();self.compact_record.setAccessibleName('일력 출고 선택')
        compact_layout.addWidget(self.compact_record,1);self.compact_record.setMinimumWidth(100);self.compact_record.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);self.compact_bar.hide()
        self.compact_record.currentIndexChanged.connect(self.select_compact_record)
        day_layout.addWidget(self.compact_bar)
        day_layout.addWidget(self.splitter,1)
        self.search_proof_review_queue_button=button('증빙 연속 검수',self.open_proof_queue)
        self.search_proof_review_queue_button.setAccessibleName('현재 통합 조회 전체 증빙 연속 검수')
        self.inquiry.summary_row.addWidget(self.search_proof_review_queue_button)
        search_layout.addWidget(self.inquiry)
        search_row = QHBoxLayout()
        self.search = ShippingLineEdit()
        self.search.setPlaceholderText('검색어를 입력하세요…')
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName('출고 통합 검색')
        self.scope = combo({'all':'모든 일정','day':'일력 선택일','undated':'일정 미정'},'all')
        self.scope.setToolTip('보조 일정 필터입니다. 일력 선택일은 기존 요청일·상하차일·방문일·접수일·배차 준비일 표시 기준을 사용합니다. 위 기간·날짜 기준과 함께 적용됩니다.')
        search_row.addWidget(self.search,1)
        self.status_choice=combo({'':'상태 전체',**STATUSES},'')
        self.status_choice.setAccessibleName('통합 조회 진행 상태')
        self.status_choice.currentIndexChanged.connect(lambda:self.set_status(self.status_choice.currentData()))
        search_row.addWidget(self.status_choice)
        search_row.addWidget(self.scope)
        self.search_tools=QWidget();self.search_tools.setObjectName('inquirySearchTools');self.search_tools.setLayout(search_row)
        search_layout.addWidget(self.search_tools)
        self.filter_buttons = {}
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self.status_value = ''
        for key,caption in {'':'전체',**STATUSES}.items():
            control = button(caption,lambda _,value=key:self.set_status(value))
            control.setCheckable(True)
            self.filter_group.addButton(control)
            self.filter_buttons[key] = control
            control.setChecked(key=='')
            control.setParent(self);control.hide()
        self.filter_group.buttonToggled.connect(lambda control,checked:self.sync_status_choice() if checked else None)
        self.unreviewed_only=QCheckBox('미검토 요청서만 보기')
        self.inquiry.add_unreviewed(self.unreviewed_only)
        self.search_count = plain_label()
        self.search_count.setObjectName('muted')
        self.search_count.hide()  # The pager already shows total, range, and date basis.
        self.search_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.search_list_panel=QWidget();search_results=QVBoxLayout(self.search_list_panel);search_results.setContentsMargins(0,0,0,0);search_results.setSpacing(4)
        search_results.addWidget(self.inquiry.pager);search_results.addWidget(self.search_list,1)
        self.search_list_panel.setMinimumWidth(200)
        self.search_splitter.addWidget(self.search_list_panel)
        self.search_splitter.setCollapsible(0,False)
        search_layout.addWidget(self.search_splitter,1)
        # Shared compact controls remain available from daily work and integrated search.
        outer.addWidget(calendar)
        outer.addWidget(self.pages,1)
        self.empty_hint = plain_label()
        self.empty_hint.setObjectName('muted')
        outer.addWidget(self.empty_hint)
        self.notice = WorkspaceNotice('변경 내용은 이 PC에 저장됩니다.')
        self.notice.text_changed.connect(self.search_notice.setText);self.search_notice.setText(self.notice.text())
        self.notice.setObjectName('muted')
        self.notice.setMinimumWidth(0)
        self.notice.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        outer.addWidget(self.notice)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(180)
        self.search_timer.timeout.connect(self.refresh_search)
        self.inquiry.changed.connect(self.refresh_search)
        self.inquiry.page_changed.connect(self.refresh_search)
        self.day.dateChanged.connect(self.day_changed)
        self.preparation_only.toggled.connect(self.set_preparation_filter)
        self.scope.currentIndexChanged.connect(self.refresh_search)
        self.unreviewed_only.toggled.connect(self.refresh_search)
        self.search.textChanged.connect(lambda _:(setattr(self.inquiry,'page',0),self.search_timer.start()))
        self.search.returnPressed.connect(self.refresh_search)
        self.refresh()
        if self.sort_warning:self.notice.setText(self.sort_warning)
        if self.rules_warning:self.notice.setText(self.rules_warning)
        self.dispatch_timer=QTimer(self);self.dispatch_timer.setInterval(1000)
        self.dispatch_timer.timeout.connect(self.refresh_dispatch_clock);self.dispatch_timer.start()
        self.detail.dispatch_copy_requested.connect(self.copy_dispatch_request)
        self.jl_dialog=None
        self.closing_dialog=None
        self.detail.jl_requested.connect(lambda identifier:self.open_jl(identifier))
        self.detail.confirmation_requested.connect(lambda identifier:self.open_jl(identifier,confirmation=True))
        self.proof_dialog=None
        self.detail.proof_requested.connect(self.open_proofs)
        self.detail.delivery_requested.connect(self.confirm_delivery)

    def confirm_delivery(self,identifier):
        import delivery_storage
        try:
            record=self.store.get(identifier);state=delivery_storage.read(self.store,identifier)
            caption='수령' if is_visit(record) else '배송';completed=bool(state['completed_at'])
            message=(caption+' 완료를 해제할까요? 이전 처리 이력은 보존합니다.' if completed else
                '실제로 '+caption+'이 완료된 것을 확인했나요?\n배차·증빙·체크리스트·출고 진행 상태는 자동으로 변경하지 않습니다.')
            if QMessageBox.question(self,caption+' 완료 확인',message,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            delivery_storage.set_completed(self.store,record,not completed,state['revision'])
            self.selected_id=identifier;self.refresh();self.notice.setText(caption+(' 완료를 해제했습니다. 이력은 보존합니다.' if completed else ' 완료를 기록했습니다.'))
        except ShippingError as exc:self.notice.setText(str(exc))

    def open_proofs(self,identifier,task_id):
        if self.proof_dialog is not None:return
        try:
            import proof_storage
            from proof_ui import ProofDialog
            record=self.store.get(identifier)
            task=next((t for t in record.tasks if t.id==task_id and not t.excluded),None)
            category=task_id[1:] if task_id in ('@receipt','@slip') else proof_storage.family(self.store,record,task) if task else None
            if category is None:raise ShippingError('증빙 업무를 다시 선택해 주세요.')
            def saved(identifier):
                self.selected_id=identifier;self.refresh()
            self.proof_dialog=ProofDialog(self.store,record,category,self,task_id=task.id if task else None,on_saved=saved)
            self.proof_dialog.exec()
        except ShippingError as exc:self.notice.setText(str(exc))
        finally:
            if self.proof_dialog is not None:self.proof_dialog.deleteLater();self.proof_dialog=None

    def open_customer_ledger(self):
        if self.closing_dialog is not None:
            self.closing_dialog.raise_();self.closing_dialog.activateWindow();return
        if QApplication.activeModalWidget() is not None or self.editor is not None:
            self.notice.setText('열려 있는 수정·검수 작업을 마친 뒤 판매 마감원장을 조회해 주세요. 입력은 유지합니다.');return
        from customer_ledger_ui import CustomerLedgerDialog
        self.closing_dialog=CustomerLedgerDialog(self.store,self,day=self.day.date())
        try:
            QTimer.singleShot(0,self.closing_dialog.reload)
            self.closing_dialog.exec()
        finally:self.closing_dialog.deleteLater();self.closing_dialog=None

    def open_annual_closing(self):
        if self.closing_dialog is not None:
            self.closing_dialog.raise_();self.closing_dialog.activateWindow();return
        if QApplication.activeModalWidget() is not None or self.editor is not None:
            self.notice.setText('열려 있는 수정·검수 작업을 마친 뒤 연간 자료를 조회해 주세요. 입력은 유지합니다.');return
        from annual_closing_ui import AnnualClosingDialog
        self.closing_dialog=AnnualClosingDialog(self.store,self,day=self.day.date())
        try:
            QTimer.singleShot(0,self.closing_dialog.reload)
            self.closing_dialog.exec()
        finally:self.closing_dialog.deleteLater();self.closing_dialog=None

    def open_monthly_closing(self):
        if self.closing_dialog is not None:
            self.closing_dialog.raise_();self.closing_dialog.activateWindow();return
        if QApplication.activeModalWidget() is not None or self.editor is not None:
            self.notice.setText('열려 있는 수정·검수 작업을 마친 뒤 출력 자료를 조회해 주세요. 입력은 유지합니다.');return
        from monthly_closing_ui import MonthlyClosingDialog
        self.closing_dialog=MonthlyClosingDialog(self.store,self,day=self.day.date())
        try:
            QTimer.singleShot(0,self.closing_dialog.reload)
            self.closing_dialog.exec()
        finally:self.closing_dialog.deleteLater();self.closing_dialog=None

    def open_closing(self):
        if self.closing_dialog is not None:
            self.closing_dialog.raise_();self.closing_dialog.activateWindow();return
        if QApplication.activeModalWidget() is not None or self.editor is not None:
            self.notice.setText('열려 있는 수정·검수 작업을 마친 뒤 출력 자료를 조회해 주세요. 입력은 유지합니다.');return
        from closing_ui import ClosingDialog
        self.closing_dialog=ClosingDialog(self.store,self,day=self.day.date())
        try:
            QTimer.singleShot(0,self.closing_dialog.reload)
            self.closing_dialog.exec()
        finally:self.closing_dialog.deleteLater();self.closing_dialog=None

    def open_jl(self,identifier,*,confirmation=False):
        if self.jl_dialog is not None:return
        try:
            from jl_ui import RequestDialog,ConfirmationDialog
            record=self.store.get(identifier)
            if is_visit(record) or record.status!='active':raise ShippingError('진행 중인 일반 출고에서 배차 정보를 입력해 주세요.')
            if not confirmation and record.dispatch_method=='gosok':raise ShippingError('고쏙은 외부에서 배차하고 배차 접수를 직접 완료해 주세요.')
            def saved(identifier):
                self.selected_id=identifier;self.refresh()
            self.jl_dialog=(ConfirmationDialog(self.store,record,self,on_saved=saved) if confirmation else
                RequestDialog(self.store,record,self,rules=self.current_policy.rules,on_saved=saved,
                    copy_owner=self.ports.copy_owner if self.ports is not None else None))
            self.jl_dialog.exec()
        except ShippingError as exc:self.notice.setText(str(exc))
        finally:
            if self.jl_dialog is not None:self.jl_dialog.deleteLater();self.jl_dialog=None

    def copy_dispatch_request(self,identifier):
        from dispatch_request import request_text
        record=None
        try:
            record=self.store.get(identifier)
            text=request_text(record)
        except ShippingError as exc:
            self.notice.setText(str(exc))
            QMessageBox.information(self,'상차지 확인',str(exc))
            if record is not None and '상차지' in str(exc):self.open_editor(record)
            return
        copier=getattr(self.ports.copy_owner if self.ports is not None else self.window(),'copy_text',None)
        if copier is None:
            self.notice.setText('요청문을 복사하지 못했습니다. 출고도우미 창에서 다시 시도해 주세요.');return
        copier(text)
        self.notice.setText('저장된 정확한 상차지 주소로 배차 요청문 복사를 요청했습니다. 원본 일정과 업무 이력은 변경하지 않았습니다.')

    def refresh_dispatch_clock(self):
        if (not self.isVisible() or QApplication.activeModalWidget() is not None or self.editor is not None
                or self.dispatch_editor is not None or self.rules_editor is not None
                or (self.ports.is_closing() if self.ports is not None else getattr(self.window(),'closing',False))):
            return
        if self.next_dispatch_update is not None and self.clock()>=self.next_dispatch_update:self.refresh()

    def open_dispatch_rules(self,parent=None):
        if self.rules_editor is not None:
            self.rules_editor.raise_();self.rules_editor.activateWindow();return
        from dispatch_rules_ui import RuleEditor
        self.rules_editor=RuleEditor(self.rule_settings,self.rules,parent or self,self.rules_warning)
        try:
            if self.rules_editor.exec()==QDialog.DialogCode.Accepted:
                self.rules,self.rules_warning=self.rule_settings.load()
                self.refresh()
                self.notice.setText(self.rules_warning or '배차 권장 규칙을 저장했습니다. 원본 일정·출고·업무 이력은 변경하지 않았습니다.')
        finally:self.rules_editor.deleteLater();self.rules_editor=None

    def render_sort(self):
        from shipping_priority import SORT_MODES
        self.sort_button.setText('정렬 · '+{'priority':'상차일','arrival':'도착','registered':'등록'}[self.sort_mode])
        self.sort_button.setToolTip(SORT_MODES[self.sort_mode]+'\n기본: 날짜순 → 날짜별 방문 → 일반 상차 → 오후 상차·익일 하차\n각 그룹의 시간순 · 시각 미정은 지정 건 뒤 · 완료·취소는 마지막\n배차 권장 계산·경과 경고는 정렬과 별도로 유지')
        for mode,action in self.sort_actions.items():action.setChecked(mode==self.sort_mode)

    def set_list_sort(self,mode):
        if mode==self.sort_mode:return
        from hotkey_settings import SettingsError
        try:self.sort_settings.save(mode)
        except SettingsError as exc:
            self.notice.setText(str(exc));self.render_sort();return
        self.sort_mode=mode;self.render_sort()
        self.refresh()

    @staticmethod
    def section_label(text):
        result = plain_label(text)
        result.setObjectName('sectionTitle')
        return result

    def render_counts(self):
        self.counts.setText(self.summary_text)

    def make_list(self, searching):
        listing = QListWidget()
        listing.setFont(QFont(DEFAULT_THEME.font_family,10))
        listing.setMinimumWidth(200)
        listing.setSpacing(0)
        listing.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        listing.setAccessibleName('출고 이력 검색 결과' if searching else '날짜별 출고 목록')
        listing.setItemDelegate(ShipmentCardDelegate(listing,search=searching))
        listing.currentItemChanged.connect(self.select_record)
        listing.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        listing.customContextMenuRequested.connect(lambda point,view=listing:self.show_context_menu(view,point))
        if searching:
            listing.itemClicked.connect(self.toggle_search)
            listing.itemActivated.connect(self.toggle_search)
        else:
            listing.itemDoubleClicked.connect(lambda _:self.edit_record())
        return listing

    def show_context_menu(self,listing,point):
        item=listing.itemAt(point)
        if item is None:return
        listing.setCurrentItem(item)
        menu=QMenu(listing);action=menu.addAction('출고 삭제 · 휴지통으로 이동')
        action.triggered.connect(lambda:self.move_to_trash(item.data(Qt.ItemDataRole.UserRole+1)))
        try:menu.exec(listing.viewport().mapToGlobal(point))
        finally:menu.deleteLater()

    def move_to_trash(self,row):
        question=QMessageBox(self);question.setWindowTitle('출고를 휴지통으로 이동')
        question.setTextFormat(Qt.TextFormat.PlainText)
        question.setText((row['customer'] or '거래처 미확인')+' 출고를 목록에서 숨길까요?\n원본·품목·체크리스트·배차·변경 이력은 보관하며 휴지통에서 복원할 수 있습니다.')
        question.setStandardButtons(QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        question.setDefaultButton(QMessageBox.StandardButton.No)
        try:accepted=question.exec()==QMessageBox.StandardButton.Yes
        finally:question.deleteLater()
        if not accepted:return
        try:self.store.set_trashed(row['id'],row['version'],True)
        except ShippingError as exc:self.notice.setText(str(exc));return
        self.refresh();self.notice.setText('출고를 휴지통으로 옮겼습니다. 원본과 진행 이력은 보존했으며 휴지통에서 복원할 수 있습니다.')

    def open_trash(self):
        if self.trash_dialog is not None:return
        from trash_ui import TrashDialog
        dialog=TrashDialog(self.store,self)
        self.trash_dialog=dialog
        dialog.restored.connect(self.trash_restored)
        try:dialog.exec()
        finally:dialog.deleteLater();self.trash_dialog=None
        if not (self.ports.is_closing() if self.ports is not None else getattr(self.window(),'closing',False)):self.refresh()

    def trash_restored(self,identifier):
        self.selected_id=identifier
        self.refresh()
        visible=any(r['id']==identifier for r in self.rows)
        self.notice.setText('출고를 복원했습니다. 원본과 진행 이력은 유지합니다.'+('' if visible else ' 현재 날짜·필터 밖의 건은 전체 검색에서 확인할 수 있습니다.'))

    @property
    def list_widget(self):return self.daily_list if self.mode=='day' else self.search_list
    @property
    def info(self):return self.detail.info
    @property
    def memo(self):return self.detail.memo
    @property
    def history(self):return self.detail.history
    @property
    def task_actions(self):return self.detail.task_actions
    @property
    def task_layout(self):return self.detail.task_layout

    def show_daily(self):self.set_mode('day')
    def show_search(self):self.set_mode('search')

    def show_inquiry(self,view):
        if self.ports is not None:self.ports.reveal()
        else:
            owner=self.window()
            if getattr(owner,'workspace',None) is self:owner.pages.setCurrentIndex(0)
        if view=='day':self.show_daily();return
        if view!=self.inquiry.view:self.inquiry.view=view;self.inquiry.page=0
        self.show_search()

    def set_mode(self, mode):
        if self.browsing_blocked():
            for key,control in self.inquiry_buttons.items():control.setChecked(key==('day' if self.mode=='day' else self.inquiry.view))
            return False
        changed=mode!=self.mode
        if changed:
            self.selections[self.mode]=self.selected_id
            if self.mode=='day':self.daily_sizes=self.splitter.sizes()
            self.detail_panel.setParent(None)
            self.mode=mode
            self.selected_id=self.selections[mode]
            target=self.splitter if mode=='day' else self.search_splitter
            target.addWidget(self.detail_panel)
        self.pages.setCurrentIndex(0 if mode=='day' else 1)
        for key,control in self.inquiry_buttons.items():control.setChecked(key==('day' if mode=='day' else self.inquiry.view))
        self.close_detail.setVisible(mode=='search')
        self.search_detail_actions.setVisible(mode=='search')
        self.notice.setVisible(mode!='search')
        self.detail_panel.setVisible(True)
        refreshed=self.refresh()
        if mode=='day' and changed:self.splitter.setSizes(self.daily_sizes or [380,1520])
        if mode=='search' and changed:self.search_splitter.setSizes([400,600])
        self.mode_changed.emit(mode)
        self.reflow_workbench()
        return refreshed

    def showEvent(self,event):
        super().showEvent(event)
        if not self.initial_layout_done:
            self.initial_layout_done=True
            QTimer.singleShot(0,self,self.initialize_panel_sizes)

    def initialize_panel_sizes(self):
        if self.mode=='day':
            width=self.splitter.width()
            self.splitter.setSizes([width//5,width*4//5])
            self.daily_sizes=self.splitter.sizes()
        self.reflow_workbench()

    def select_compact_record(self,index):
        identity=self.compact_record.itemData(index)
        for row in range(self.daily_list.count()):
            if self.daily_list.item(row).data(Qt.ItemDataRole.UserRole)==identity:
                self.daily_list.setCurrentRow(row);break

    def reflow_workbench(self):
        if not hasattr(self,'workbench'):return
        tiny=self.width()<820 and self.mode=='day'
        self.day_scope_label.setVisible(self.mode=='day' and not tiny)
        self.render_day_scope()
        self.daily_list_panel.setVisible(not tiny)
        self.compact_bar.setVisible(tiny)
        layout=self.daily_heading_bar.parentWidget().layout()
        if tiny and self.daily_heading_bar.parentWidget() is not self.compact_bar:
            layout.removeWidget(self.daily_heading_bar);self.compact_bar.layout().addWidget(self.daily_heading_bar);self.daily_heading_bar.show()
        elif not tiny and self.daily_heading_bar.parentWidget() is not self.daily_list_panel:
            layout.removeWidget(self.daily_heading_bar);self.daily_list_panel.layout().insertWidget(0,self.daily_heading_bar);self.daily_heading_bar.show()
        self.daily_heading_bar.layout().itemAt(0).widget().setVisible(not tiny)
        self.proof_review_queue_button.setText('증빙 검수' if tiny else '증빙 연속 검수')
        self.workbench.reflow()

    def render_day_scope(self):
        from shipping_dashboard import CARDS
        self.day_scope_label.setText(self.day_scope_caption if self.width()>=1220 else
            '선택일까지 배송·수령 미확인' if self.dashboard_filter=='delivery' else CARDS[self.dashboard_filter][0])
        self.day_scope_label.setToolTip(self.day_scope_caption)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.reflow_workbench()

    def move_day(self, delta):self.day.setDate(self.day.date().addDays(delta))

    def focus_registered(self,record):
        """Reveal a saved intake without inventing a date in the document's fields."""
        from regional_dispatch import Policy
        from shipping_day_scope import schedule_reasons
        from shipping_dashboard import attach_context
        policy=Policy(self.rules,self.clock(),self.rules_warning)
        day=self.day.date().toString('yyyy-MM-dd')
        row=self.store.list(identifiers=[record.id],dispatch_policy=policy)[0]
        attach_context(self.store,[row])
        possible=(day,record.visit_date) if is_visit(record) else (day,record.loading_date,record.unloading_date)
        day=next((value for value in possible if value and schedule_reasons(row,value)),None)
        filtered=self.preparation_only.isChecked() or self.dashboard_filter!='all'
        if day is None:
            # Registration still reveals the saved record even without any confirmed
            # schedule. Use the existing all-period inquiry and its real page order.
            for control in (self.inquiry.company,self.inquiry.method,self.inquiry.kind,self.inquiry.period):
                control.blockSignals(True);control.setCurrentIndex(control.findData('all'));control.blockSignals(False)
            self.inquiry.range_box.hide();self.inquiry.view='all';self.inquiry.page=0
            for control in (self.search,self.scope,self.unreviewed_only,self.inquiry.proof_only):control.blockSignals(True)
            self.search.clear();self.scope.setCurrentIndex(self.scope.findData('all'))
            self.unreviewed_only.setChecked(False);self.inquiry.proof_only.setChecked(False)
            for control in (self.search,self.scope,self.unreviewed_only,self.inquiry.proof_only):control.blockSignals(False)
            self.status_value='';self.filter_buttons[''].setChecked(True)
            from shipping_query import identifiers
            specification=self.inquiry.specification(self)
            identities=identifiers(self.store,specification,policy=policy)
            self.inquiry.page=identities.index(record.id)//specification.page_size
            self.selections['search']=record.id;self.selected_id=record.id
            self.set_mode('search')
            if self.current is None or self.current.id!=record.id:
                raise ShippingError('출고를 저장했지만 목록을 갱신하지 못했습니다. 새로고침해 주세요.')
            self.notice.setText('확정 일정이 없어 전체 출고에서 등록 건을 표시합니다. 일정은 변경하지 않았습니다.')
            return filtered
        self.dashboard_filter='all';self.dashboard.choose('all')
        self.preparation_only.blockSignals(True);self.preparation_only.setChecked(False);self.preparation_only.blockSignals(False)
        self.day.blockSignals(True);self.day.setDate(QDate.fromString(day,'yyyy-MM-dd'));self.day.blockSignals(False)
        self.selections['day']=record.id;self.selected_id=record.id
        self.set_mode('day')
        if self.current is None or self.current.id!=record.id:
            raise ShippingError('출고를 저장했지만 목록을 갱신하지 못했습니다. 새로고침해 주세요.')
        self.detail.verticalScrollBar().setValue(0)
        return filtered
    def day_changed(self):
        if self.browsing_blocked():
            self.day.blockSignals(True);self.day.setDate(self.applied_day);self.day.blockSignals(False)
            self.notice.setText('열린 작업창의 입력을 저장하거나 취소한 뒤 날짜를 이동해 주세요.')
            return
        if self.set_mode('day') is False:
            self.day.blockSignals(True);self.day.setDate(self.applied_day);self.day.blockSignals(False)
    def refresh_search(self):
        modal=QApplication.activeModalWidget()
        if (self.editor is not None or getattr(self,'jl_dialog',None) is not None or getattr(self,'proof_dialog',None) is not None
                or (modal is not None and modal is not self.inquiry.active_dialog)):
            self.search_timer.start()
            return
        if self.mode!='search':self.set_mode('search')
        else:self.refresh()

    def set_status(self, value):
        self.status_value=value
        self.filter_buttons[value].setChecked(True)
        self.sync_status_choice()
        self.inquiry.page=0
        self.refresh_search()

    def sync_status_choice(self):
        self.status_choice.blockSignals(True)
        self.status_choice.setCurrentIndex(self.status_choice.findData(self.status_value))
        self.status_choice.blockSignals(False)

    def show_unreviewed(self):
        for control in (self.inquiry.company,self.inquiry.method,self.inquiry.kind,self.inquiry.period):
            control.blockSignals(True);control.setCurrentIndex(control.findData('all'));control.blockSignals(False)
        self.inquiry.range_box.hide();self.inquiry.page=0;self.inquiry.view='all'
        for control in (self.search,self.scope,self.unreviewed_only,self.inquiry.proof_only):control.blockSignals(True)
        self.search.clear();self.scope.setCurrentIndex(self.scope.findData('all'))
        self.unreviewed_only.setChecked(True)
        self.inquiry.proof_only.setChecked(False)
        for control in (self.search,self.scope,self.unreviewed_only,self.inquiry.proof_only):control.blockSignals(False)
        self.status_value='';self.filter_buttons[''].setChecked(True)
        self.show_search()

    def show_proof_warnings(self):
        for control in (self.inquiry.company,self.inquiry.method,self.inquiry.kind,self.inquiry.period):
            control.blockSignals(True);control.setCurrentIndex(control.findData('all'));control.blockSignals(False)
        self.inquiry.range_box.hide();self.inquiry.page=0;self.inquiry.view='all'
        for control in (self.search,self.scope,self.unreviewed_only,self.inquiry.proof_only):control.blockSignals(True)
        self.search.clear();self.scope.setCurrentIndex(self.scope.findData('all'));self.unreviewed_only.setChecked(False)
        self.inquiry.proof_only.setChecked(True)
        for control in (self.search,self.scope,self.unreviewed_only,self.inquiry.proof_only):control.blockSignals(False)
        self.status_value='';self.filter_buttons[''].setChecked(True);self.show_search()

    def browsing_blocked(self):
        return (self.editor is not None or self.dispatch_editor is not None or self.rules_editor is not None
                or self.jl_dialog is not None or self.proof_dialog is not None or QApplication.activeModalWidget() is not None)

    def open_proof_queue(self):
        if self.browsing_blocked():return
        # Apply pending input once, without resetting any current filter.
        if not self.refresh():return
        from proof_queue_data import capture
        from proof_queue_ui import ProofQueueDialog
        dialog=None
        try:
            identities=capture(self.store,self.review_scope)
            if not identities:
                self.notice.setText('현재 조회 조건에 맞는 검수 출고가 없습니다.');return
            dialog=ProofQueueDialog(self.store,identities,self.review_scope.caption,self,selected_id=self.selected_id)
            self.proof_dialog=dialog;dialog.exec()
        except ShippingError as exc:self.notice.setText(str(exc))
        finally:
            if dialog is not None:dialog.deleteLater()
            self.proof_dialog=None
            self.refresh()

    def set_dashboard_filter(self,key):
        from shipping_dashboard import CARDS
        if key not in CARDS:return
        if self.browsing_blocked():
            self.dashboard.choose(self.dashboard_filter);return
        before=self.dashboard_filter;self.dashboard_filter=key
        self.preparation_only.blockSignals(True);self.preparation_only.setChecked(key=='dispatch');self.preparation_only.blockSignals(False)
        if not self.refresh():
            self.dashboard_filter=before
            self.preparation_only.blockSignals(True);self.preparation_only.setChecked(before=='dispatch');self.preparation_only.blockSignals(False)
        else:
            self.notice.setText('배차 준비 건만 표시합니다. 통합 검색은 별도로 조회합니다.' if key=='dispatch' else
                '선택일의 상차·하차·방문 일정을 표시합니다. 미래·미정 건은 상단 전체 출고에서 확인하세요.' if key=='all' else
                '선택일까지의 전체 배송·수령 미확인 건입니다. 지난 미확인은 실제 배송 지연을 뜻하지 않습니다.' if key=='delivery' else CARDS[key][0]+' 업무에 해당하는 출고를 표시합니다.')
        self.dashboard.choose(self.dashboard_filter)
        self.filter_button.setText('필터 · 준비' if self.preparation_only.isChecked() else '필터')

    def set_preparation_filter(self,checked):
        self.set_dashboard_filter('dispatch' if checked else 'all')

    def refresh(self):
        from regional_dispatch import Policy,stamp
        policy=Policy(self.rules,self.clock(),self.rules_warning)
        self.search_timer.stop()
        self.filter_button.setText('필터 · 준비' if self.preparation_only.isChecked() else '필터')
        self.weekday.setText(('월요일','화요일','수요일','목요일','금요일','토요일','일요일')[self.day.date().dayOfWeek()-1])
        scope='day' if self.mode=='day' else self.scope.currentData()
        try:
            applied_spec=None
            if self.mode=='search':
                from shipping_query import fetch
                applied_spec=self.inquiry.specification(self)
                result=fetch(self.store,applied_spec,policy=policy)
                self.inquiry.loaded(result);rows=result['rows']
                from uni_data.proof_review import summaries
                proof_status=summaries(self.store,[r['id'] for r in rows])
                from shipping_completion import summaries as completion_summaries
                completion=completion_summaries(self.store,rows,proof_status)
                for row in rows:
                    row['proof_status']=proof_status.get(row['id'],{'warning':False,'reasons':[],'caption':''})
                    row['work_complete']=completion.get(row['id'],{}).get('complete',False)
            else:
                from shipping_day_scope import collect
                groups=collect(self.store,self.day.date().toString('yyyy-MM-dd'),self.sort_mode,policy)
                rows=groups[self.dashboard_filter]
            intake_count=self.store.pending_intake_count()
            from uni_data.proof_review import warning_count
            proof_count=warning_count(self.store)
        except ShippingError as exc:
            self.notice.setText(str(exc))
            if self.mode=='search':self.notice.show()
            return False
        preparation_only=self.mode=='day' and self.dashboard_filter=='dispatch'
        if self.mode=='search' and self.unreviewed_only.isChecked():
            rows=[row for row in rows if row.get('intake_state')=='unreviewed']
        if self.mode=='day':
            self.dashboard_groups=groups
            self.dashboard.update_groups(self.dashboard_groups,self.day.date().toString('yyyy-MM-dd'))
            self.dashboard.choose(self.dashboard_filter)
            from shipping_day_scope import caption
            scope_text=caption(self.dashboard_filter,self.day.date().toString('yyyy-MM-dd'))
            if self.dashboard_filter=='delivery':
                past=sum((r['visit_date'] if is_visit(r) else r['unloading_date'])<self.day.date().toString('yyyy-MM-dd') for r in rows)
                scope_text+=f' · 지난 {past}건 / 선택일 {len(rows)-past}건'
            self.day_scope_caption=scope_text
            self.render_day_scope()
        self.current_policy=policy
        timed_rows=[r for group in self.dashboard_groups.values() for r in group] if self.mode=='day' else rows
        boundaries=[stamp(r.get('dispatch_day'),r.get('dispatch_clock')) for r in timed_rows]
        midnight=policy.now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
        self.next_dispatch_update=min([v for v in boundaries if v is not None and v>policy.now]+[midnight])
        self.proof_queue_button.setText(f'증빙 확인 필요 {proof_count}건')
        self.proof_queue_button.setToolTip('현재 날짜와 별도로 전체 미처리 증빙을 한 출고당 한 건으로 집계합니다. 배송 완료 건도 증빙 해결까지 표시합니다.')
        self.intake_queue_button.setText(f'미검토 요청서 {intake_count}건')
        self.rows=rows
        self.compact_record.blockSignals(True);self.compact_record.clear()
        prefix=''
        if self.mode=='day':
            prefix=(self.day.date().toString('M/d')+'까지 미확인 · ') if self.dashboard_filter=='delivery' else ('선택일 일정 · ' if self.dashboard_filter=='all' else '')
            self.compact_record.setToolTip(self.day_scope_caption)
        for row in rows:self.compact_record.addItem(prefix+('★ ' if row['urgent'] else '')+shipment_title(row),row['id'])
        self.compact_record.blockSignals(False)
        listing=self.list_widget
        scroll_value=listing.verticalScrollBar().value()
        previous=self.selected_id
        listing.blockSignals(True)
        listing.clear()
        chosen=0
        for i,row in enumerate(rows):
            if row.get('date_reasons'):row['display_day']=self.day.date().toString('yyyy-MM-dd')
            text=('★ 긴급 ' if row['urgent'] else '')+shipment_title(row)+' · '+STATUSES[row['status']]
            if row.get('intake_state')=='unreviewed':text+=' · 요청서 미검토'
            text+='\n'+(row.get('item_names') or '')
            if not is_visit(row):
                text+='\n상차 '+(row['loading_date'] or '미정')+' '+row['loading_time']
                text+='\n하차 '+(row['unloading_date'] or '미정')+' '+row['unloading_time']
            text+='\n'+arrival_caption(row)+'\n남은 업무: '+next_work(row)+'\n'+' · '.join(work_signals(row))
            if row.get('inquiry'):
                text+='\n'+row['inquiry_company']+' · '+('방문출고' if is_visit(row) else '일반 출고')+'\n'+row['inquiry_status']
                if row['confirmation_warning']:text+='\n'+row['confirmation_warning']
                if row.get('delivery_at'):text+='\n완료 확인 처리: '+row['delivery_at']
                if row.get('inquiry_reason'):text+='\n배차 권장 근거: '+row['inquiry_reason']
            hints=priority_work(row)
            if hints:text+='\n우선 확인: '+' · '.join(hints)
            calendar_reason=calendar_caption(row)
            if calendar_reason:text+='\n표시 기준: '+calendar_reason
            preparation=preparation_caption(row)
            if preparation:text+='\n'+preparation
            if row.get('priority_reason'):text+='\n배차 상태: '+row['priority_label']+'\n'+row['priority_reason']
            if row.get('sort_reason'):text+='\n정렬 기준: '+row['sort_reason']
            if row.get('proof_status',{}).get('warning'):text+='\n증빙 확인 필요: '+' · '.join(row['proof_status']['reasons'])
            if row.get('regional_caption'):text+='\n배차 확인: '+row['regional_caption']
            if row.get('work_complete'):text+='\n필요 업무 모두 완료 · 배송/수령·증빙 확인 포함'
            if row.get('sort_gaps'):text+='\n일정 확인: '+' · '.join(row['sort_gaps'])
            item=QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole,row['id'])
            item.setData(Qt.ItemDataRole.UserRole+1,row)
            reasons=reason_caption(row)
            item.setToolTip(text+'\n도착 요청: '+(row['arrival_request'] or '미정')+
                            ('\n이 날짜에 표시된 이유: '+reasons if reasons else ''))
            listing.addItem(item)
            if row['id']==previous:chosen=i
        listing.blockSignals(False)
        if rows:
            listing.setCurrentRow(chosen)
        else:self.select_record(None)
        listing.verticalScrollBar().setValue(scroll_value)
        self.total_card.set_count(len(rows))
        self.pending_card.set_count(sum(bool(missing_information(r)) for r in rows))
        self.active_card.set_count(sum(r['status']=='active' for r in rows))
        unfinished=sum(r['status']=='active' and r['pending_count']>0 for r in rows)
        self.counts.setText('미처리 %d건 · '%unfinished+'★ 긴급 %d건 · 취소 %d건' % (
            sum(bool(r['urgent']) for r in rows),sum(r['status']=='cancelled' for r in rows))+
            (' · 배차 준비 건만 보기' if preparation_only else ''))
        unreviewed=sum(row.get('intake_state')=='unreviewed' for row in rows)
        if any(row.get('received_day') for row in rows):
            self.counts.setText(self.counts.text()+f' · 표시 중 미검토 {unreviewed}건')
        self.summary_text=self.counts.text();self.render_counts()
        if self.mode=='search':self.counts.setText(f'조회 {self.inquiry.count}건 · 현재 페이지 {len(rows)}건')
        total=self.inquiry.count if self.mode=='search' else len(rows)
        self.search_count.setText(f'검색 결과 {total}건'+(' · 미검토 요청서' if self.unreviewed_only.isChecked() else '')+' · 선택한 출고의 상세를 오른쪽에서 확인합니다.')
        self.empty_hint.setText('선택한 날짜에 배차 준비할 출고가 없습니다. 날짜를 바꾸거나 ‘배차 준비 건만 보기’를 해제해 보세요.' if not rows and preparation_only else
            '선택일까지 배송·수령을 확인할 건이 없습니다. 완료로 자동 처리한 것은 아닙니다.' if not rows and self.mode=='day' and self.dashboard_filter=='delivery' else
            '이 업무 조건에 해당하는 출고가 없습니다. 상단 전체 출고나 다른 날짜를 선택해 보세요.' if not rows and self.mode=='day' and self.dashboard_filter!='all' else
            '선택일의 확정된 일정이 없습니다. 미래·미정 건은 상단 전체 출고에서 확인하세요.' if not rows and self.mode=='day' else
            '검색 결과가 없습니다. 검색어·기간·상태 필터를 확인해 주세요.' if not rows else '')
        self.empty_hint.setVisible(not rows)
        if self.mode=='search':
            if not any(r['id']==self.expanded_id for r in rows):self.expanded_id=None
            elif self.selected_id!=self.expanded_id:
                self.expanded_id=self.selected_id
            self.detail_panel.setVisible(bool(rows))
            self.notice.setVisible(not bool(rows))
            self.search_list.itemDelegate().expanded_id=self.expanded_id
            self.search_list.viewport().update()
        from proof_queue_data import ReviewScope
        if self.mode=='search':
            from shipping_query import VIEWS,DATE_BASES
            caption='통합 조회 · '+VIEWS[applied_spec.view]+' · '+DATE_BASES[applied_spec.date_basis]
            caption+=' · '+(applied_spec.start or '시작 제한 없음')+' ~ '+(applied_spec.end or '종료 제한 없음')
            caption+=' · '+' · '.join(control.currentText() for control in (self.inquiry.company,self.inquiry.method,self.inquiry.kind,self.inquiry.sort,self.scope))
            caption+=(' · 증빙 확인 필요' if applied_spec.proof_only else '')+(' · 미검토' if applied_spec.unreviewed else '')
            caption+=(' · '+STATUSES[applied_spec.status] if applied_spec.status else '')+(' · 검색: '+applied_spec.query if applied_spec.query else '')
        else:
            caption=self.day_scope_caption
        self.review_scope=ReviewScope(self.mode,self.day.date().toString('yyyy-MM-dd'),self.sort_mode,self.dashboard_filter,policy,applied_spec,caption)
        if self.mode=='search':self.inquiry.summary.setText(caption.removeprefix('통합 조회 · '))
        self.proof_review_queue_button.setEnabled(bool(rows));self.search_proof_review_queue_button.setEnabled(bool(total))
        if self.mode=='day':self.applied_day=self.day.date()
        return True

    def select_record(self, item, previous=None):
        self.selected_id=item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        self.compact_record.blockSignals(True)
        self.compact_record.setCurrentIndex(self.compact_record.findData(self.selected_id))
        self.compact_record.blockSignals(False)
        self.selections[self.mode]=self.selected_id
        self.edit_button.setEnabled(self.selected_id is not None)
        try:
            self.source_button.setEnabled(bool(self.selected_id and self.store.has_request(self.selected_id)))
            intake=self.store.intake(self.selected_id) if self.selected_id else None
            self.review_button.setEnabled(intake is not None)
            self.search_edit_button.setEnabled(self.selected_id is not None)
            self.search_review_button.setEnabled(self.review_button.isEnabled())
            self.current=self.store.get(self.selected_id) if self.selected_id else None
            record=self.current
            if record:
                lines=[]
                for name in FIELD_LABELS:
                    if name in ('recipient','request_date','vehicle','dispatch_note','status','cancel_reason') or (is_visit(record) and name in ('loading_date','loading_time','unloading_date','unloading_time','loading_place','unloading_place','arrival_request','transport')):
                        value=getattr(record,name)
                        if name=='transport':value=TRANSPORT[value]
                        elif name=='status':value=STATUSES[value]
                        elif name in ('shipping_company','dispatch_method'):
                            from jl_dispatch import COMPANIES,METHODS
                            from uni_data.reference_data import company_label
                            value=company_label(record) if name=='shipping_company' else METHODS[value]
                        lines.append(FIELD_LABELS[name]+': '+(value or '미정'))
                if record.urgent and not (record.visit_date if is_visit(record) else record.unloading_date):
                    lines.append('익일 납품 요청인지 확인해 주세요. 날짜는 자동 지정하지 않습니다.')
                if record.cancelled_at:lines.append('\n최근 취소 시각: '+record.cancelled_at)
                lines.extend(['\n등록: '+record.created_at,'수정: '+record.updated_at])
                memo=record.memo or '메모 없음'
                memo+='\n\n최초 메모 작성: '+(record.memo_created_at or '없음')+'\n최근 메모 수정: '+(record.memo_updated_at or '없음')
                from dispatch_plan import summary,suggest,history_text as dispatch_history_text
                plan=self.store.dispatch_plan(record.id)
                dispatch_history=dispatch_history_text(self.store.dispatch_history(record.id))
                history=history_text(self.store.history(record.id))
                import jl_storage
                confirmation,_=jl_storage.read(self.store,record.id,confirmation=True)
                jl_history=jl_storage.history(self.store,record.id)
                if jl_history:history+='\n\n배차 요청·확정 이력\n'+jl_storage.history_text(jl_history)
                import proof_storage
                proof_history=proof_storage.history_text(self.store,record.id)
                if proof_history:history+='\n\n업무 증빙 이력\n'+proof_history
                if dispatch_history:history+='\n배차 요청 예정 이력\n'+dispatch_history
                context=item.data(Qt.ItemDataRole.UserRole+1)
                context=dict(context);context['jl_confirmation']=asdict(confirmation) if confirmation else None
                context['proof']=proof_storage.context(self.store,record)
                from uni_data.proof_review import summaries
                context['proof_status']=summaries(self.store,[record.id]).get(record.id,{'warning':False,'reasons':[],'caption':''})
                import delivery_storage
                context['delivery']=delivery_storage.read(self.store,record.id)
                from shipping_dashboard import attach_context
                attach_context(self.store,[context])
                context['display_day']=self.day.date().toString('yyyy-MM-dd')
                if context.get('regional_result'):
                    from regional_calendar import detail_text
                    dispatch_text=detail_text(context,self.current_policy.now)
                    dispatch_reason=context['regional_result']['reason_text']
                else:dispatch_text,dispatch_reason=summary(record,plan),suggest(record).reason
                self.detail.load(record,info='\n'.join(lines),memo=memo,history=history,
                                 dispatch_text=dispatch_text,dispatch_reason=dispatch_reason,
                                 intake=intake,summary_context=context)
            else:self.detail.load(None)
        except ShippingError as exc:
            self.current=None
            self.selected_id=None
            self.edit_button.setEnabled(False)
            self.source_button.setEnabled(False)
            self.review_button.setEnabled(False)
            self.search_edit_button.setEnabled(False);self.search_review_button.setEnabled(False)
            self.detail.load(None)
            self.notice.setText(str(exc))

    def toggle_search(self, item):
        identity=item.data(Qt.ItemDataRole.UserRole)
        self.expanded_id=None if self.expanded_id==identity else identity
        self.detail_panel.setVisible(self.expanded_id is not None)
        self.notice.setVisible(self.expanded_id is None)
        self.search_list.itemDelegate().expanded_id=self.expanded_id
        self.search_list.viewport().update()

    def collapse_search(self):
        self.expanded_id=None
        self.detail_panel.hide()
        self.notice.show()
        self.search_list.itemDelegate().expanded_id=None
        self.search_list.viewport().update()

    def show_section(self, key):
        if self.mode=='search' and self.selected_id:
            self.expanded_id=self.selected_id
            self.detail_panel.show()
            self.notice.hide()
        self.detail.show_section(key)

    def on_task_change(self, shipment_id, task_id, state):
        if self.current is None or shipment_id!=self.current.id or state not in TASK_STATES:return
        task=next((t for t in self.current.tasks if t.id==task_id and not t.excluded),None)
        if task is None or task.state==state:return
        if locked_task(task,self.current):return
        if state=='done':
            import proof_storage
            try:needed=proof_storage.missing(self.store,self.current,task)
            except ShippingError as exc:self.notice.setText(str(exc));return
            if needed:
                self.notice.setText(needed);self.open_proofs(shipment_id,task_id);return
        version=self.current.version
        if task.state=='done':
            if not self.confirm_task_reopen(task,state):return
            if self.current is None or self.current.id!=shipment_id or self.current.version!=version:
                self.notice.setText('출고 정보가 변경되었습니다. 최신 업무 상태를 확인한 뒤 다시 선택해 주세요.')
                return
        self.change_task(task_id,state)

    def confirm_task_reopen(self,task,state):
        dialog=QMessageBox(self)
        dialog.setObjectName('taskReopenConfirmation')
        dialog.setIcon(QMessageBox.Icon.Question)
        dialog.setWindowTitle('완료 해제 확인')
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText('“'+task.title+'” 업무의 완료 상태를 해제하고\n'+TASK_STATES[state]+'로 변경할까요?')
        confirm=dialog.addButton('완료 해제',QMessageBox.ButtonRole.AcceptRole)
        cancel=dialog.addButton('취소',QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        self.task_confirmation=dialog
        try:
            dialog.exec()
            return dialog.clickedButton() is confirm
        finally:self.task_confirmation=None;dialog.deleteLater()

    def change_task(self, identifier, state):
        if self.current is None or not any(task.id==identifier for task in self.current.tasks):return
        previous_id=self.current.id
        morning=any(r['id']==previous_id and r.get('morning_dispatch_on_date') for r in self.rows)
        record = deepcopy(self.current)
        for task in record.tasks:
            if task.id == identifier: task.state = state
        saved=False
        try:
            self.store.save(record, '체크리스트 상태 변경')
            saved=True
            self.notice.setText('업무 상태를 저장했습니다.')
        except ShippingError as exc:
            self.notice.setText(str(exc))
        self.refresh()
        if saved and morning and not any(r['id']==previous_id for r in self.rows):
            self.notice.setText('업무 상태를 저장했습니다. 선택일의 익일 오전 배차 준비 대상에서 제외됐습니다. 출고는 삭제하지 않았으며 하차 예정일이나 통합 검색에서 확인할 수 있습니다.')

    def new_record(self):
        self.open_editor(Shipment(request_date=self.day.date().toString('yyyy-MM-dd')))

    def open_dispatch_editor(self,identifier):
        if self.dispatch_editor is not None:return
        editing_day=self.day.date().toString('yyyy-MM-dd')
        from dispatch_ui import DispatchEditor
        try:
            record=self.store.get(identifier)
            if is_visit(record):
                self.notice.setText('방문출고는 배차 접수가 해당 없음입니다. 이전 배차 예정·이력은 보존합니다.');return
            context=next((r for r in self.rows if r['id']==identifier),{})
            self.dispatch_editor=DispatchEditor(self.store,record,self,regional_result=context.get('regional_result'))
        except ShippingError as exc:self.notice.setText(str(exc));return
        try:
            if self.dispatch_editor.exec()==QDialog.DialogCode.Accepted:
                self.refresh()
                visible=any(row['id']==identifier for row in self.rows)
                outside=(f' 편집하던 날짜({editing_day})의 배차 준비 필터에서 제외했습니다. 새 준비일이나 필터 해제/통합 검색으로 확인하세요.'
                    if self.mode=='day' and self.preparation_only.isChecked() else
                    f' 편집하던 날짜({editing_day}) 밖으로 이동했습니다. 바뀐 준비일이나 통합 검색에서 확인하세요.')
                self.notice.setText('배차 요청 예정 시각을 저장했습니다. 출고·체크리스트 상태는 바꾸지 않았습니다.'+
                    ('' if visible else outside))
        finally:self.dispatch_editor.deleteLater();self.dispatch_editor=None

    def edit_record(self):
        if self.selected_id:
            try:
                self.open_editor(self.store.get(self.selected_id))
            except ShippingError as exc:
                self.notice.setText(str(exc))

    def navigate_work(self,identifier,action):
        # A stale row or another active editor must never redirect edits to a different shipment.
        if self.current is None or self.current.id!=identifier:return
        if self.editor is not None:
            if self.editor.record.id==identifier and action.target=='edit':self.focus_editor_field(action.field)
            return
        if self.browsing_blocked():return
        if action.target=='edit':
            try:record=self.store.get(identifier)
            except ShippingError as exc:self.notice.setText(str(exc));return
            self.open_editor(record,focus_field=action.field)
        elif action.target=='dispatch':self.detail.show_section('dispatch')
        elif action.target=='delivery':
            self.detail.ensureWidgetVisible(self.detail.delivery_button,0,20);self.detail.delivery_button.setFocus()
        elif action.target=='proof':self.detail.show_section('proof')
        elif action.target=='task':
            row=self.detail.task_rows.get(action.field)
            if row is not None:
                self.detail.ensureWidgetVisible(row,0,20);self.detail.task_toggles[action.field].setFocus()

    def focus_editor_field(self,field):
        editor=self.editor
        if editor is None:return
        editor.tabs.setCurrentIndex(0)
        target=editor.inputs.get(field)
        if target is None:
            date_controls={'loading_date':(editor.loading,'day'),'loading_time':(editor.loading,'time'),
                'unloading_date':(editor.unloading,'day'),'unloading_time':(editor.unloading,'time'),
                'visit_date':(editor.visit_date,'day'),'visit_start':(editor.visit_start,'time')}
            if field in date_controls:
                control,part=date_controls[field]
                target=(control.known if not control.known.isChecked() else control.day) if part=='day' else (
                    control.known if not control.known.isChecked() else control.time_known if hasattr(control,'time_known') and not control.time_known.isChecked() else control.time)
        if target is not None:
            editor.editor_layout.scroll.ensureWidgetVisible(target,0,24);target.setFocus(Qt.FocusReason.OtherFocusReason)

    def open_editor(self, record, *, focus_field=None):
        if self.editor is not None: return
        self.editor = ShipmentEditor(self.store, record, self)
        if focus_field:QTimer.singleShot(0,self.editor,lambda:self.focus_editor_field(focus_field))
        try:
            if self.editor.exec() == QDialog.DialogCode.Accepted:
                self.selected_id = self.editor.saved.id
                self.refresh()
                visible = any(row['id'] == self.editor.saved.id for row in self.rows)
                self.notice.setText('출고 내용을 저장했습니다.' if visible else '저장했습니다. 현재 날짜·검색·일력 필터 조건 밖의 건입니다. 필터 해제나 전체 기간 검색에서 확인할 수 있습니다.')
        finally:
            self.editor.deleteLater()
            self.editor = None

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, '출고 데이터 백업 — 새 파일 이름', 'UniOCR-출고-백업-' + date.today().isoformat() + '.sqlite3', '출고 데이터 (*.sqlite3)')
        if not path: return
        try:
            self.store.backup(path)
            self.notice.setText('백업을 저장했습니다. 백업에는 거래처·메모 등 업무 정보가 포함되므로 로컬의 안전한 위치에 보관하세요.')
        except ShippingError as exc:
            QMessageBox.warning(self, '백업하지 못함', str(exc))

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, '복원할 출고 백업 선택', '', '출고 데이터 (*.sqlite3)')
        if not path: return
        if QMessageBox.question(self, '출고 백업 복원',
            '현재 출고 목록을 선택한 백업 시점으로 되돌립니다. 현재 내용은 복원 직전 백업으로 별도 보관합니다. 진행할까요?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            recovery = self.store.restore(path)
            self.selected_id = None
            self.refresh()
            self.notice.setText('복원했습니다. 복원 전 데이터 보관: ' + str(recovery))
        except ShippingError as exc:
            QMessageBox.warning(self, '복원하지 못함', str(exc))
