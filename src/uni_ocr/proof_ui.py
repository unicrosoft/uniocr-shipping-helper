"""Local supporting-document management and in-app viewing without OCR or external apps."""
from copy import deepcopy
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QTableWidget,QTableWidgetItem,
    QHeaderView,QAbstractItemView,QFileDialog,QMessageBox,QCheckBox,QSpinBox,QListWidget,QListWidgetItem,QDialogButtonBox)
from shipping_store import ShippingError
from shipping_ui import plain_label,button,combo
from proof_files import KINDS,PALLETS,ProofFile,load as load_file,export
from request_document import BytesDocument
import proof_storage as storage


class ProofViewer(QDialog):
    def __init__(self,file,parent=None):
        super().__init__(parent);self.document=None;self.setWindowTitle('보관 증빙 · '+file.name)
        area=self.screen().availableGeometry();self.resize(min(1000,area.width()-32),min(780,area.height()-48))
        layout=QVBoxLayout(self);layout.addWidget(plain_label(file.name+' · 보관한 원본을 표시합니다. OCR은 실행하지 않습니다.'))
        from app import PageView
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
    def __init__(self,store,record,category,parent=None,*,task_id=None,on_saved=None):
        super().__init__(parent)
        if category not in ('receipt','slip'):raise ShippingError('증빙 업무를 다시 선택해 주세요.')
        self.store=store;self.record=deepcopy(record);self.category=category;self.task_id=task_id;self.on_saved=on_saved;self.viewer=None;self.source_picker=None;self.rows=[]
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
        tools=QHBoxLayout();tools.addWidget(self.kind);self.add_button=button('파일 첨부',self.add_files);tools.addWidget(self.add_button)
        self.source_button=button('보관 원본에서 선택',self.add_stored);self.source_button.setEnabled(store.has_request(record.id));tools.addWidget(self.source_button)
        self.deleted=QCheckBox('삭제한 증빙도 보기');self.deleted.toggled.connect(self.refresh);tools.addWidget(self.deleted);tools.addStretch();layout.addLayout(tools)
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['종류','파일','첨부 시각','보관 상태'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide();self.table.itemDoubleClicked.connect(lambda *_:self.open_file());layout.addWidget(self.table,1)
        actions=QHBoxLayout();self.open_button=button('원본 보기',self.open_file);self.export_button=button('원본 내보내기',self.export_file)
        self.remove_button=button('삭제 · 복원',self.remove_or_restore)
        for b in (self.open_button,self.export_button,self.remove_button):actions.addWidget(b)
        actions.addStretch();layout.addLayout(actions)
        self.error=plain_label();self.error.setStyleSheet('color:#b42318;');layout.addWidget(self.error)
        self.status=plain_label();layout.addWidget(self.status)
        bottom=QHBoxLayout();bottom.addStretch();self.complete_button=button('증빙 확인 후 업무 완료',self.complete)
        self.complete_button.setVisible(task_id is not None);bottom.addWidget(self.complete_button);bottom.addWidget(button('닫기',self.reject));layout.addLayout(bottom)
        self.refresh()

    def changed(self):
        if self.on_saved:self.on_saved(self.record.id)
        self.record=self.store.get(self.record.id)

    def refresh(self,*_):
        try:
            self.rows=[r for r in storage.listing(self.store,self.record.id,deleted=self.deleted.isChecked()) if (r['kind']=='pallet_slip')==(self.category=='slip')]
            self.table.setRowCount(len(self.rows))
            for n,r in enumerate(self.rows):
                for col,value in enumerate((KINDS.get(r['kind'],'종류 확인 필요'),r['name'],r['created_at'].replace('T',' ')[:19],'삭제됨 · 복원 가능' if r['deleted_at'] else '보관 중')):
                    cell=QTableWidgetItem(value);cell.setToolTip(value);self.table.setItem(n,col,cell)
            if self.rows:self.table.selectRow(0)
            task=next((t for t in self.store.get(self.record.id).tasks if t.id==self.task_id),None)
            self.complete_button.setEnabled(bool(task and task.state!='done' and not task.excluded))
            self.status.setText('기존 완료 기록은 보존됩니다. 증빙이 없던 완료 업무를 자동 해제하지 않습니다.' if task and task.state=='done' else '첨부만으로 업무를 자동 완료하지 않습니다. 확인 후 완료해 주세요.')
        except ShippingError as exc:self.error.setText(str(exc))

    def selected(self):
        n=self.table.currentRow()
        if n<0 or n>=len(self.rows):raise ShippingError('증빙 파일을 먼저 선택해 주세요.')
        return self.rows[n]

    def save_pallet(self):
        try:
            self.revision=storage.set_pallet(self.store,self.record,self.pallet.currentData(),self.revision)
            self.saved_pallet=self.pallet.currentData();self.changed();self.error.setText('파레트 출고 구분을 저장했습니다. 기존 완료 기록은 유지합니다.')
        except ShippingError as exc:self.error.setText(str(exc))

    def add_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,'증빙 파일 첨부','','증빙 문서 (*.pdf *.jpg *.jpeg *.png)')
        if not paths:return
        try:
            files=tuple(load_file(p) for p in paths)
            storage.add(self.store,self.record,self.kind.currentData(),files)
            self.changed();self.refresh();self.error.setText(f'증빙 {len(files)}개를 원본 그대로 보관했습니다.')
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
                storage.add(self.store,self.record,self.kind.currentData(),[ProofFile(s.name,s.media_type,s.data,s.sha256) for s in selected])
                self.changed();self.refresh();self.error.setText('선택한 보관 원본을 증빙으로 첨부했습니다. 원본 요청서는 유지됩니다.')
            finally:picker.deleteLater();self.source_picker=None
        except ShippingError as exc:self.error.setText(str(exc))

    def export_file(self):
        try:
            row=self.selected();file=storage.load(self.store,self.record.id,row['id'])
            path,_=QFileDialog.getSaveFileName(self,'증빙 원본 내보내기',file.name,'원본과 같은 형식의 새 파일명 (*)')
            if path:export(file,path);self.error.setText('보관한 원본을 새 파일로 내보냈습니다.')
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
            self.changed();self.refresh();self.error.setText('증빙을 복원했습니다.' if restore else '삭제 목록으로 이동했습니다. 원본은 보존됩니다.')
        except ShippingError as exc:self.error.setText(str(exc))

    def complete(self):
        try:
            if self.category=='slip' and self.pallet.currentData()!=self.saved_pallet:
                self.error.setText('파레트 출고 구분을 먼저 저장해 주세요.');return
            record=self.store.get(self.record.id)
            if record.version!=self.record.version:raise ShippingError('출고가 변경되었습니다. 창을 다시 열어 확인해 주세요.')
            task=next((t for t in record.tasks if t.id==self.task_id and not t.excluded),None)
            if task is None:raise ShippingError('완료할 업무를 찾지 못했습니다. 출고를 다시 선택해 주세요.')
            task.state='done';self.record=self.store.save(record,'증빙 확인 후 업무 완료');self.changed();self.accept()
        except ShippingError as exc:self.error.setText(str(exc))

    def reject(self):
        if self.viewer is not None and self.viewer.isVisible():self.viewer.reject()
        if self.source_picker is not None and self.source_picker.isVisible():self.source_picker.reject()
        if self.category=='slip' and self.pallet.currentData()!=self.saved_pallet:
            if QMessageBox.question(self,'구분 미저장','저장하지 않은 파레트 구분을 버리고 닫을까요? 첨부한 증빙은 이미 보관됐습니다.',QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Discard:return
        super().reject()
