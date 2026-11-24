"""Explicit original -> editable destination candidate -> current review input.

No store writes, OCR execution, dictionary edits, checklist or dispatch actions.
The owning RequestReview retains final save and unsaved-input protection.
"""
from copy import deepcopy
from PySide6.QtCore import Qt, QTimer, Slot, QEvent
from PySide6.QtGui import QColor, QPen, QBrush
from PySide6.QtWidgets import (QDialog, QWidget, QVBoxLayout, QHBoxLayout,
    QPlainTextEdit, QScrollArea, QSplitter, QFrame, QMessageBox, QSizePolicy, QComboBox, QBoxLayout)
from shipping_ui import plain_label, button
from destination_assignment import capture, scope, assignment, location


class DestinationPicker(QDialog):
    def __init__(self, review):
        super().__init__(review)
        from request_review import EvidencePane
        self.review = review
        self.target = deepcopy(scope(review))
        from request_destination import SUGGESTIONS
        self.conflicts = tuple(dict.fromkeys(c.value for key in ('unloading_place',SUGGESTIONS)
            for c in review.classification.candidates.get(key,())))
        if len(self.conflicts)<2:self.conflicts=()
        self.selected = self.origin = self.applied = None
        self.last_applied = None
        self.markers = []
        self.setObjectName('destinationPicker')
        self.setWindowTitle('원본에서 하차지 지정 · 현재 출고만')
        self.setMinimumSize(640, 380)
        area = self.screen().availableGeometry()
        self.resize(min(1320, area.width()-24), min(900, area.height()-48))
        outer = QVBoxLayout(self); outer.setContentsMargins(10, 8, 10, 8); outer.setSpacing(5)
        heading = QHBoxLayout(); outer.addLayout(heading)
        heading.addWidget(plain_label('원본에서 하차지 지정'), 1)
        self.enlarge = button('원문 크게', self.toggle_source); heading.addWidget(self.enlarge)
        self.splitter = QSplitter(Qt.Orientation.Horizontal); self.splitter.setChildrenCollapsible(False)
        outer.addWidget(self.splitter, 1)
        self.pane = EvidencePane(review.packet, review.evidence.owner, self, fit_mode='width')
        self.pane.setMinimumWidth(230)
        self.pane.mode.setMinimumWidth(0)
        self.pane.mode.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.pane.mode.setItemText(0,'검수 OCR');self.pane.mode.setItemText(1,'처음 OCR')
        self.pane.view.setMinimumHeight(90)
        self.pane.view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.pane.pages.setCurrentIndex(review.evidence.pages.currentIndex())
        self.pane.mode.setCurrentIndex(self.pane.mode.findData(review.evidence.mode.currentData()))
        self.fit_mode = QComboBox(); self.fit_mode.addItems(['너비 맞춤', '페이지 맞춤'])
        self.fit_mode.activated.connect(self.fit)
        toolbar=next(self.pane.layout().itemAt(i).layout() for i in range(self.pane.layout().count())
            if self.pane.layout().itemAt(i).layout() is not None and self.pane.layout().itemAt(i).layout().indexOf(self.pane.mode)>=0)
        self.pane.layout().removeWidget(self.pane.pages);toolbar.insertWidget(0,self.pane.pages,1)
        self.pane.pages.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        old_fit=toolbar.itemAt(toolbar.count()-1).widget();toolbar.removeWidget(old_fit);old_fit.hide()
        toolbar.addWidget(self.fit_mode)
        from review_workspace import SourceStatus
        self.source_status=SourceStatus();self.source_status.setText('원본 단어를 클릭하거나 문구를 드래그하세요. 파랑: 선택 · 초록 점선: 적용 근거')
        self.pane.layout().removeWidget(self.pane.notice);self.pane.notice.hide()
        source_actions=QHBoxLayout();self.pane.layout().addLayout(source_actions);source_actions.addWidget(self.source_status,1)
        self.pane.layout().removeWidget(self.pane.copy_button);self.pane.copy_button.setText('원문 복사');source_actions.addWidget(self.pane.copy_button)
        self.pane.owner.copy_status.connect(self.source_status.setText)
        self.splitter.addWidget(self.pane)
        content = QWidget(); content.setObjectName('ownedDialogForm')
        body = QVBoxLayout(content); body.setContentsMargins(4, 0, 4, 0)
        def section(title):
            box = QFrame();box.setObjectName('editorSection')
            layout = QVBoxLayout(box);layout.addWidget(plain_label(title,'editorHeading'))
            body.addWidget(box);return layout
        targets = section('적용 대상 · 현재 검수만')
        self.members = plain_label(self.member_text()); targets.addWidget(self.members)
        if self.conflicts:targets.addWidget(plain_label('서로 다른 장소 후보 확인 필요: '+' / '.join(self.conflicts)))
        targets.addWidget(plain_label('다른 출고·분리된 행에는 전파하지 않습니다. 배차 접수와 별개입니다.'))
        raw = section('선택한 OCR 원문 · 수정하지 않음')
        self.raw = QPlainTextEdit(); self.raw.setReadOnly(True); self.raw.setFixedHeight(70); raw.addWidget(self.raw)
        self.origin_label = plain_label('선택한 문구 없음'); raw.addWidget(self.origin_label)
        candidate = section('하차지 입력 후보 · 사용자 수정 가능')
        self.candidate = QPlainTextEdit(); self.candidate.setFixedHeight(80)
        self.candidate.setAccessibleName('하차지 입력 후보'); candidate.addWidget(self.candidate)
        from uni_ui.design import set_field_required
        self.candidate_caption=candidate.itemAt(0).widget()
        set_field_required(self.candidate_caption,self.candidate_caption.text(),self.candidate)
        self.candidate_status = plain_label(); candidate.addWidget(self.candidate_status)
        row = QHBoxLayout(); candidate.addLayout(row)
        self.candidate_actions=row
        self.refresh_button = button('선택 문구로 후보 갱신', self.refresh_candidate); row.addWidget(self.refresh_button)
        self.cancel_button = button('선택 취소', self.cancel_selection); row.addWidget(self.cancel_button)
        compare = section('변경 비교 · 검수 입력')
        self.comparison = QPlainTextEdit(); self.comparison.setReadOnly(True); self.comparison.setFixedHeight(100); compare.addWidget(self.comparison)
        self.history_label = plain_label(); compare.addWidget(self.history_label)
        compare.addWidget(plain_label('장소 문구 지정입니다. 상세 주소는 별도로 확인하세요.\n원문·상차지·거래처는 변경하지 않습니다.'))
        route = section('이미지와 OCR 글자가 다를 때')
        route.addWidget(plain_label('후보만 직접 수정할 수 있습니다. 영역 재인식은 기존 UniOCR 기능에서 명시적으로 실행하며, 이 창에서는 자동 실행하지 않습니다.'))
        body.addStretch()
        self.right = QScrollArea(); self.right.setWidgetResizable(True); self.right.setWidget(content)
        self.right.setFrameShape(QFrame.Shape.NoFrame); self.right.setMinimumWidth(290)
        self.right.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.right.viewport().installEventFilter(self)
        self.splitter.addWidget(self.right); self.splitter.setStretchFactor(0, 52); self.splitter.setStretchFactor(1, 48)
        self.status = plain_label(); outer.addWidget(self.status)
        actions = QHBoxLayout(); outer.addLayout(actions)
        self.apply_button = button('하차지에 적용', self.apply_candidate); actions.addWidget(self.apply_button)
        actions.addStretch(); self.close_button = button('검수로 돌아가기', self.reject); actions.addWidget(self.close_button)
        self.pane.view.selection_changed.connect(self.selection_changed)
        self.pane.page_loaded.connect(self.page_loaded)
        self.pane.tabs.currentChanged.connect(self.selection_changed)
        self.candidate.textChanged.connect(self.update_state)
        self.pane.view.setToolTip('파란 채움: 원문 선택 · 초록 점선: 하차지에 적용한 근거')
        self.update_state()
        if review.evidence.tabs.currentIndex()==0 and review.evidence.view.selected:
            self.pane.view.select(sorted(review.evidence.view.selected))
        QTimer.singleShot(0, self.initial_layout)

    def initial_layout(self):
        width=self.splitter.width();self.splitter.setSizes([int(width*.52),int(width*.48)])
        self.pane.fit_document()

    def eventFilter(self,watched,event):
        if event.type()==QEvent.Type.Resize and watched is self.right.viewport():
            self.candidate_actions.setDirection(QBoxLayout.Direction.TopToBottom if watched.width()<410 else QBoxLayout.Direction.LeftToRight)
        return False

    def member_text(self):
        prefix = '현재 출고의 공통 하차지'
        if self.target['row_scope']:
            prefix += f' · 분리된 표 {self.target["row_scope"]["row"]}행만'
        items = self.target['items']
        return prefix + '\n' + ('\n'.join(f'{i+1}행 · {item["name"]} / {item["quantity"]} {item["unit"]}'
            for i, item in enumerate(items)) if items else '품목 미입력 · 현재 출고만 적용')

    def current_selection(self):
        if self.pane.tabs.currentIndex()!=0 or not self.pane.copy_button.isEnabled():return None
        source, page = self.pane.page_refs[self.pane.pages.currentIndex()]
        try:
            return capture(self.review.packet, source.id, page.index,
                'initial' if self.pane.mode.currentData()==1 else 'used', sorted(self.pane.view.selected))
        except ValueError:return None

    @Slot()
    def selection_changed(self, *_):
        self.selected = self.current_selection()
        edited = self.origin is not None and self.candidate.toPlainText()!=self.origin.text
        if self.selected is not None and not edited:
            self.origin = self.selected; self.set_candidate(self.selected.text)
        self.update_state()

    @Slot()
    def page_loaded(self):
        # set_page destroys scene items; never dereference their deleted wrappers.
        self.markers = []; self.selected = None; self.draw_applied(); self.update_state()

    def set_candidate(self, text):
        self.candidate.blockSignals(True); self.candidate.setPlainText(text); self.candidate.blockSignals(False)

    def reason(self):
        if scope(self.review)!=self.target:return '현재 출고나 대상 품목이 달라졌습니다. 검수로 돌아가 대상을 다시 확인하세요.'
        if not self.pane.copy_button.isEnabled():return '원본 페이지를 표시하지 못했습니다. 기존 입력은 유지합니다.'
        if self.selected is None:return '원본 위 단어나 문구를 먼저 선택해 주세요.'
        if self.selected!=self.origin:return '현재 선택과 수정 후보의 근거가 다릅니다. 후보 갱신 또는 선택 취소를 선택하세요.'
        try:assignment(self.review.packet, self.origin, self.candidate.toPlainText(), self.review.inputs['unloading_place'].text(), self.target)
        except ValueError as exc:return str(exc)
        return ''

    @Slot()
    def update_state(self, *_):
        self.raw.setPlainText(self.selected.text if self.selected else '')
        self.origin_label.setText(location(self.selected) if self.selected else '선택한 문구 없음')
        self.candidate_status.setText(('수정 후보의 근거: '+location(self.origin)+'\n현재 선택과 다릅니다.')
            if self.origin and self.selected!=self.origin else
            ('사용자 보정 후보 · OCR 원문은 유지합니다.' if self.origin and self.candidate.toPlainText()!=self.origin.text else
             '선택 문구를 자동으로 완성된 주소로 판단하지 않습니다.'))
        current = self.review.inputs['unloading_place'].text()
        saved = next((a for a in reversed(self.review.assignments) if a.get('field')=='unloading_place'
            and a.get('method')=='manual_selection'), None)
        saved_page=saved.get('page') if saved else None
        saved_page=str(saved_page+1)+'쪽' if type(saved_page) is int and saved_page>=0 else '페이지 확인 필요'
        self.history_label.setText(('직접 지정 근거 · '+saved_page+'\n선택 OCR: '+saved.get('text','')+
            '\n지정 당시 적용값: '+saved.get('applied_value','')+
            ('\n현재 하차지 입력은 지정 당시 적용값과 다릅니다.' if saved.get('applied_value')!=current else '')) if saved else '저장된 직접 지정 근거 없음')
        previous = self.last_applied['before'] if self.last_applied else current
        self.comparison.setPlainText('변경 전: '+(previous or '미입력')+'\n현재 검수 입력: '+(current or '미입력')+
            '\n적용 후보: '+(self.candidate.toPlainText() or '선택 후 표시'))
        reason = self.reason(); self.apply_button.setEnabled(not reason); self.apply_button.setToolTip(reason or '현재 검수 입력에만 반영합니다.')
        self.refresh_button.setEnabled(self.selected is not None)
        self.cancel_button.setEnabled(bool(self.candidate.toPlainText() or self.selected))
        self.status.setText((reason or '하차지에 적용할 수 있습니다.')+'\n'+
            ('검수 입력에 반영됨 · 최종 미저장. ' if self.last_applied else '')+
            '적용은 DB 저장이 아닙니다. 검수로 돌아가 기존 저장 버튼으로 저장하세요.')

    def refresh_candidate(self):
        if not self.selected:return
        if self.origin and self.candidate.toPlainText()!=self.origin.text:
            answer = QMessageBox.question(self, '후보 문구 갱신', '수정 중인 후보를 현재 선택한 OCR 문구로 바꿀까요?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:return
        self.origin = self.selected; self.set_candidate(self.selected.text); self.update_state()

    def cancel_selection(self):
        self.selected = self.origin = None; self.set_candidate(''); self.pane.view.select([]); self.update_state()

    def confirm_replacement(self, before, value):
        dialog = QMessageBox(self); dialog.setWindowTitle('하차지 교체 확인'); dialog.setObjectName('destinationReplacement')
        comparison=('현재 검수 대상에만 적용합니다.\n\n'+self.member_text()+
            ('\n장소 후보가 서로 다릅니다: '+' / '.join(self.conflicts) if self.conflicts else '')+'\n\n기존 하차지:\n'+(before or '미입력')+
            '\n\n적용할 하차지:\n'+value+'\n\n'+location(self.origin)+'\n실제 저장이나 배차 접수는 하지 않습니다.')
        if len(comparison)>500:
            dialog.setText('현재 검수의 하차지를 교체할까요?\n기존: '+before[:80]+('…' if len(before)>80 else '')+
                '\n후보: '+value[:80]+('…' if len(value)>80 else '')+'\n전체 적용 대상과 비교 내용은 자세히 보기에서 확인할 수 있습니다.')
            dialog.setDetailedText(comparison)
        else:dialog.setText(comparison)
        replace = dialog.addButton('교체 적용', QMessageBox.ButtonRole.AcceptRole)
        keep = dialog.addButton('기존 값 유지', QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(keep); dialog.setEscapeButton(keep)
        try:dialog.exec(); return dialog.clickedButton() is replace
        finally:dialog.deleteLater()

    @Slot()
    def apply_candidate(self):
        if message:=self.reason():self.status.setText(message); return
        before = self.review.inputs['unloading_place'].text(); value = self.candidate.toPlainText()
        origin = self.origin
        if ((before and before!=value) or self.conflicts) and not self.confirm_replacement(before, value):return
        if (self.reason() or self.origin!=origin or self.candidate.toPlainText()!=value or
                self.review.inputs['unloading_place'].text()!=before):
            self.status.setText('확인 중 대상이나 입력이 바뀌었습니다. 현재 출고를 다시 확인해 주세요.'); return
        entry = assignment(self.review.packet, origin, value, before, deepcopy(self.target))
        # Existing QLineEdit is the authoritative form control. Do not silently
        # truncate a long/multiline candidate or mark a truncated value applied.
        control = self.review.inputs['unloading_place']
        if len(value)>control.maxLength():
            self.status.setText('후보가 하차지 입력란의 길이를 초과합니다. 내용을 확인해 주세요.'); return
        control.setText(value)
        if control.text()!=value:
            control.setText(before); self.status.setText('후보를 그대로 반영하지 못했습니다. 기존 입력은 유지했습니다.'); return
        self.review.assignments.append(entry)
        self.last_applied = entry; self.applied = origin
        self.draw_applied(); self.review.review_assistance.refresh(); self.update_state()

    def draw_applied(self):
        from shiboken6 import isValid
        view = self.pane.view
        for marker in self.markers:
            if isValid(marker) and marker.scene() is view.scene():view.scene().removeItem(marker)
        self.markers = []
        if self.applied is None or not self.pane.copy_button.isEnabled():return
        source, page = self.pane.page_refs[self.pane.pages.currentIndex()]
        version = 'initial' if self.pane.mode.currentData()==1 else 'used'
        if (source.id, page.index, version)!=(self.applied.source_id, self.applied.page, self.applied.version):return
        try:valid = capture(self.review.packet, source.id, page.index, version, self.applied.indices)
        except ValueError:return
        if valid!=self.applied:return
        for i in self.applied.indices:
            marker = view.scene().addPolygon(view.polygons[i], QPen(QColor('#0f766e'), 2, Qt.PenStyle.DashLine), QBrush(Qt.BrushStyle.NoBrush))
            marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton); marker.setZValue(2); self.markers.append(marker)

    @Slot(int)
    def fit(self, index):
        self.pane.fit_mode = 'page' if index else 'width'; self.pane.fit_document()

    def toggle_source(self):
        self.right.setVisible(not self.right.isVisible()); self.enlarge.setText('입력 함께 보기' if not self.right.isVisible() else '원문 크게')
        QTimer.singleShot(0, self.pane.fit_document)

    def reject(self):
        pending = bool(self.candidate.toPlainText()) and (self.last_applied is None or
            self.origin!=self.applied or self.candidate.toPlainText()!=self.last_applied['applied_value'])
        if pending:
            result = QMessageBox.question(self, '후보 입력 보관',
                '아직 적용하지 않은 하차지 후보가 있습니다. 후보를 버리고 검수로 돌아갈까요?\n이미 검수 입력에 적용한 값은 유지됩니다.',
                QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
            if result!=QMessageBox.StandardButton.Discard:return
        super().reject()
