"""Read-only links between structured fields and immutable OCR source positions."""
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QPen, QColor, QBrush
from PySide6.QtWidgets import QWidget, QGridLayout, QPushButton, QComboBox,QSizePolicy
from core import needs_review
from shipping_ui import FIELD_LABELS
from visit_shipping import is_visit

ITEM_KEYS = {'item_name': 0, 'item_quantity': 1, 'item_unit': 2}
ORIGINAL_VALUE = Qt.ItemDataRole.UserRole+41
CAPTIONS = {**FIELD_LABELS, 'item_name': '품목명', 'item_quantity': '수량', 'item_unit': '단위', 'items': '품목·수량'}


class ReviewAssistance(QObject):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.current_key = None
        self.following_source = False
        self.markers = []
        self.connections = {}
        self.controls = dict(dialog.inputs)
        self.controls.update({k: getattr(dialog, name) for k, name in (
            ('request_date', 'request_date'), ('loading_date', 'loading'), ('loading_time', 'loading'),
            ('unloading_date', 'unloading'), ('unloading_time', 'unloading'),
            ('visit_date', 'visit_date'), ('visit_start', 'visit_start'), ('visit_end', 'visit_end'),
            ('transport', 'transport'), ('shipment_type', 'shipment_type'), ('shipping_company', 'shipping_company'),
            ('special', 'special'))})
        for row in range(dialog.items.rowCount()):
            for column in range(5):
                cell=dialog.items.item(row,column);cell.setData(ORIGINAL_VALUE,cell.text())
        self.bar = QWidget()
        layout = QGridLayout(self.bar);layout.setContentsMargins(0, 0, 0, 0)
        self.previous = QPushButton('이전')
        self.next = QPushButton('다음')
        self.previous.setToolTip('이전 확인 항목 · Shift+F6');self.next.setToolTip('다음 확인 항목 · F6')
        self.previous.setAccessibleName('이전 확인 항목 Shift+F6');self.next.setAccessibleName('다음 확인 항목 F6')
        self.issues = QComboBox();self.issues.setMinimumWidth(0)
        self.issues.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.issues.setAccessibleName('OCR 확인 필요 항목')
        self.previous.clicked.connect(lambda: self.navigate(-1))
        self.next.clicked.connect(lambda: self.navigate(1))
        self.issues.activated.connect(self.jump_issue)
        layout.addWidget(self.previous, 0, 0);layout.addWidget(self.issues, 0, 1);layout.addWidget(self.next, 0, 2)
        layout.setColumnStretch(1,1)
        from request_review import OriginalText
        self.comparison = OriginalText(dialog.evidence.copy_text,copy_caption='비교 표시 복사')
        self.comparison.setFixedHeight(62)
        self.comparison.setAccessibleName('현재 입력과 OCR 원문 비교')
        dialog.review_form.layout().insertWidget(1, self.bar)
        self.related = QComboBox();self.related.setMinimumWidth(0)
        self.related.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.related.setAccessibleName('선택 원문과 연결된 항목')
        self.jump = QPushButton('항목으로')
        self.jump.setAccessibleName('관련 항목으로 이동 Alt+Enter');self.jump.setToolTip('원문과 연결된 항목으로 이동 · Alt+Enter')
        self.jump.clicked.connect(self.jump_related)
        self.related.activated.connect(lambda _: self.jump_related())
        row = QGridLayout()
        # Install ownership before adding controls (same invariant as the source toolbar).
        dialog.evidence.layout().addLayout(row)
        row.addWidget(self.related, 0, 0);row.addWidget(self.jump, 0, 1)
        dialog.evidence.layout().addWidget(self.comparison)
        dialog.assistance.bind('F6', lambda: self.navigate(1))
        dialog.assistance.bind('Shift+F6', lambda: self.navigate(-1))
        dialog.assistance.bind('Alt+Return', self.jump_related, dialog.evidence)
        for key, control in self.controls.items():
            self.connections[control] = key
            control.installEventFilter(self)
            for child in control.findChildren(QWidget):
                if child.focusPolicy() != Qt.FocusPolicy.NoFocus:
                    self.connections.setdefault(child, key)
                    child.installEventFilter(self)
        for name, day_key, time_key in (('loading', 'loading_date', 'loading_time'), ('unloading', 'unloading_date', 'unloading_time')):
            optional = getattr(dialog, name)
            for control, key in ((optional.known, day_key), (optional.day, day_key), (optional.time_known, time_key), (optional.time, time_key)):
                self.connections[control] = key
                for child in control.findChildren(QWidget):self.connections[child] = key
        for edit in dialog.inputs.values():
            edit.textChanged.connect(self.refresh)
        for key in ('request_date', 'loading', 'unloading', 'visit_date'):
            optional = getattr(dialog, key)
            optional.known.toggled.connect(self.refresh);optional.day.dateChanged.connect(self.refresh)
            if optional.time_known is not None:
                optional.time_known.toggled.connect(self.refresh);optional.time.timeChanged.connect(self.refresh)
        for key in ('visit_start', 'visit_end'):
            optional = getattr(dialog, key)
            optional.known.toggled.connect(self.refresh);optional.time.timeChanged.connect(self.refresh)
        dialog.transport.currentIndexChanged.connect(self.refresh)
        dialog.shipment_type.currentIndexChanged.connect(self.refresh)
        dialog.shipping_company.currentIndexChanged.connect(self.refresh)
        dialog.special.textChanged.connect(self.refresh)
        dialog.items.itemChanged.connect(self.refresh)
        dialog.items.model().rowsRemoved.connect(self.refresh)
        dialog.items.currentCellChanged.connect(self.item_focus)
        dialog.autofill_button.clicked.connect(self.refresh)
        dialog.evidence.view.selection_changed.connect(self.source_selected)
        dialog.evidence.page_loaded.connect(self.page_loaded)
        self.refresh();self.source_selected(0)

    def classification_candidates(self):
        return self.dialog.classification.candidates

    def source_fields(self):
        keys = dict.fromkeys(self.classification_candidates())
        for clock,day in (('loading_time','loading_date'),('unloading_time','unloading_date')):
            if getattr(self.dialog.classification.record,clock) and day in keys:keys[clock]=None
        for assignment in self.dialog.assignments:
            for key in assignment.get('fields', ()):
                keys[key] = None
            if assignment.get('field'):keys[assignment['field']] = None
        return keys

    def candidates(self, key):
        from uni_data.classification_contracts import Candidate
        values = list(self.classification_candidates().get(key, ()))
        day={'loading_time':'loading_date','unloading_time':'unloading_date'}.get(key)
        if not values and day and getattr(self.dialog.classification.record,key):values=list(self.classification_candidates().get(day,()))
        for entry in self.dialog.assignments:
            if entry.get('method') == 'reclassification' and key in entry.get('fields', ()):
                values = [Candidate(**v) for v in entry.get('evidence', {}).get('candidates', {}).get(key, ())]
            elif key not in ITEM_KEYS and entry.get('field') == key:
                # Manual source designation supersedes this field's initial location only.
                values = [Candidate(key, entry['text'], entry['source_id'], entry['page'], entry.get('line', 0),
                    tuple(entry['word_indices']), entry['text'])] if entry.get('version') == 'used' and entry.get('word_indices') is not None else []
        valid = []
        for candidate in values:
            page = next((p for s, p in self.dialog.evidence.page_refs
                         if s.id == candidate.source_id and p.index == candidate.page), None)
            if page is not None and candidate.words and all(type(i) is int and 0 <= i < len(page.words) for i in candidate.words):
                valid.append(candidate)
        return valid

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.FocusIn and watched in self.connections:
            self.show_source(self.connections[watched])
        return False

    def item_focus(self, row, column, *_):
        if self.following_source or not self.complete_items():return
        key = next((k for k, c in ITEM_KEYS.items() if c == column), 'items')
        self.show_source(key)

    def applicable(self, key):
        visit = is_visit(self.dialog.value())
        if key.startswith('visit_'):return visit
        if key in ('loading_date', 'loading_time', 'unloading_date', 'unloading_time', 'loading_place', 'unloading_place', 'arrival_request'):
            return not visit
        return True

    def refresh(self, *_):
        if not self.complete_items():return
        d = self.dialog;record = d.value()
        required = ('visit_date', 'visit_start') if is_visit(record) else ('loading_date', 'loading_time', 'unloading_date', 'arrival_request')
        reasons = {};item_reasons=[]
        if not record.version and not record.shipping_company:reasons['shipping_company'] = '직접 선택 필요'
        for key in required:
            if not getattr(record, key):reasons[key] = '미확인'
        for key, trace in d.review_date_provenance.items():
            if key in self.controls and self.applicable(key) and trace.get('kind') == 'needs_review' and trace.get('reason') != 'missing':
                reasons[key] = '날짜 근거 확인 필요'
        for warning in d.classification.warnings:
            key = warning.partition(':')[0]
            if key not in self.controls and key != 'items':continue
            if not self.applicable(key):continue
            value = getattr(record, key, '')
            candidates = self.candidates(key)
            if not value or (key == 'transport' and value == 'unknown') or len({c.value for c in candidates}) > 1:
                reasons.setdefault(key, '분류 확인 필요')
        for key in self.source_fields():
            if key not in self.controls and key not in ITEM_KEYS:continue
            if not self.applicable(key):continue
            if key in ITEM_KEYS:
                for row in range(d.items.rowCount()):
                    candidates=self.item_candidates(key,row)
                    if any(needs_review(p.words[i]) for c in candidates for s,p in d.evidence.page_refs
                           if s.id==c.source_id and p.index==c.page for i in c.words):item_reasons.append((key,row))
                continue
            candidates = self.candidates(key)
            low = any(needs_review(p.words[i]) for c in candidates
                      for s, p in d.evidence.page_refs if s.id == c.source_id and p.index == c.page for i in c.words)
            if low:reasons[key] = 'OCR 신뢰도 확인'
        old = self.issues.currentData()
        old_row=self.issues.currentData(Qt.ItemDataRole.UserRole+1)
        self.issues.blockSignals(True);self.issues.clear()
        total=len(reasons)+len(item_reasons)
        for key, reason in reasons.items():self.issues.addItem(f'확인 {total} · '+CAPTIONS.get(key, key) + ' · ' + reason, key)
        for key,row in item_reasons:
            self.issues.addItem(f'확인 {total} · {row+1}행 '+CAPTIONS[key]+' · OCR 신뢰도 확인',key)
            self.issues.setItemData(self.issues.count()-1,row,Qt.ItemDataRole.UserRole+1)
        index = next((i for i in range(self.issues.count()) if self.issues.itemData(i)==old and
                      self.issues.itemData(i,Qt.ItemDataRole.UserRole+1)==old_row),-1)
        if index >= 0:self.issues.setCurrentIndex(index)
        self.issues.blockSignals(False)
        self.previous.setEnabled(bool(total));self.next.setEnabled(bool(total))
        self.issues.setToolTip(f'확인 대상 {total}항목 · F6 / Shift+F6로 이동 · 이동만으로 확정하거나 저장하지 않습니다.')
        if self.current_key:self.compare(self.current_key)

    def complete_items(self):
        table = self.dialog.items
        return all(table.item(row, column) is not None for row in range(table.rowCount()) for column in range(5))

    def navigate(self, direction):
        count = self.issues.count()
        if not count:return
        index = next((i for i in range(count) if self.issues.itemData(i)==self.current_key and
                      (self.current_key not in ITEM_KEYS or self.issues.itemData(i,Qt.ItemDataRole.UserRole+1)==self.dialog.items.currentRow())),-1)
        index = ((index + direction) % count) if index >= 0 else (0 if direction > 0 else count - 1)
        self.issues.setCurrentIndex(index);self.jump_issue(index)

    def jump_issue(self,index):
        key=self.issues.itemData(index);row=self.issues.itemData(index,Qt.ItemDataRole.UserRole+1)
        if key in ITEM_KEYS and type(row) is int and 0<=row<self.dialog.items.rowCount():
            self.dialog.tabs.setCurrentIndex(1);self.dialog.items.setCurrentCell(row,ITEM_KEYS[key])
        self.focus(key)

    def focus(self, key):
        if not key:return
        d = self.dialog
        if hasattr(d,'review_workspace'):d.review_workspace.show_input()
        if key in ITEM_KEYS or key == 'items':
            d.tabs.setCurrentIndex(1)
            if d.items.rowCount():d.items.setCurrentCell(max(0, d.items.currentRow()), ITEM_KEYS.get(key, 0))
            d.items.setFocus()
        elif key == 'special':d.tabs.setCurrentIndex(3);d.special.setFocus()
        elif key in self.controls:
            d.tabs.setCurrentIndex(0);control = self.controls[key]
            if key in ('transport','driver','vehicle','dispatch_note'):
                d.editor_layout.dispatch_fold.open()
            if hasattr(control, 'known'):
                if key.endswith('_time') and hasattr(control, 'time_known'):
                    control = control.known if not control.known.isChecked() else control.time_known if not control.time_known.isChecked() else control.time
                else:control = control.known if not control.known.isChecked() else getattr(control, 'day', getattr(control, 'time', control))
            d.editor_layout.scroll.ensureWidgetVisible(control, 0, 16);control.setFocus()
        self.show_source(key)

    def compare(self, key):
        d = self.dialog;record = d.value()
        if key in ITEM_KEYS:
            row = d.items.currentRow()
            value = d.items.item(row, ITEM_KEYS[key]).text() if row >= 0 else ''
            proposal = d.items.item(row, ITEM_KEYS[key]).data(ORIGINAL_VALUE) if row >= 0 else None
        elif key == 'items':value = ' · '.join(i.name + ' ' + i.quantity + ' ' + i.unit for i in record.items)
        else:value = getattr(record, key, '')
        raw = list(dict.fromkeys(c.raw_line for c in (self.item_candidates(key) if key in ITEM_KEYS else self.candidates(key))))
        if not raw and key not in ITEM_KEYS:
            assignment=next((a for a in reversed(d.assignments) if a.get('field')==key),None)
            if assignment is not None:raw=[assignment['text']]
        if key not in ITEM_KEYS:proposal = d.review_proposal.get(key)
        changed = proposal is not None and str(proposal) != str(value)
        if key=='items':changed=record.items!=d.classification.record.items
        from shipping_ui import TRANSPORT
        from jl_dispatch import COMPANIES
        from visit_shipping import SHIPMENT_TYPES
        mapping={'transport':TRANSPORT,'shipping_company':d.store.company_choices(record),'shipment_type':SHIPMENT_TYPES}.get(key,{})
        value=mapping.get(value,value) or '미정'
        caption=(str(d.items.currentRow()+1)+'행 ' if key in ITEM_KEYS and d.items.currentRow()>=0 else '')+CAPTIONS.get(key,key)
        self.comparison.setPlainText(caption + (' · 수정값 / OCR 원문 보존' if changed else ' · 현재 입력 / 원문 대조') +
            '\n현재 입력: ' + value + '\nOCR 원문: ' + ('\n'.join(raw) if raw else '연결된 원문 없음 · 직접 확인 필요'))

    def clear_markers(self):
        from shiboken6 import isValid
        for marker in self.markers:
            if isValid(marker) and marker.scene() is not None:marker.scene().removeItem(marker)
        self.markers = []

    def item_candidates(self,key,row=None):
        table=self.dialog.items;row=table.currentRow() if row is None else row
        if row<0:return []
        original=table.item(row,ITEM_KEYS[key]).data(ORIGINAL_VALUE)
        if original is None:return []
        values=[c for c in self.candidates(key) if c.value==original]
        name=table.item(row,0).data(ORIGINAL_VALUE)
        names=[c for c in self.candidates('item_name') if c.value==name]
        same_row=[c for c in values if any((c.source_id,c.page,c.line)==(n.source_id,n.page,n.line) for n in names)]
        return same_row or (values if len(values)==1 else [])

    def page_loaded(self):
        self.markers = []
        self.related.clear();self.jump.setEnabled(False)

    def show_source(self, key):
        self.current_key = key;self.compare(key);self.clear_markers()
        candidates = self.candidates(key)
        if key in ITEM_KEYS:candidates=self.item_candidates(key)
        if not candidates:return
        pane = self.dialog.evidence
        source, page = pane.page_refs[pane.pages.currentIndex()]
        chosen = next((c for c in candidates if (c.source_id, c.page) == (source.id, page.index)), candidates[0])
        index = next(i for i, (s, p) in enumerate(pane.page_refs) if (s.id, p.index) == (chosen.source_id, chosen.page))
        pane.pages.setCurrentIndex(index);pane.mode.setCurrentIndex(pane.mode.findData(0))
        # The existing renderer can fail safely (e.g. memory pressure). Do not use
        # archived coordinates against its blank fallback scene.
        if not pane.copy_button.isEnabled():return
        visible=[c for c in candidates if (c.source_id,c.page)==(chosen.source_id,chosen.page)]
        if any(i>=len(pane.view.polygons) for c in visible for i in c.words):return
        # Separate annotation: field focus must never replace the user's copy selection.
        for candidate in visible:
            for i in candidate.words:
                marker = pane.view.scene().addPolygon(pane.view.polygons[i], QPen(QColor('#0f766e'), 2), QBrush(QColor(13, 148, 136, 25)))
                marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton);marker.setZValue(2)
                self.markers.append(marker)
        pane.tabs.setCurrentIndex(0);self.dialog.left_tabs.setCurrentIndex(0)
        if self.markers:
            rect=self.markers[0].boundingRect()
            height=pane.view.transform().mapRect(rect).height()
            if 0<height<16:pane.view.scale(16/height,16/height)
            pane.view.ensureVisible(rect,12,12)

    def source_selected(self, count):
        pane = self.dialog.evidence
        self.related.clear()
        self.clear_markers()
        if not count or pane.mode.currentData() != 0:
            self.jump.setEnabled(False);return
        source, page = pane.page_refs[pane.pages.currentIndex()]
        for key in self.source_fields():
            if key not in self.controls and key not in ITEM_KEYS:continue
            if not self.applicable(key):continue
            matched = [c for c in self.candidates(key) if c.source_id == source.id and c.page == page.index and set(c.words) & pane.view.selected]
            if key in ITEM_KEYS:
                for row in range(self.dialog.items.rowCount()):
                    if any(c.value == self.dialog.items.item(row, ITEM_KEYS[key]).data(ORIGINAL_VALUE) for c in matched):
                        self.related.addItem(f'{row+1}행 '+CAPTIONS[key], key)
                        self.related.setItemData(self.related.count()-1, row, Qt.ItemDataRole.UserRole+1)
            elif matched:self.related.addItem(CAPTIONS.get(key, key), key)
        self.jump.setEnabled(self.related.count() > 0)
        # Keep keyboard focus in the source so Ctrl+C still copies original OCR.
        if self.related.count() == 1:
            key = self.related.currentData();control = self.controls.get(key)
            self.current_key = key;self.compare(key)
            if control is not None:
                self.dialog.tabs.setCurrentIndex(3 if key == 'special' else 0)
                if key != 'special':self.dialog.editor_layout.scroll.ensureWidgetVisible(control, 0, 16)
            elif key in ITEM_KEYS:
                row = self.related.currentData(Qt.ItemDataRole.UserRole+1)
                if type(row) is int:
                    # Following a drag must not zoom/pan the source mid-gesture.
                    self.following_source=True
                    try:
                        self.dialog.tabs.setCurrentIndex(1)
                        self.dialog.items.setCurrentCell(row, ITEM_KEYS[key])
                    finally:self.following_source=False

    def jump_related(self):
        key = self.related.currentData()
        row = self.related.currentData(Qt.ItemDataRole.UserRole+1)
        if key in ITEM_KEYS and type(row) is int and 0 <= row < self.dialog.items.rowCount():
            self.dialog.tabs.setCurrentIndex(1);self.dialog.items.setCurrentCell(row, ITEM_KEYS[key])
        if key:self.focus(key)
