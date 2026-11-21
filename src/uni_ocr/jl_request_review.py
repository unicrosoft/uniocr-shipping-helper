"""Request review UI extension; original OCR and shipment editors are not modified."""
from copy import deepcopy
from dataclasses import asdict
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QPushButton, QPlainTextEdit, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox)
import _uni_data_library
from uni_data import jl_review as review, jl_fares as fares
from jl_dispatch import text, amount, Draft, decode
from shipping_store import ShippingError
import jl_storage as storage


def label(value):
    control = QLabel(value)
    control.setTextFormat(Qt.TextFormat.PlainText)
    control.setWordWrap(True)
    return control


class FareHistoryDialog(QDialog):
    def __init__(self, store, record, draft, parent=None):
        super().__init__(parent)
        self.setWindowTitle('과거 배차 확정 운임 · 참고 후보')
        self.resize(900, 650)
        self.store, self.record, self.draft = store, record, draft
        self.selected = None
        self.rows = fares.candidates(store, record, draft)
        layout = QVBoxLayout(self)
        layout.addWidget(label('거래처·하차지·요청 차종 일치 우선 / 없으면 두 조건 일치 후보. 선택은 비교만 하며 금액·결제 조건·수기 문구를 바꾸지 않습니다.'))
        self.table = QTableWidget(len(self.rows), 4)
        self.table.setHorizontalHeaderLabels(['저장된 확정 금액', '금액 기록일', '원래 출고', '비교 기준'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for row, entry in enumerate(self.rows):
            values = (f'{entry["fare"]:,}원', entry['fare_at'] or '금액 기록일 미확인',
                      entry['label'], {'exact': '핵심 3조건 일치', 'similar': '두 조건 일치 · 차이 확인', 'unknown': '당시 조건 미확인'}[entry['kind']])
            for col, value in enumerate(values):
                item = QTableWidgetItem(value); item.setToolTip(value)
                self.table.setItem(row, col, item)
        self.table.clearSelection(); self.table.setCurrentCell(-1, -1)
        self.table.itemSelectionChanged.connect(self.compare)
        layout.addWidget(self.table, 1)
        self.details = QPlainTextEdit(); self.details.setReadOnly(True)
        self.details.setPlainText('참고 운임 없음' if not self.rows else '기록을 선택하면 당시 조건과 현재 입력을 비교할 수 있습니다.')
        layout.addWidget(self.details, 1)
        actions = QHBoxLayout()
        self.source_button = QPushButton('원래 출고 기록 보기'); self.source_button.setEnabled(False)
        self.source_button.clicked.connect(self.show_source); actions.addWidget(self.source_button)
        actions.addStretch()
        self.use_button = QPushButton('선택 금액을 참고 입력으로 사용'); self.use_button.setEnabled(False)
        self.use_button.clicked.connect(self.use); actions.addWidget(self.use_button)
        close = QPushButton('닫기'); close.clicked.connect(self.reject); actions.addWidget(close)
        layout.addLayout(actions)

        from auxiliary_design import common_owner,apply
        if common_owner(parent)is not None:apply(self)

    def picked(self):
        row = self.table.currentRow()
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def compare(self):
        entry = self.picked()
        self.use_button.setEnabled(entry is not None); self.source_button.setEnabled(entry is not None)
        if entry is None:
            return
        old = entry['condition'] or {}
        current = {**asdict(self.record), **asdict(self.draft), 'payment': self.draft.payment}
        lines = [entry['source'] + f' / {entry["fare"]:,}원', '조건 근거: ' + entry['basis'],
                 '금액 기록일: ' + (entry['fare_at'] or '미확인'),
                 '확정일(직접 입력): ' + (entry['confirmed_at'] or '미입력'),
                 '확정 정보 최종 저장: ' + entry['last_saved_at']]
        for key, caption in (('customer', '거래처'), ('loading_place', '상차지'), ('unloading_place', '하차지'),
                             ('vehicle', '요청 차종'), ('loading_date', '상차 예정일'), ('unloading_date', '하차 예정일'),
                             ('payment', '결제 조건(현재 요청 / 과거 확정)'), ('transport', '운송 구분')):
            now, prior = current.get(key) or '미정', old.get(key)
            status = '당시 미확인' if not prior else '일치' if fares.normalize(now) == fares.normalize(prior) else '다름'
            lines.append(f'{caption} [{status}]\n  현재: {now}\n  과거: {prior or "미확인"}')
        lines += ['과거 확정 차량 정보: ' + entry['confirmed_vehicle'],
                  '과거 요청문 결제 조건: ' + (old.get('request_payment') or '미확인'),
                  '과거 확정 결제 조건: ' + (old.get('confirmed_payment') or '미확인'),
                  '당시 상하차·특이사항 원문(방식이 없으면 미확인):\n' +
                  (old.get('request_special') or old.get('special') or '미확인'),
                  '상하차 일정은 예정일이며 실제 운송·지급 완료를 뜻하지 않습니다.']
        self.details.setPlainText('\n\n'.join(lines))

    def show_source(self):
        entry = self.picked()
        if entry is None:
            return
        dialog = QDialog(self); dialog.setWindowTitle('원래 출고 · 운임 근거'); dialog.resize(780, 520)
        layout = QVBoxLayout(dialog); view = QPlainTextEdit(); view.setReadOnly(True)
        record = self.store.get(entry['id'])
        lines = [entry['label'], f'저장된 확정 운임: {entry["fare"]:,}원', self.details.toPlainText(),
                 '\n현재 원래 출고의 특이사항(과거 조건과 구분):\n' + record.special,
                 '\n품목:\n' + review.format_items(record, notes=True)]
        lines += [h['at'] + ' · ' + h['action'] for h in self.store.history(entry['id'])]
        view.setPlainText('\n'.join(lines)); layout.addWidget(view)
        close = QPushButton('닫기'); close.clicked.connect(dialog.accept); layout.addWidget(close)
        dialog.exec()

    def use(self):
        entry = self.picked()
        if entry is None:
            return
        fresh = next((r for r in fares.candidates(self.store, self.record, self.draft) if r['id'] == entry['id']), None)
        if fresh != entry:
            QMessageBox.information(self, '운임 기록 변경', '비교 중 원래 기록이 변경되었습니다. 다시 조회해 주세요.'); return
        self.selected = deepcopy(entry); self.accept()


def reviewed_dialog(base):
    class RequestDialog(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.review_state, self.review_revision = review.read(self.store, self.record.id)
            self.mode = 'generated'
            self.generated_body = self.body.toPlainText()
            manual = self.review_state['manual']
            self.manual_body = manual['body'] if manual else None
            self.manual_clean = self.manual_body
            self.fare_source = deepcopy(self.review_state['fare_source'])
            self.generated_inputs = asdict(self.value())
            self.manual_inputs = deepcopy(manual)
            self.generated_profile = (self.company.currentData(), self.method.currentData())
            profile = self.review_state['manual_profile']
            self.manual_profile = (profile['shipping_company'], profile['dispatch_method']) if profile else self.generated_profile
            self.generated_source = deepcopy(self.fare_source)
            self.manual_source = deepcopy(self.review_state['manual_fare_source'])
            self.manual_clean_source = deepcopy(self.manual_source)
            self.manual_clean_profile = self.manual_profile
            self.manual_clean_inputs = deepcopy(manual)
            self._switching = False
            right = self.preview_pane.layout()
            right.itemAt(0).widget().setText('선택한 버전의 요청문을 확인합니다. 생성 초안 갱신은 수기 문구를 바꾸지 않습니다. 수기 문구의 필수 정보는 복사 전에 직접 대조할 수 있습니다.')
            self.version = QComboBox(); self.version.addItem('생성 초안', 'generated'); self.version.addItem('수기 수정본', 'manual')
            self.version.setAccessibleName('복사할 요청문 버전'); right.insertWidget(0, self.version)
            self.review_label = label(''); right.insertWidget(1, self.review_label)
            self.recheck_button = QPushButton('현재 수기 문구 재확인'); self.recheck_button.clicked.connect(self.reconfirm)
            right.insertWidget(2, self.recheck_button)
            self.body.setReadOnly(True)
            self.version.currentIndexChanged.connect(self.switch_version)
            self.body.textChanged.connect(self.body_changed)
            self.generate_button.setText('생성 초안만 갱신')
            from PySide6.QtWidgets import QCheckBox
            form = self.input_pane.widget().layout()
            self.spec = QCheckBox('품목 규격 포함'); self.spec.setChecked(self.review_state['include_spec'])
            self.notes = QCheckBox('품목별 비고 포함'); self.notes.setChecked(self.review_state['include_note'])
            form.addRow('품목 표시', self.spec); form.addRow(self.notes)
            self.items_button = QPushButton('품목표의 규격·수량·비고를 물품에 반영')
            self.items_button.clicked.connect(self.use_items); form.addRow(self.items_button)
            self.history_button = QPushButton('과거 배차 운임 비교')
            self.history_button.clicked.connect(self.choose_fare); form.insertRow(form.rowCount()-3, self.history_button)
            self.inputs['reference_fare'].textEdited.connect(self.direct_fare)
            self.item_table = QTableWidget(len(self.record.items), 4)
            self.item_table.setHorizontalHeaderLabels(['품목', '규격', '수량·단위', '품목별 비고'])
            self.item_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            self.item_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            self.item_table.setMaximumHeight(150)
            for row, item in enumerate(self.record.items):
                for col, value in enumerate((item.name, item.specification, item.quantity+' '+item.unit, item.note)):
                    cell = QTableWidgetItem(value); cell.setToolTip(value); self.item_table.setItem(row, col, cell)
            form.addRow('출고 품목', self.item_table)
            self.fare_label = label(''); form.addRow('운임 출처', self.fare_label)
            self.confirmed_label = label(''); form.addRow('이번 확정 운임', self.confirmed_label)
            self.manual_save_button = QPushButton('수기 수정본 저장'); self.manual_save_button.clicked.connect(self.save_manual)
            self.outer.itemAt(self.outer.count()-1).layout().insertWidget(1, self.manual_save_button)
            self.compact_page = 'review'
            self.compact_button = QPushButton('입력 보기'); self.compact_button.clicked.connect(self.toggle_compact)
            self.outer.insertWidget(1, self.compact_button)
            for control in self.inputs.values():
                control.textChanged.connect(self.refresh_review)
            self.special.textChanged.connect(self.refresh_review)
            self.saved_generated = self.generated_state()
            self.refresh_review()
            self.reflow()
            from auxiliary_design import common_owner,request
            if common_owner(self.parentWidget())is not None:request(self)

        def toggle_compact(self):
            if self.pending: return
            self.compact_page = 'input' if self.compact_page == 'review' else 'review'
            self.reflow()

        def reflow(self):
            if not hasattr(self, 'compact_button'):
                return super().reflow()
            compact = self.width() < 880
            self.compact_button.setVisible(compact)
            self.compact_button.setText('요청문 검수 보기' if self.compact_page == 'input' else '입력 보기')
            self.splitter.setOrientation(Qt.Orientation.Horizontal)
            self.input_pane.setVisible(not compact or self.compact_page == 'input')
            self.preview_pane.setVisible(not compact or self.compact_page == 'review')
            if not compact: self.splitter.setSizes([500,500])

        def generated_state(self):
            data = asdict(self.value()) if getattr(self, 'mode', 'generated') == 'generated' else deepcopy(self.generated_inputs)
            data['body'] = getattr(self, 'generated_body', self.body.toPlainText())
            profile = (self.company.currentData(), self.method.currentData()) if self.mode == 'generated' else self.generated_profile
            return (data, *profile)

        def body_changed(self):
            if self._switching:
                return
            if self.mode == 'manual': self.manual_body = self.body.toPlainText()
            else: self.generated_body = self.body.toPlainText()
            self.refresh_review()

        def switch_version(self):
            old_mode = self.mode
            data = asdict(self.value())
            profile = (self.company.currentData(), self.method.currentData())
            if old_mode == 'generated':
                self.generated_inputs, self.generated_profile, self.generated_source = data, profile, deepcopy(self.fare_source)
            else:
                self.manual_inputs, self.manual_profile, self.manual_source = data, profile, deepcopy(self.fare_source)
            self.mode = self.version.currentData()
            if self.mode == 'manual' and self.manual_body is None:
                self.manual_body = self.generated_body; self.manual_clean = self.manual_body
                self.manual_inputs = deepcopy(self.generated_inputs); self.manual_inputs['body'] = self.manual_body
                self.manual_clean_inputs = deepcopy(self.manual_inputs)
                self.manual_source = deepcopy(self.generated_source)
                self.manual_profile = self.generated_profile
                self.manual_clean_profile = self.manual_profile
                self.manual_clean_source = deepcopy(self.manual_source)
            self._switching = True
            chosen = self.manual_inputs if self.mode == 'manual' else self.generated_inputs
            chosen_profile = self.manual_profile if self.mode == 'manual' else self.generated_profile
            for key, edit in self.inputs.items(): edit.setText(chosen[key])
            self.special.setPlainText(chosen['special']); self.include.setChecked(chosen['include_company'])
            self.date_check.setChecked(chosen['date_confirmed'] and chosen['date_basis'] == self.basis)
            self.company.setCurrentIndex(self.company.findData(chosen_profile[0])); self.method.setCurrentIndex(self.method.findData(chosen_profile[1]))
            self.fare_source = deepcopy(self.manual_source if self.mode == 'manual' else self.generated_source)
            self.body.setPlainText(self.manual_body if self.mode == 'manual' else self.generated_body)
            self.body.setReadOnly(self.mode != 'manual'); self._switching = False
            self.refresh_review()

        def refresh_review(self):
            if not hasattr(self, 'review_state') or getattr(self, '_switching', False):
                return
            current = self.store.get(self.record.id)
            delta = review.changes(self.review_state['review_basis'], review.basis(current, self.value()))
            if self.mode == 'manual':
                errors, warnings = review.body_report(self.value())
                if self.review_state['review_body'] != self.body.toPlainText():
                    warnings.append('수기 문구 변경 · 현재 본문 재확인 필요')
                message = errors + (['출고 정보 변경 · 재확인 필요'] + delta if delta else []) + warnings
                if not message: message = ['확인한 수기 문구 · 생성 초안과 별도 보관']
            else:
                message = ['복사 대상: 생성 초안 · 수기 수정본은 별도 유지']
            self.review_label.setText('\n'.join(message[:5]) + ('\n외 항목은 복사 전 대조에서 확인' if len(message)>5 else ''))
            self.review_label.setToolTip('\n'.join(message))
            self.inputs['goods'].setToolTip(self.inputs['goods'].text())
            self.recheck_button.setEnabled(self.mode == 'manual' and not self.pending)
            self.manual_save_button.setEnabled(self.mode == 'manual' and not self.pending)
            if self.fare_source and self.fare_source.get('kind') == 'history':
                self.fare_label.setText(self.fare_source['label'] + ' / ' + (self.fare_source['fare_at'] or '금액 기록일 미확인') + '\n과거 확정 금액을 참고 입력으로 선택 · 이번 약정 운임 아님')
            else:
                self.fare_label.setText('사용자 직접 입력' if self.fare_source else '기존 초안 · 최초 출처 미기록 / 이력은 직접 비교')
            confirmation, _ = storage.read(self.store, self.record.id, confirmation=True)
            self.confirmed_label.setText((confirmation.confirmed_fare+' / '+confirmation.payment) if confirmation else '미정 · 확정 기록 없음')

        def generate(self):
            if not hasattr(self, 'review_state'):
                return super().generate()
            self.generated_body = text(self.value(), self.company.currentData(), companies=self.store.company_choices(self.working_record()))
            self.generated = self.generated_body
            self.generated_inputs = asdict(self.value()); self.generated_inputs['body'] = self.generated_body
            self.generated_profile = (self.company.currentData(), self.method.currentData())
            self.generated_source = deepcopy(self.fare_source)
            if self.mode == 'generated':
                self._switching = True; self.body.setPlainText(self.generated_body); self._switching = False
            self.error.setText('생성 초안만 갱신했습니다. 수기 문구·저장본·확인 기준은 유지합니다.')

        def use_items(self):
            value = review.format_items(self.record, specification=self.spec.isChecked(), notes=self.notes.isChecked())
            if self.inputs['goods'].text() and self.inputs['goods'].text() != value and QMessageBox.question(self, '물품 입력 반영', '현재 물품 입력을 출고의 품목표로 바꿀까요? 수기 문구와 원문은 유지됩니다.', QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            self.inputs['goods'].setText(value)

        def choose_fare(self):
            dialog = FareHistoryDialog(self.store, self.record, self.value(), self)
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.selected is None:
                return
            entry = dialog.selected
            if self.inputs['reference_fare'].text() and amount(self.inputs['reference_fare'].text()) != entry['fare']:
                if QMessageBox.question(self, '참고 운임 변경', f'선택한 과거 금액 {entry["fare"]:,}원을 참고 입력으로 사용할까요? 결제 조건·확정 운임·본문은 유지합니다.', QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
            self.fare_source = {**entry, 'match_kind': entry['kind'], 'kind': 'history'}
            self.inputs['reference_fare'].setText(f'{entry["fare"]:,}원')
            self.error.setText('선택 금액만 참고 입력에 반영했습니다. 본문 갱신·수기 수정·배차 접수는 실행하지 않았습니다.')
            self.refresh_review()

        def direct_fare(self):
            self.fare_source = {'kind': 'manual'} if self.inputs['reference_fare'].text() else None
            self.refresh_review()

        def save(self):
            if not hasattr(self, 'review_state'):
                return super().save()
            data, company, method = self.generated_state()
            draft = decode(Draft, data)
            working = deepcopy(self.record); working.shipping_company, working.dispatch_method = company, method
            source = self.fare_source if self.mode == 'generated' else self.generated_source
            try:
                with self.store._transaction():
                    record, revision = storage.save_draft(self.store, working, draft, self.revision)
                    review_revision = review.save(self.store, record, draft, self.review_revision,
                        source=source, include_spec=self.spec.isChecked(), include_note=self.notes.isChecked())
                self.record, self.revision, self.review_revision = record, revision, review_revision
                self.saved_generated = self.generated_state(); self.saved = self.record
                self.review_state, _ = review.read(self.store, self.record.id)
                if self.on_saved: self.on_saved(self.record.id)
                self.error.setText('생성 초안만 저장했습니다. 수기 수정본과 배차 접수는 유지합니다.')
            except ShippingError as exc: self.error.setText(str(exc))

        def save_manual(self):
            try:
                self.review_revision = review.save(self.store, self.working_record(), self.value(), self.review_revision,
                    manual=True, source=self.fare_source, include_spec=self.spec.isChecked(), include_note=self.notes.isChecked())
                self.manual_clean = self.manual_body
                self.manual_clean_inputs = asdict(self.value())
                self.manual_clean_source = deepcopy(self.fare_source)
                self.manual_clean_profile = (self.company.currentData(), self.method.currentData())
                self.review_state, _ = review.read(self.store, self.record.id)
                self.error.setText('수기 수정본만 저장했습니다. 변경 경고와 배차 접수는 유지합니다.')
                self.refresh_review()
            except ShippingError as exc: self.error.setText(str(exc))

        def reconfirm(self):
            if self.mode != 'manual': return
            if QMessageBox.question(self, '수기 문구 재확인', '현재 출고 정보와 수기 문구의 주소·일시·차량·품목·수량·배송 조건을 직접 대조했나요? 문구 수정·복사·배차 접수는 하지 않습니다.', QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            try:
                self.review_revision = review.save(self.store, self.working_record(), self.value(), self.review_revision,
                    confirm=True, source=self.fare_source, include_spec=self.spec.isChecked(), include_note=self.notes.isChecked())
                self.review_state, _ = review.read(self.store, self.record.id); self.refresh_review()
            except ShippingError as exc: self.error.setText(str(exc))

        def reject(self):
            if not hasattr(self, 'review_state'): return super().reject()
            if self.pending: return
            manual_inputs = asdict(self.value()) if self.mode == 'manual' else self.manual_inputs
            manual_source = self.fare_source if self.mode == 'manual' else self.manual_source
            manual_profile = (self.company.currentData(), self.method.currentData()) if self.mode == 'manual' else self.manual_profile
            manual_dirty = self.manual_body != self.manual_clean or manual_inputs != self.manual_clean_inputs or manual_source != self.manual_clean_source or manual_profile != self.manual_clean_profile
            generated_source = self.fare_source if self.mode == 'generated' else self.generated_source
            preferences_dirty = (self.spec.isChecked(),self.notes.isChecked()) != (self.review_state['include_spec'],self.review_state['include_note'])
            if self.generated_state() != self.saved_generated or manual_dirty or generated_source != self.review_state['fare_source'] or preferences_dirty:
                if QMessageBox.question(self, '입력 내용 보관', '생성 초안 입력 또는 수기 문구에 미저장 변경이 있습니다. 버리고 닫을까요?', QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Discard:
                    return
            QDialog.reject(self)

        def copy(self):
            if self.pending: return
            record, draft, mode = self.working_record(), self.value(), self.mode
            try:
                verified = None
                if mode == 'manual':
                    warnings, verified = review.preflight(self.store, record, draft, self.revision, self.review_revision)
                    if warnings and QMessageBox.question(self, '수기 요청문 대조', '\n'.join(warnings) + '\n\n현재 정보와 선택한 문구를 직접 대조했으며 이 문구를 복사할까요?', QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                        return
                else: storage.preflight(self.store, record, draft, self.revision)
            except ShippingError as exc:
                self.error.setText(str(exc)); QMessageBox.information(self, '배차 요청문 확인', str(exc)); return
            source = deepcopy(self.fare_source)
            self.pending = True; self.input_pane.setEnabled(False); self.preview_pane.setEnabled(False)
            for button in (self.save_button, self.manual_save_button, self.copy_button): button.setEnabled(False)
            def result(success):
                self.pending = False; self.input_pane.setEnabled(True); self.preview_pane.setEnabled(True)
                for button in (self.save_button, self.copy_button): button.setEnabled(True)
                if not success:
                    self.error.setText('클립보드 복사에 실패했습니다. 문구와 저장본을 유지하며 배차 접수는 완료하지 않았습니다.'); self.refresh_review(); return
                try:
                    with self.store._transaction():
                        if mode == 'manual':
                            current, rr = review.copied(self.store, record, draft, self.revision, self.review_revision, verified=verified, source=source,
                                include_spec=self.spec.isChecked(), include_note=self.notes.isChecked())
                            revision = self.revision
                        else:
                            current, revision = storage.copied(self.store, record, draft, self.revision)
                            rr = review.save(self.store, current, draft, self.review_revision, source=source,
                                include_spec=self.spec.isChecked(), include_note=self.notes.isChecked())
                    self.record, self.revision, self.review_revision = current, revision, rr
                    if mode == 'manual':
                        self.manual_clean = self.manual_body; self.manual_clean_inputs = asdict(self.value())
                        self.manual_clean_source = deepcopy(self.fare_source)
                        self.manual_clean_profile = (self.company.currentData(), self.method.currentData())
                    else: self.saved_generated = self.generated_state()
                    self.review_state, _ = review.read(self.store, current.id); self.saved = current
                    if self.on_saved: self.on_saved(current.id)
                    self.error.setText('배차 요청문이 복사되었습니다. 배차 접수 완료 · 실제 전송·기사 배정은 별도입니다.')
                except ShippingError as exc:
                    self.error.setText('요청문은 복사됐지만 배차 접수 저장에 실패했습니다.\n' + str(exc))
                self.refresh_review()
            from jl_ui import CopyReceipt
            if isinstance(self.receipt, CopyReceipt): self.receipt.configure(draft.body, result)
            else: self.receipt = self.copy_factory(self.copy_owner if self.copy_owner is not None else (self.window().parentWidget().window() if self.parentWidget() else None), draft.body, result, self)
            self.receipt.start()
    return RequestDialog
