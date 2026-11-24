"""Local proof originals, isolated OCR jobs and explicit human review."""
from copy import deepcopy
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QTableWidget,QTableWidgetItem,
    QHeaderView,QAbstractItemView,QFileDialog,QMessageBox,QCheckBox,QSpinBox,QListWidget,QListWidgetItem,QDialogButtonBox)
from shipping_store import ShippingError
from shipping_ui import plain_label,button,combo
from proof_files import KINDS,PALLETS,ProofFile,load as load_file,export
from request_document import BytesDocument,RequestError
import proof_storage as storage
from proof_ocr import ProofOCR
from ui_layout import FlowLayout
from uni_data import proof_review
from proof_actions import complete_task,connected_tasks


class ProofViewer(QDialog):
    def __init__(self,file,parent=None):
        super().__init__(parent);self.document=None;self.setWindowTitle('보관 증빙 · '+file.name)
        area=self.screen().availableGeometry();self.resize(min(1000,area.width()-32),min(780,area.height()-48))
        layout=QVBoxLayout(self);layout.addWidget(plain_label(file.name+' · 보관한 원본을 표시합니다. OCR은 실행하지 않습니다.'))
        from ocr_view import PageView
        self.view=PageView();self.view.setAccessibleName('첨부 증빙 원본 이미지');layout.addWidget(self.view,1)
        row=QHBoxLayout();self.page=QSpinBox();self.page.setAccessibleName('증빙 페이지')
        row.addWidget(plain_label('페이지'));row.addWidget(self.page)
        row.addWidget(button('−',lambda:self.view.zoom(.8)));row.addWidget(button('+',lambda:self.view.zoom(1.25)))
        row.addWidget(button('화면에 맞춤',self.view.fit_page));row.addStretch();row.addWidget(button('닫기',self.reject));layout.addLayout(row)
        self.error=plain_label();layout.addWidget(self.error)
        try:
            self.document=BytesDocument(file.data,file.name)
            self.page.setRange(1,self.document.count);self.page.valueChanged.connect(self.render);self.render()
        except Exception:
            if self.document is not None:self.document.close();self.document=None
            raise

        from auxiliary_design import common_owner,apply
        if common_owner(parent)is not None:apply(self)

    def render(self,*_):
        try:
            image=self.document.render(self.page.value()-1).convert('RGB');data=image.tobytes()
            self.view.set_page(QImage(data,image.width,image.height,image.width*3,QImage.Format.Format_RGB888).copy(),[])
            self.error.setText('')
        except Exception:
            self.error.setText('이 페이지를 표시하지 못했습니다. 보관한 원본은 유지됩니다. 원본 내보내기로 확인해 주세요.')

    def done(self,result):
        if self.document is not None:self.document.close();self.document=None
        super().done(result)


