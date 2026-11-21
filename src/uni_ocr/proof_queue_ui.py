"""List-preserving evidence review; verification, completion and navigation stay separate."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QSplitter,QListWidget,
    QListWidgetItem,QScrollArea,QComboBox,QMessageBox,QPushButton)
from shipping_ui import plain_label,button
from shipping_store import ShippingError
from request_document import RequestError
from proof_files import KINDS
import proof_storage as storage
from proof_actions import connected_tasks,complete_task
from proof_queue_data import rows as queue_rows,distinct_reasons
from proof_queue_widgets import ReviewDelegate,ReviewAction,ReviewLabel,ReviewNotice
from proof_review_ui import ProofReviewPanel
from proof_ocr import ProofOCR
from ui_layout import FlowLayout


class ProofQueueDialog(QDialog):
    def __init__(self,store,identities,caption,parent=None,*,selected_id=None,ocr_factory=ProofOCR):
        super().__init__(parent)
        self.store=store;self.identities=tuple(dict.fromkeys(identities));self.ocr_factory=ocr_factory
        self.panel=None;self.ocr=None;self.manager=None;self.record=None;self.files=[];self.position=-1
        self._switching=False;self._closing=False;self.locations={};self.selected_files={};self._rechecked_identity=None
        self.setWindowTitle('증빙 연속 검수');self.setMinimumSize(600,420)
        area=self.screen().availableGeometry();self.resize(min(1280,area.width()-32),min(840,area.height()-48))
        outer=QVBoxLayout(self)
        outer.addWidget(plain_label('증빙 연속 검수 · 조회 조건 전체 '+str(len(self.identities))+'건 · 출고별 한 행'))
        self.scope_label=ReviewLabel();self.scope_label.setText(caption+' · 내용 확인·업무 완료·이동은 각각 직접 누릅니다.')
        outer.addWidget(self.scope_label)
        self.splitter=QSplitter();outer.addWidget(self.splitter,1)
        self.list=QListWidget();self.list.setAccessibleName('연속 검수 출고 목록')
        self.list.setItemDelegate(ReviewDelegate(self.list));self.list.setMinimumWidth(160)
        self.splitter.addWidget(self.list)
        right=QWidget();column=QVBoxLayout(right);column.setContentsMargins(0,0,0,0)
        self.customer=ReviewLabel();font=QFont(self.font());font.setPointSize(22);font.setBold(True);self.customer.setFont(font)
        column.addWidget(self.customer)
        self.reasons=plain_label();self.reasons.setAccessibleName('선택 출고의 전체 증빙 사유');column.addWidget(self.reasons)
        self.recheck_notice=ReviewNotice();self.recheck_notice.setAccessibleName('최신 자료 재검수 안내')
        notice=QVBoxLayout(self.recheck_notice);notice.setContentsMargins(10,7,10,7);notice.setSpacing(4)
        self.recheck_text=plain_label();notice.addWidget(self.recheck_text)
        entry=FlowLayout();self.recheck_button=button('최신 자료로 재검수',self.reload_current)
        self.recheck_button.setAccessibleName('최신 자료로 재검수')
        self.recheck_button.setToolTip('같은 출고·선택 증빙을 최신 자료로 다시 엽니다. OCR 실행·확인 저장·업무 완료·다음 이동은 하지 않습니다.')
        self.recheck_hint=plain_label('현재 출고·선택 파일 유지 · OCR 자동 재실행 없음')
        entry.addWidget(self.recheck_button);entry.addWidget(self.recheck_hint);notice.addLayout(entry)
        self.recheck_notice.hide();column.addWidget(self.recheck_notice)
        file_row=QHBoxLayout();self.category=QComboBox();self.category.addItem('영수증·인수증·명세서','receipt');self.category.addItem('파레트 전표','slip')
        self.category.setAccessibleName('검수 증빙 업무 구분');file_row.addWidget(self.category)
        self.file_choice=QComboBox();self.file_choice.setMinimumWidth(0);self.file_choice.setAccessibleName('검수할 증빙 파일')
        file_row.addWidget(self.file_choice,1);column.addLayout(file_row)
        tools=FlowLayout();self.manage_button=button('증빙 첨부·관리',self.open_manager)
        self.retry_button=button('다시 OCR',self.retry);self.stop_button=button('OCR 중지',self.stop)
        self.reload_button=button('최신 출고 다시 확인',self.reload_current)
        for control in (self.manage_button,self.retry_button,self.stop_button,self.reload_button):tools.addWidget(control)
        column.addLayout(tools)
        self.panel_area=QScrollArea();self.panel_area.setWidgetResizable(True);self.panel_area.setMinimumSize(0,0)
        column.addWidget(self.panel_area,1);self.splitter.addWidget(right);self.splitter.setSizes([260,740])
        self.splitter.setCollapsible(0,False);self.splitter.setCollapsible(1,False)
        # This is a sibling of the splitter, never inside its scroll areas.
        footer=QWidget();footer.setAccessibleName('검수 고정 조작 영역');self.footer=footer
        grid=QGridLayout(footer);grid.setContentsMargins(0,4,0,0)
        self.confirm_group=QWidget();self.confirm_layout=QVBoxLayout(self.confirm_group);self.confirm_layout.setContentsMargins(0,0,8,0)
        self.confirm_target=ReviewLabel();self.confirm_target.setText('선택 증빙 없음');self.confirm_layout.addWidget(self.confirm_target)
        self.empty_confirm=button('내용 확인 저장',lambda:None);self.empty_confirm.setEnabled(False);self.confirm_layout.addWidget(self.empty_confirm)
        self.save_hint=plain_label();self.confirm_layout.addWidget(self.save_hint);self.confirm_layout.addStretch()
        self.task_group=QWidget();task_layout=QVBoxLayout(self.task_group);task_layout.setContentsMargins(8,0,8,0)
        self.task_label=ReviewLabel();task_layout.addWidget(self.task_label)
        self.complete_button=ReviewAction();self.complete_button.clicked.connect(self.complete);task_layout.addWidget(self.complete_button)
        self.task_hint=plain_label();task_layout.addWidget(self.task_hint)
        self.checklist_button=button('기존 체크리스트에서 처리',self.show_checklist);task_layout.addWidget(self.checklist_button);task_layout.addStretch()
        self.navigation=QWidget();nav=QVBoxLayout(self.navigation);nav.setContentsMargins(8,0,0,0)
        self.position_label=plain_label();nav.addWidget(self.position_label)
        self.previous=button('이전 출고',lambda:self.go(self.position-1));self.next=button('다음 출고 →',lambda:self.go(self.position+1))
        nav.addWidget(self.previous);nav.addWidget(self.next);nav.addStretch()
        grid.addWidget(self.confirm_group,0,0);grid.addWidget(self.task_group,0,1);grid.addWidget(self.navigation,0,2)
        for i in range(3):grid.setColumnStretch(i,1)
        outer.addWidget(footer)
        self.status=plain_label();self.status.setAccessibleName('연속 검수 안내');outer.addWidget(self.status)
        self.list.currentRowChanged.connect(self.go);self.file_choice.currentIndexChanged.connect(self.choose_file)
        self.category.currentIndexChanged.connect(self.choose_category)
        for control in self.findChildren(QPushButton):control.setAutoDefault(False)
        from auxiliary_design import common_owner,queue
        if common_owner(parent)is not None:queue(self)
        self.refresh_list()
        if self.identities:self.show_record(self.identities.index(selected_id) if selected_id in self.identities else 0)
        else:
            self.show_empty('현재 조회 조건에 맞는 출고가 없습니다.');self.update_actions()

    @property
    def confirm_button(self):return self.panel.confirm_button if self.panel is not None else self.empty_confirm

    def refresh_list(self):
        self.rows=queue_rows(self.store,self.identities)
        self.list.blockSignals(True);self.list.clear()
        for row in self.rows:
            visit=row.get('shipment_type')=='visit'
            day=row.get('visit_date') if visit else row.get('unloading_date')
            clock=row.get('visit_start') if visit else row.get('arrival_request') or row.get('unloading_time')
            row['queue_schedule']=('방문 ' if visit else '도착 ')+(day or '날짜 미정')+' '+(clock or '시간 미정')
            why=distinct_reasons(row)
            text=('★ ' if row.get('urgent') else '')+(row.get('customer') or '거래처 미확인')+'\n'+row['queue_schedule']
            text+='\n'+('\n'.join(why) if why else row['proof_status'].get('caption',''))
            item=QListWidgetItem(text);item.setToolTip(text);item.setData(Qt.ItemDataRole.UserRole,row['id']);item.setData(Qt.ItemDataRole.UserRole+1,row)
            self.list.addItem(item)
        self.list.setCurrentRow(self.position);self.list.blockSignals(False)
        if 0<=self.position<len(self.rows):self.show_reasons()

    def show_reasons(self):
        row=self.rows[self.position];why=distinct_reasons(row)
        self.reasons.setText(('증빙 확인 필요 · 전체 사유 '+str(len(why))+'개\n'+'\n'.join('• '+reason for reason in why)) if why else row['proof_status'].get('caption',''))
        self.reasons.setToolTip('\n'.join(why))

    def notify(self,text):self.status.setText(text)

    def may_leave(self):
        dirty=self.panel is not None and self.panel.dirty
        running=self.ocr is not None and self.ocr.running
        if dirty or running:
            description=('저장하지 않은 검수 메모가 있습니다.\n' if dirty else '')+('이 화면의 OCR을 중지해야 합니다.\n' if running else '')
            if QMessageBox.question(self,'검수 화면 이동·닫기',description+'메모를 버리고 현재 OCR을 중지한 뒤 이동하거나 닫을까요? 취소하면 그대로 유지합니다.',
                QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Discard:return False
        if self.ocr is not None:
            self._switching=True
            try:stopped=self.ocr.shutdown()
            finally:self._switching=False
            if not stopped:self.notify('OCR 중지를 기다리는 중입니다. 입력과 원본은 유지합니다. 잠시 후 다시 시도해 주세요.');return False
        return True

    def go(self,index):
        if index<0 or index>=len(self.identities) or index==self.position:return
        if not self.may_leave():
            self.list.blockSignals(True);self.list.setCurrentRow(self.position);self.list.blockSignals(False);return
        try:self.show_record(index)
        except ShippingError as exc:self.notify(str(exc))

    def remove_panel(self):
        if self.panel is None:return
        panel=self.panel
        self.locations[(self.record.id,panel.identifier)]={
            'page':panel.page.value(),'transform':panel.view.transform(),
            'x':panel.view.horizontalScrollBar().value(),'y':panel.view.verticalScrollBar().value(),'selected':set(panel.view.selected)}
        self.confirm_layout.removeWidget(panel.confirm_button);panel.confirm_button.setParent(panel)
        self.panel_area.takeWidget();panel.dispose();panel.deleteLater();self.panel=None

    def show_empty(self,text):
        empty=plain_label(text);empty.setAlignment(Qt.AlignmentFlag.AlignCenter);self.panel_area.setWidget(empty)

    def show_record(self,index,*,required_file=None):
        self.remove_panel()
        if self.ocr is not None:self.ocr.deleteLater();self.ocr=None
        self.position=index;self.record=None;self._rechecked_identity=None;self._required_file_missing=False;self._missing_file_id=None
        self.list.blockSignals(True);self.list.setCurrentRow(index);self.list.blockSignals(False)
        self.refresh_list();self.customer.setText(self.rows[index].get('customer') or '거래처 미확인')
        self.files=[];self.file_choice.blockSignals(True);self.file_choice.clear()
        try:
            if self.rows[index].get('unavailable'):raise ShippingError('휴지통이나 변경 상태로 현재 출고를 열 수 없습니다. 다른 출고를 선택해 주세요.')
            self.record=self.store.get(self.identities[index])
            self.files=storage.listing(self.store,self.record.id)
            for file in self.files:self.file_choice.addItem(KINDS[file['kind']]+' · '+file['name'],file['id'])
            if not self.files:self.file_choice.addItem('첨부된 증빙 없음',None)
            choice=required_file if required_file is not None else self.selected_files.get(self.record.id)
            chosen=self.file_choice.findData(choice)
            if required_file is not None and chosen<0:
                self.file_choice.addItem('선택한 증빙 사용 불가 · 증빙 관리에서 확인',None)
                chosen=self.file_choice.count()-1;self._required_file_missing=True;self._missing_file_id=required_file
            self.file_choice.setCurrentIndex(max(0,chosen))
            self.ocr=self.ocr_factory(self.store,self.record.id,self)
            self.ocr.changed.connect(self.ocr_changed);self.ocr.idle.connect(self.ocr_changed);self.ocr.progress.connect(self.notify)
        except ShippingError as exc:self.notify(str(exc));self.show_empty(str(exc))
        finally:self.file_choice.blockSignals(False)
        self.load_panel();self.update_actions()

    def load_panel(self):
        identity=self.file_choice.currentData()
        if self.record is None:self.update_actions();return
        self.selected_files[self.record.id]=identity
        try:
            if identity is None:
                self.show_empty('선택한 증빙을 현재 목록에서 열 수 없습니다. 증빙 첨부·관리에서 확인해 주세요.' if self._required_file_missing else
                                '첨부된 증빙이 없습니다. 증빙 첨부·관리에서 원본을 추가해 주세요.');return
            selected=next(f for f in self.files if f['id']==identity)
            self._missing_file_id=None;self._required_file_missing=False
            category='slip' if selected['kind']=='pallet_slip' else 'receipt'
            self.category.blockSignals(True);self.category.setCurrentIndex(self.category.findData(category));self.category.blockSignals(False)
            panel=ProofReviewPanel(self.store,self.record.id,identity,self)
            self.panel=panel;panel.status.hide();panel.setMinimumHeight(390)
            panel.confirm_button.setAutoDefault(False);panel.confirm_button.setObjectName('primaryAction')
            self.panel_area.setWidget(panel);self.confirm_layout.insertWidget(1,panel.confirm_button)
            panel.confirmed.connect(self.saved);panel.message.connect(self.notify);panel.copy_status.connect(self.notify)
            panel.review_state_changed.connect(self.review_updated)
            panel.note.textChanged.connect(self.update_save_hint)
            panel.run_choice.currentIndexChanged.connect(self.update_save_hint)
            location=self.locations.get((self.record.id,identity))
            if location:
                panel.page.setValue(min(location['page'],panel.page.maximum()))
                initial_selection=set(panel.view.selected)
                def restore(p=panel,where=location,untouched=initial_selection):
                    if self.panel is not p or p.closing:return
                    if p.view.selected!=untouched:return  # A new user selection wins over pending layout restoration.
                    p.view.setTransform(where['transform']);p.view.horizontalScrollBar().setValue(where['x']);p.view.verticalScrollBar().setValue(where['y'])
                    p.view.select([i for i in where['selected'] if i<len(p.view.words)])
                QTimer.singleShot(0,self,restore)
        except (ShippingError,RequestError,MemoryError):
            self.show_empty('원본·검수를 열지 못했습니다. 보관된 자료는 유지됩니다. 증빙 관리에서 내보내거나 다시 확인해 주세요.')
        finally:self.update_actions()

    def choose_file(self,*_):
        if self._switching:return
        previous=self.panel.identifier if self.panel is not None else self.selected_files.get(self.record.id) if self.record else None
        if self.file_choice.currentData()==previous:return
        if not self.may_leave():
            self.file_choice.blockSignals(True);self.file_choice.setCurrentIndex(max(0,self.file_choice.findData(previous)));self.file_choice.blockSignals(False);return
        self.remove_panel();self.load_panel()

    def choose_category(self,*_):
        if self._switching:return
        category=self.category.currentData()
        match=next((i for i,f in enumerate(self.files) if (f['kind']=='pallet_slip')==(category=='slip')),None)
        if match is not None:
            self.file_choice.setCurrentIndex(match)
            if self.panel is not None:
                kind=next(f['kind'] for f in self.files if f['id']==self.panel.identifier)
                self.category.blockSignals(True);self.category.setCurrentIndex(self.category.findData('slip' if kind=='pallet_slip' else 'receipt'));self.category.blockSignals(False)
        else:
            if not self.may_leave():
                if self.panel is not None:
                    kind=next(f['kind'] for f in self.files if f['id']==self.panel.identifier)
                    self.category.blockSignals(True);self.category.setCurrentIndex(self.category.findData('slip' if kind=='pallet_slip' else 'receipt'));self.category.blockSignals(False)
                return
            self.remove_panel();self.file_choice.blockSignals(True)
            index=self.file_choice.findData(None)
            if index<0:self.file_choice.addItem('선택 구분의 증빙 미첨부',None);index=self.file_choice.count()-1
            self.file_choice.setCurrentIndex(index);self.file_choice.blockSignals(False)
            if self.record is not None:self.selected_files[self.record.id]=None
            self.show_empty('선택 구분의 증빙이 없습니다. 증빙 첨부·관리에서 확인해 주세요.');self.update_actions()

    def update_save_hint(self,*_):
        if self.panel is None:
            self.confirm_target.setText('선택 증빙 없음');self.save_hint.setText('원본 파일을 먼저 첨부해 주세요.');return
        data=self.panel.data or {};file=next((f for f in self.files if f['id']==self.panel.identifier),None)
        self.confirm_target.setText('선택 증빙: '+(file['name'] if file else '확인 필요'))
        hint='OCR 처리 중 · 저장 보류' if data.get('state')=='processing' else '과거 OCR · 저장 불가' if data.get('historical') else '이 파일 1개만 내용 확인 저장'
        if not self.panel.confirm_button.isEnabled() and data.get('state')!='processing' and not data.get('historical'):hint='자료·저장 상태를 다시 확인해 주세요.'
        if self.panel.refresh_reason:hint='저장 보류 · 위쪽 ‘최신 자료로 재검수’에서 다시 확인해 주세요.'
        self.save_hint.setText(('미저장 메모 · ' if self.panel.dirty else '')+hint)

    def review_identity(self):
        if self.panel is None:return None
        data=self.panel.data or {}
        return (self.panel.identifier,*(data.get(k) for k in ('run_id','expected_key','file_revision','historical')))

    def review_updated(self):
        self.update_save_hint();self.update_recheck_notice()

    def update_recheck_notice(self):
        data=(self.panel.data or {}) if self.panel is not None else {}
        reason=self.panel.refresh_reason if self.panel is not None else ''
        needed=bool(self.panel is not None and (reason or data.get('state')=='stale' or data.get('historical')))
        self.recheck_notice.setVisible(needed);self.recheck_button.setEnabled(needed and self.record is not None)
        if not needed:return
        if reason=='changed':text='검수 중 자료가 바뀌었습니다. 미저장 메모는 유지했습니다. 최신 자료로 다시 확인해 주세요.'
        elif reason:text='현재 자료·저장 상태를 다시 확인해 주세요. 입력과 보관한 원본·검수 이력은 유지합니다.'
        elif data.get('historical'):text='이전 OCR 결과를 보고 있습니다. 현재 자료의 확인은 최신 결과에서 진행해 주세요.'
        elif self._rechecked_identity==self.review_identity():text='최신 자료와 보관 OCR을 대조 중입니다. 원본 확인 후 ‘내용 확인 저장’을 직접 눌러 주세요.'
        else:text='출고 자료가 바뀌어 이전 확인을 그대로 사용할 수 없습니다. 최신 자료의 원본과 대조 결과를 확인해 주세요.'
        self.recheck_text.setText(text)

    def update_actions(self):
        self.empty_confirm.setVisible(self.panel is None);self.review_updated()
        valid=self.record is not None
        self.manage_button.setEnabled(valid);self.file_choice.setEnabled(bool(self.files));self.category.setEnabled(valid)
        self.retry_button.setEnabled(valid and self.file_choice.currentData() is not None and self.ocr is not None and not self.ocr.running)
        self.stop_button.setEnabled(self.ocr is not None and self.ocr.running)
        self.current_task=None;self.complete_button.setEnabled(False);self.checklist_button.hide()
        if valid:
            candidates=connected_tasks(self.store,self.record,self.category.currentData())
            if len(candidates)==1:
                self.current_task=candidates[0];self.task_label.setText('연결 업무: '+self.current_task.title)
                self.complete_button.set_caption(self.current_task.title+(' · 완료됨' if self.current_task.state=='done' else ' 완료'))
                try:missing=storage.missing(self.store,self.record,self.current_task)
                except ShippingError as exc:missing=str(exc)
                self.complete_button.setEnabled(self.current_task.state=='pending' and not missing)
                self.task_hint.setText(missing or ('해당 없음 · 기존 기록 유지' if self.current_task.state=='na' else '해당 업무 1개만 처리 · 내용 확인·이동은 별도'))
            else:
                self.task_label.setText('연결 업무 '+str(len(candidates))+'개 · 체크리스트에서 처리')
                self.complete_button.set_caption('업무 완료');self.task_hint.setText('연결 대상을 임의 선택하지 않습니다.');self.checklist_button.show()
        else:
            self.task_label.setText('출고를 선택해 주세요.');self.complete_button.set_caption('업무 완료');self.task_hint.clear()
        self.position_label.setText(str(max(0,self.position+1))+' / '+str(len(self.identities))+' 출고 · 수동 이동')
        self.previous.setEnabled(self.position>0);self.next.setEnabled(0<=self.position<len(self.identities)-1)

    def saved(self):
        self.record=self.store.get(self.record.id);self.refresh_list();self.update_actions()

    def complete(self):
        if self.current_task is None or not self.complete_button.isEnabled():return
        try:
            base=self.panel.record if self.panel is not None else self.record
            self.record=complete_task(self.store,base,self.current_task.id,self.category.currentData())
            if self.panel is not None:self.panel.reload()
            self.refresh_list();self.update_actions();self.notify('선택한 업무만 완료했습니다. 증빙 확인·다음 이동은 자동 실행하지 않았습니다.')
        except ShippingError as exc:self.notify(str(exc));self.complete_button.setEnabled(False)

    def ocr_changed(self):
        if self._switching or self._closing:return
        try:
            if self.panel is not None:self.panel.reload()
            self.refresh_list();self.update_actions()
        except ShippingError as exc:self.notify(str(exc));self.confirm_button.setEnabled(False)

    def retry(self):
        if self.ocr is None or self.file_choice.currentData() is None or not self.may_leave():return
        if self.panel is not None:self.panel.note.clear()
        self.ocr.enqueue([self.file_choice.currentData()]);self.update_actions()

    def stop(self):
        if self.ocr is not None:self.ocr.cancel()

    def reload_current(self):
        if self.position<0:return
        selected=self.panel.identifier if self.panel is not None else self.file_choice.currentData() or getattr(self,'_missing_file_id',None)
        if self.may_leave():
            self.show_record(self.position,required_file=selected)
            self._rechecked_identity=self.review_identity();self.update_recheck_notice()
            self.notify('최신 자료를 다시 열었습니다. OCR 실행·내용 확인 저장·업무 완료·다음 이동은 하지 않았습니다.' if self.panel is not None else
                        '선택한 증빙을 현재 목록에서 열 수 없습니다. 다른 증빙을 자동 선택하지 않았습니다. 증빙 첨부·관리에서 확인해 주세요.')

    def open_manager(self):
        if self.record is None or not self.may_leave():return
        if self.panel is not None:self.panel.note.clear()
        from proof_ui import ProofDialog
        try:
            self.manager=ProofDialog(self.store,self.store.get(self.record.id),self.category.currentData(),self)
            self.manager.complete_button.hide()  # Queue's explicit named completion remains the sole footer action.
            self.manager.exec()
        except ShippingError as exc:self.notify(str(exc))
        finally:
            if self.manager is not None:self.manager.deleteLater();self.manager=None
            self.show_record(self.position)

    def show_checklist(self):
        if self.record is None or not self.may_leave():return
        if self.panel is not None:self.panel.note.clear()
        from shipping_ui import ShipmentEditor
        try:
            self.manager=ShipmentEditor(self.store,self.store.get(self.record.id),self)
            index=next(i for i in range(self.manager.tabs.count()) if self.manager.tabs.tabText(i)=='체크리스트')
            self.manager.tabs.setCurrentIndex(index);self.manager.exec()
        except ShippingError as exc:self.notify(str(exc))
        finally:
            if self.manager is not None:self.manager.deleteLater();self.manager=None
            self.show_record(self.position)

    def reject(self):self.done(QDialog.DialogCode.Rejected)

    def done(self,result):
        if self._closing:return
        if self.manager is not None and self.manager.isVisible():
            self.manager.reject()
            if self.manager.isVisible():return
        if not self.may_leave():return
        self._closing=True;self.remove_panel();super().done(result)