class ProofDialog(QDialog):
    def __init__(self,store,record,category,parent=None,*,task_id=None,on_saved=None,ocr_factory=None):
        super().__init__(parent)
        from uni_ui.widgets import inherit_workspace_palette
        inherit_workspace_palette(self,parent)
        if category not in ('receipt','slip'):raise ShippingError('증빙 업무를 다시 선택해 주세요.')
        if task_id is None:
            candidates=connected_tasks(store,record,category)
            if len(candidates)==1:task_id=candidates[0].id
        self.store=store;self.record=deepcopy(record);self.category=category;self.task_id=task_id;self.on_saved=on_saved;self.viewer=None;self.source_picker=None;self.review_dialog=None;self.rows=[];self._closing=False
        self.review_states={};self.current_task=None
        self.setWindowTitle('영수증·인수증·거래명세서 증빙' if category=='receipt' else '파레트 전표 증빙')
        self.setMinimumSize(560,380);area=self.screen().availableGeometry();self.resize(min(950,area.width()-32),min(680,area.height()-48))
        layout=QVBoxLayout(self);layout.addWidget(plain_label((record.customer or '거래처 미확인')+' · 파일 첨부·삭제·복원은 즉시 저장됩니다. 원본 요청서와는 별도로 보관합니다.'))
        self.pallet=combo(PALLETS,storage.context(store,record)['pallet'])
        self.revision=storage.context(store,record)['revision'];self.saved_pallet=self.pallet.currentData()
        if category=='slip':
            row=QHBoxLayout();row.addWidget(plain_label('파레트 출고'));row.addWidget(self.pallet,1)
            self.pallet_save=button('구분 저장',self.save_pallet);row.addWidget(self.pallet_save);layout.addLayout(row)
            layout.addWidget(plain_label('직접 선택합니다. 있음: 전표 첨부 필수 / 없음: 전표 첨부 불필요 / 미확인: 완료 전 선택 필요'))
        self.kind=combo({k:v for k,v in KINDS.items() if (k=='pallet_slip')==(category=='slip')},'pallet_slip' if category=='slip' else 'receipt')
        from uni_ui.design import field_label
        self.kind_caption=field_label('증빙 종류',self.kind,required=True)
        tools=FlowLayout();tools.addWidget(self.kind_caption);tools.addWidget(self.kind);self.add_button=button('파일 첨부',self.add_files);tools.addWidget(self.add_button)
        self.source_button=button('보관 원본에서 선택',self.add_stored);self.source_button.setEnabled(store.has_request(record.id));tools.addWidget(self.source_button)
        self.deleted=QCheckBox('삭제한 증빙도 보기');self.deleted.toggled.connect(self.refresh);tools.addWidget(self.deleted);layout.addLayout(tools)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['종류','파일','첨부 시각','보관 상태','OCR · 사용자 확인'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide();self.table.itemDoubleClicked.connect(lambda *_:self.open_file());layout.addWidget(self.table,1)
        actions=FlowLayout();self.open_button=button('원본 보기',self.open_file);self.export_button=button('원본 내보내기',self.export_file)
        self.remove_button=button('삭제 · 복원',self.remove_or_restore)
        self.review_button=button('OCR 대조 · 검수',self.open_review)
        self.retry_button=button('다시 OCR',self.retry_ocr);self.stop_button=button('OCR 중지',self.stop_ocr)
        for b in (self.open_button,self.export_button,self.remove_button,self.review_button,self.retry_button,self.stop_button):actions.addWidget(b)
        layout.addLayout(actions)
        self.error=plain_label()
        self.error.setStyleSheet('color:'+(self.property('ownedNoticeColor') or '#b42318')+';');layout.addWidget(self.error)
        self.status=plain_label();layout.addWidget(self.status)
        self.table.itemSelectionChanged.connect(self.render_status)
        bottom=QHBoxLayout();bottom.addStretch();self.complete_button=button('증빙 확인 후 업무 완료',self.complete)
        self.complete_button.setVisible(task_id is not None);bottom.addWidget(self.complete_button);bottom.addWidget(button('닫기',self.reject));layout.addLayout(bottom)
        self.ocr=(ocr_factory or ProofOCR)(store,record.id,self)
        self.ocr.changed.connect(self.ocr_changed);self.ocr.progress.connect(self.status.setText)
        self.ocr.idle.connect(self.refresh)
        from auxiliary_design import common_owner,manager
        if common_owner(parent)is not None:manager(self)
        self.refresh()

    def changed(self):
        if self.on_saved:self.on_saved(self.record.id)
        self.record=self.store.get(self.record.id)

    def refresh(self,*_):
        try:
            selected=self.rows[self.table.currentRow()]['id'] if 0<=self.table.currentRow()<len(self.rows) else None
            heads=proof_review.statuses(self.store,self.record.id)
            self.review_states=heads
            self.rows=[r for r in storage.listing(self.store,self.record.id,deleted=self.deleted.isChecked()) if (r['kind']=='pallet_slip')==(self.category=='slip')]
            self.table.setRowCount(len(self.rows))
            for n,r in enumerate(self.rows):
                for col,value in enumerate((KINDS.get(r['kind'],'종류 확인 필요'),r['name'],r['created_at'].replace('T',' ')[:19],'삭제됨 · 복원 가능' if r['deleted_at'] else '보관 중',self.review_caption(heads.get(r['id'],{})))):
                    cell=QTableWidgetItem(value);cell.setToolTip(value);self.table.setItem(n,col,cell)
            if self.rows:self.table.selectRow(next((i for i,r in enumerate(self.rows) if r['id']==selected),0))
            self.stop_button.setEnabled(self.ocr.running)
            task=next((t for t in self.store.get(self.record.id).tasks if t.id==self.task_id),None)
            self.current_task=task
            self.complete_button.setEnabled(bool(task and task.state!='done' and not task.excluded))
            self.render_status()
        except ShippingError as exc:self.error.setText(str(exc))

    def render_status(self):
        row=self.table.currentRow()
        selected=self.rows[row] if 0<=row<len(self.rows) else None
        state=('삭제된 증빙 · 복원 후 확인할 수 있습니다.' if selected and selected['deleted_at'] else
               self.review_caption(self.review_states.get(selected['id'],{})) if selected else '증빙 파일을 첨부하거나 선택해 주세요.')
        task=self.current_task
        if task is None:
            guidance='연결할 업무가 없거나 여러 개입니다. 체크리스트의 해당 업무에서 증빙을 열어 완료해 주세요.'
        elif task.state=='done':
            guidance=task.title+' 완료 기록은 보존됩니다. 증빙 확인만으로 완료 상태를 바꾸지 않습니다.'
        else:
            guidance=task.title+'는 자동 완료하지 않습니다. 원본을 확인한 뒤 아래 ‘증빙 확인 후 업무 완료’를 눌러 주세요.'
        self.status.setText(state+'\n'+guidance)

    def notify(self,message):
        self.error.clear()
        self.status.setText(message)

    def selected(self):
        n=self.table.currentRow()
        if n<0 or n>=len(self.rows):raise ShippingError('증빙 파일을 먼저 선택해 주세요.')
        return self.rows[n]

    def save_pallet(self):
        try:
            self.revision=storage.set_pallet(self.store,self.record,self.pallet.currentData(),self.revision)
            self.saved_pallet=self.pallet.currentData();self.changed();self.notify('파레트 출고 구분을 저장했습니다. 기존 완료 기록은 유지합니다.')
        except ShippingError as exc:self.error.setText(str(exc))

    def add_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,'증빙 파일 첨부','','증빙 문서 (*.pdf *.jpg *.jpeg *.png)')
        if not paths:return
        try:
            files=tuple(load_file(p) for p in paths)
            ids=storage.add(self.store,self.record,self.kind.currentData(),files)
            self.changed();self.refresh();self.notify(f'증빙 {len(files)}개를 보관했습니다. 닫으면 진행 중인 OCR은 중지되며 원본은 유지됩니다.');self.ocr.enqueue(ids)
        except (ShippingError,MemoryError) as exc:self.error.setText(str(exc) if isinstance(exc,ShippingError) else '메모리가 부족해 첨부하지 않았습니다. 기존 자료는 유지됩니다.')

    def open_file(self):
        try:
            row=self.selected();file=storage.load(self.store,self.record.id,row['id'])
            self.viewer=ProofViewer(file,self);self.viewer.exec()
        except ShippingError as exc:self.error.setText(str(exc))
        finally:
            if self.viewer is not None:self.viewer.deleteLater();self.viewer=None

    def add_stored(self):
        try:
            archive=self.store.request_evidence(self.record.id)
            if archive is None:raise ShippingError('보관한 원본 요청서가 없습니다. 파일 첨부를 이용해 주세요.')
            sources=archive['packet'].sources
            picker=QDialog(self);picker.setWindowTitle('보관 원본을 증빙으로 첨부');picker.resize(600,360)
            self.source_picker=picker
            layout=QVBoxLayout(picker);layout.addWidget(plain_label('원본을 직접 선택해 '+KINDS[self.kind.currentData()]+' 증빙으로 연결합니다. 요청서 원본은 그대로 유지됩니다.'))
            listing=QListWidget();listing.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);layout.addWidget(listing,1)
            for i,source in enumerate(sources):
                item=QListWidgetItem(source.name);item.setData(Qt.ItemDataRole.UserRole,i);item.setToolTip(source.name);listing.addItem(item)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
            buttons.button(QDialogButtonBox.StandardButton.Ok).setText('선택 원본 첨부');buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('취소')
            buttons.accepted.connect(picker.accept);buttons.rejected.connect(picker.reject);layout.addWidget(buttons)
            try:
                if picker.exec()!=QDialog.DialogCode.Accepted:return
                selected=[sources[item.data(Qt.ItemDataRole.UserRole)] for item in listing.selectedItems()]
                if not selected:raise ShippingError('증빙으로 연결할 보관 원본을 선택해 주세요.')
                ids=storage.add(self.store,self.record,self.kind.currentData(),[ProofFile(s.name,s.media_type,s.data,s.sha256) for s in selected])
                self.changed();self.refresh();self.notify('선택 원본을 증빙으로 보관하고 OCR을 시작합니다. 원본 요청서는 유지됩니다.');self.ocr.enqueue(ids)
            finally:picker.deleteLater();self.source_picker=None
        except ShippingError as exc:self.error.setText(str(exc))

    def export_file(self):
        try:
            row=self.selected();file=storage.load(self.store,self.record.id,row['id'])
            path,_=QFileDialog.getSaveFileName(self,'증빙 원본 내보내기',file.name,'원본과 같은 형식의 새 파일명 (*)')
            if path:export(file,path);self.notify('보관한 원본을 새 파일로 내보냈습니다.')
        except ShippingError as exc:self.error.setText(str(exc))

    def remove_or_restore(self):
        try:
            row=self.selected();restore=bool(row['deleted_at'])
            if not restore:
                box=QMessageBox(self);box.setWindowTitle('증빙 삭제');box.setTextFormat(Qt.TextFormat.PlainText)
                box.setText('이 증빙을 목록에서 삭제할까요? 원본은 보존하며 삭제 목록에서 복원할 수 있습니다.\n'+row['name'])
                yes=box.addButton('삭제',QMessageBox.ButtonRole.AcceptRole);cancel=box.addButton('취소',QMessageBox.ButtonRole.RejectRole)
                box.setDefaultButton(cancel);box.setEscapeButton(cancel);box.exec()
                if box.clickedButton() is not yes:return
            storage.trash(self.store,self.record,row['id'],row['revision'],restore=restore)
            self.changed();self.refresh();self.notify('증빙을 복원했습니다.' if restore else '삭제 목록으로 이동했습니다. 원본은 보존됩니다.')
        except ShippingError as exc:self.error.setText(str(exc))

    def complete(self):
        try:
            if self.category=='slip' and self.pallet.currentData()!=self.saved_pallet:
                self.error.setText('파레트 출고 구분을 먼저 저장해 주세요.');return
            self.record=complete_task(self.store,self.record,self.task_id,self.category);self.changed();self.accept()
        except ShippingError as exc:self.error.setText(str(exc))

    def reject(self):
        if self.review_dialog is not None and self.review_dialog.isVisible():
            self.review_dialog.reject()
            if self.review_dialog.isVisible():return
        if self.viewer is not None and self.viewer.isVisible():self.viewer.reject()
        if self.source_picker is not None and self.source_picker.isVisible():self.source_picker.reject()
        if self.category=='slip' and self.pallet.currentData()!=self.saved_pallet:
            if QMessageBox.question(self,'구분 미저장','저장하지 않은 파레트 구분을 버리고 닫을까요? 첨부한 증빙은 이미 보관됐습니다.',QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Discard:return
        super().reject()


    @staticmethod
    def review_caption(data):
        if data.get('verified_at'):return '사용자 확인 완료'
        state=data.get('state')
        return {'pending':'인식 대기 · 확인 필요','processing':'인식 진행/이전 작업 중단 · 확인 필요',
                'failed':'OCR 실패 · 원본 직접 확인 가능','cancelled':'OCR 중지 · 확인 필요',
                'stale':'자료 변경 · 재확인 필요','ready':data.get('outcome') or '확인 필요'}.get(state,'확인 필요')

    def ocr_changed(self):
        if self._closing:return
        self.changed();self.refresh()
        if self.review_dialog is not None:self.review_dialog.panel.reload()

    def stop_ocr(self):
        self.ocr.cancel()

    def retry_ocr(self):
        try:
            row=self.selected()
            if row['deleted_at']:raise ShippingError('삭제한 증빙은 복원한 뒤 인식해 주세요.')
            self.ocr.enqueue([row['id']])
        except ShippingError as exc:self.error.setText(str(exc))

    def open_review(self):
        try:
            row=self.selected()
            if row['deleted_at']:raise ShippingError('삭제한 증빙은 복원한 뒤 검수해 주세요.')
            from proof_review_ui import ProofReviewDialog
            self.review_dialog=ProofReviewDialog(self.store,self.record.id,row['id'],self)
            self.review_dialog.exec();self.changed();self.refresh()
        except (ShippingError,RequestError,MemoryError):self.error.setText('증빙 검수를 열지 못했습니다. 원본은 유지됩니다. 다시 열거나 원본을 내보내 확인해 주세요.')
        finally:
            if self.review_dialog is not None:self.review_dialog.deleteLater();self.review_dialog=None

    def done(self,result):
        self._closing=True
        if not self.ocr.shutdown():
            self._closing=False;self.error.setText('OCR 작업을 중지하는 중입니다. 원본은 보관됐습니다. 잠시 후 닫아 주세요.');return
        super().done(result)
