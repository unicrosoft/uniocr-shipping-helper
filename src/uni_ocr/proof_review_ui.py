"""Human-facing proof comparison. Original OCR and shipment values are read-only."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QSplitter,QWidget,QTabWidget,
    QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QPlainTextEdit,QSpinBox,QMessageBox,QComboBox)
from shipping_ui import plain_label,button
from shipping_store import ShippingError
from request_document import BytesDocument,read_words
from ocr_view import PageView
from preview_text import PreviewText
from clipboard_output import TextClipboardMixin
from core import selection_text
import _uni_data_library
from uni_data import proof_review


class ProofReviewPanel(TextClipboardMixin,QWidget):
    copy_status=Signal(str)
    confirmed=Signal()
    message=Signal(str)
    review_state_changed=Signal()

    def __init__(self,store,shipment_id,identifier,parent=None):
        super().__init__(parent)
        from uni_ui.widgets import inherit_workspace_palette
        inherit_workspace_palette(self,parent)
        self.store=store;self.shipment_id=shipment_id;self.identifier=identifier
        self.document=None;self.data=None;self.record=None;self.closing=False;self.copy_generation=0;self.fields=[]
        self.displayed_run=None;self.refresh_reason=''  # Presentation only; storage remains authoritative.
        self.setMinimumSize(0,0)
        layout=QVBoxLayout(self)
        layout.addWidget(plain_label('인식되지 않은 항목은 확인 필요로 남깁니다. 원문·출고 정보와 체크리스트를 자동 변경하지 않습니다.'))
        splitter=QSplitter();layout.addWidget(splitter,1)
        original=QWidget();left=QVBoxLayout(original);left.setContentsMargins(0,0,0,0)
        self.view=PageView();self.view.setAccessibleName('증빙 원본과 인식 단어')
        self.view.copy_requested.connect(self.copy_text)
        left.addWidget(self.view,1)
        controls=QHBoxLayout();self.page=QSpinBox();self.page.setAccessibleName('검수 증빙 페이지')
        controls.addWidget(plain_label('쪽'));controls.addWidget(self.page)
        controls.addWidget(button('−',lambda:self.view.zoom(.8)));controls.addWidget(button('+',lambda:self.view.zoom(1.25)))
        controls.addWidget(button('화면에 맞춤',self.view.fit_page));controls.addStretch();left.addLayout(controls)
        splitter.addWidget(original)
        right=QWidget();column=QVBoxLayout(right);column.setContentsMargins(0,0,0,0)
        self.caption=plain_label();column.addWidget(self.caption)
        self.run_choice=QComboBox();self.run_choice.setAccessibleName('현재 또는 이전 증빙 OCR 결과')
        self.run_choice.currentIndexChanged.connect(self.choose_run);column.addWidget(self.run_choice)
        tabs=QTabWidget();column.addWidget(tabs,1)
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['항목','증빙 OCR','출고 기록','대조'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.verticalHeader().hide()
        self.table.cellClicked.connect(self.focus_source)
        tabs.addTab(self.table,'대조 결과')
        self.raw=PreviewText(self.copy_text,self.copy_selection);self.raw.setAccessibleName('보존된 증빙 OCR 원문')
        tabs.addTab(self.raw,'OCR 원문')
        self.history=QPlainTextEdit();self.history.setReadOnly(True);tabs.addTab(self.history,'검수 이력')
        self.gaps=plain_label();column.addWidget(self.gaps)
        self.reload_button=button('최신 내용 다시 확인',self.request_reload);column.addWidget(self.reload_button)
        column.addWidget(plain_label('검수 메모 · 선택 입력'))
        self.note=QPlainTextEdit();self.note.setMaximumHeight(70);self.note.setAccessibleName('증빙 검수 메모');column.addWidget(self.note)
        splitter.addWidget(right);splitter.setSizes([550,650])
        self.status=plain_label();layout.addWidget(self.status)
        self.toast_timer=QTimer(self);self.toast_timer.setSingleShot(True)
        # The owning dialog places this one button outside its scrollable body.
        self.confirm_button=button('내용 확인 저장',self.confirm);self.confirm_button.setParent(self)
        file=proof_review.original(store,shipment_id,identifier)
        self.document=BytesDocument(file.data,file.name)
        self.page.setRange(1,self.document.count);self.page.valueChanged.connect(self.render)
        from auxiliary_design import common_owner,review_panel
        if common_owner(parent)is not None:review_panel(self)
        self.reload()

    def copy_selection(self):
        text=self.view.selected_text()
        if text:self.copy_text(text)

    @property
    def dirty(self):return bool(self.note.toPlainText())

    def may_leave(self):
        return not self.dirty or QMessageBox.question(self,'검수 메모 미저장',
            '저장하지 않은 검수 메모를 버리고 이동하거나 닫을까요? 취소하면 입력과 현재 원본을 유지합니다.',
            QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)==QMessageBox.StandardButton.Discard

    def notify(self,text):
        self.status.setText(text);self.message.emit(text)

    def choose_run(self,*_):
        selected=self.run_choice.currentData()
        if selected==self.displayed_run:return
        if not self.may_leave():
            self.run_choice.blockSignals(True);self.run_choice.setCurrentIndex(max(0,self.run_choice.findData(self.displayed_run)));self.run_choice.blockSignals(False)
            return
        self.note.clear();self.displayed_run=selected;self.reload()

    def request_reload(self):
        if not self.may_leave():return
        self.note.clear();self.reload()

    def reload(self,*_,allow_changed=False):
        try:
            record=self.store.get(self.shipment_id)
            selected=self.displayed_run
            data=proof_review.read(self.store,self.shipment_id,self.identifier,run_id=selected)
            identity=lambda value:tuple(value[k] for k in ('run_id','expected_key','file_revision','state','historical'))
            if not allow_changed and self.data is not None and self.dirty and identity(self.data)!=identity(data):
                self.refresh_reason='changed'
                self.notify('검수 중 자료가 바뀌었습니다. 메모는 유지합니다. 최신 내용 다시 확인을 눌러 주세요.')
                self.confirm_button.setEnabled(False);return
            self.record=record;self.data=data;self.refresh_reason=''
            self.run_choice.blockSignals(True);self.run_choice.clear();self.run_choice.addItem('현재 결과',None)
            for run in self.data['runs']:
                if run['id']!=self.data['latest_run_id']:
                    self.run_choice.addItem('이전 OCR · '+run['created_at'][:19]+' · '+{'ready':'인식 결과','failed':'실패','cancelled':'중지','processing':'미완료'}[run['state']],run['id'])
            self.run_choice.setCurrentIndex(max(0,self.run_choice.findData(selected)));self.run_choice.blockSignals(False)
            comparison=self.data['comparison']
            self.fields=comparison['fields'] if comparison else []
            self.caption.setText(('사용자 확인 완료 · '+self.data['verified_at'] if self.data['verified_at'] else
                                  '대조: '+comparison['state'] if comparison else 'OCR 결과 없음 · 원본 직접 확인 가능')+
                                 (' · 출고 정보 변경으로 재확인 필요' if self.data['state']=='stale' else ''))
            if self.data['historical']:self.caption.setText('이전 OCR 결과 · 현재 출고 자료와 비교 표시 · 확인 저장은 현재 결과에서 합니다.')
            self.confirm_button.setEnabled(self.data['state']!='processing' and not self.data['historical'])
            self.table.setRowCount(len(self.fields))
            dark=self.palette().window().color().lightness()<128
            for row,field in enumerate(self.fields):
                for col,value in enumerate((field['field'],field['actual'],field['expected'] or '미확인',field['state'])):
                    cell=QTableWidgetItem(value);cell.setToolTip(field['reason']+'\n'+str(field['page']+1)+'쪽 · '+field['source'])
                    if field['state']!='일치':
                        cell.setBackground(QColor('#61451b' if dark else '#FFF3C4'))
                        cell.setForeground(QColor('#fff4ce' if dark else '#503b13'))
                    self.table.setItem(row,col,cell)
            raw=self.data['raw']
            self.raw.setPlainText('\n\n'.join(selection_text(read_words(p['words'])) for p in raw['pages']) if raw else '')
            self.history.setPlainText('\n'.join(x['at']+' · '+x['action']+(' · '+x['note'] if x['note'] else '') for x in self.data['events']))
            self.gaps.setText('확인 필요: '+' · '.join(comparison['missing']) if comparison and comparison['missing'] else
                              '날짜는 문서 일자와 예정일의 의미가 다를 수 있습니다. 원본을 확인해 주세요.')
            self.render()
        except ShippingError as exc:
            self.refresh_reason='read_error';self.notify(str(exc));self.confirm_button.setEnabled(False)
        finally:self.review_state_changed.emit()

    def render(self,*_):
        if self.document is None:return
        try:
            index=self.page.value()-1;image=self.document.render(index).convert('RGB');data=image.tobytes()
            raw=self.data['raw'] if self.data else None
            words=read_words(raw['pages'][index]['words']) if raw and index<len(raw['pages']) else ()
            self.view.set_page(QImage(data,image.width,image.height,image.width*3,QImage.Format.Format_RGB888).copy(),words)
        except Exception:
            self.notify('이 페이지를 표시하지 못했습니다. 첨부 원본은 유지됩니다. 원본 내보내기로 확인해 주세요.')

    def focus_source(self,row,column):
        if not 0<=row<len(self.fields):return
        field=self.fields[row];self.page.setValue(field['page']+1)
        lines=set(field.get('lines',[field['line']]))
        self.view.select([i for i,w in enumerate(self.view.words) if w.line in lines])

    def confirm(self):
        if self.data is None or not self.confirm_button.isEnabled():return
        comparison=self.data['comparison']
        if comparison is None or comparison['state']!='일치':
            answer=QMessageBox.question(self,'증빙 직접 확인','불일치·확인 필요 항목 또는 OCR 미인식 내용까지 원본으로 확인했나요?\n출고 기록과 OCR 원문은 그대로 두고 사용자 확인 이력을 저장합니다.',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:return
        try:
            proof_review.confirm(self.store,self.record,self.identifier,expected=self.data['expected_key'],run=self.data['run_id'],
                                 revision=self.data['file_revision'],note=self.note.toPlainText())
            self.note.clear();self.reload();self.notify('사용자 확인을 저장했습니다. 업무 체크리스트는 자동 완료하지 않습니다.');self.confirmed.emit()
        except ShippingError as exc:
            self.refresh_reason='save_error';self.notify(str(exc));self.confirm_button.setEnabled(False)
            self.review_state_changed.emit()

    def dispose(self):
        self.closing=True
        if self.document is not None:self.document.close();self.document=None


class ProofReviewDialog(QDialog):
    """Existing single-file entry point, sharing the same review panel and guards."""
    def __init__(self,store,shipment_id,identifier,parent=None):
        super().__init__(parent)
        self.setWindowTitle('증빙 원본 · OCR 대조 · 사용자 확인')
        area=self.screen().availableGeometry();self.resize(min(1200,area.width()-32),min(820,area.height()-48))
        self.setMinimumSize(600,400)
        layout=QVBoxLayout(self)
        self.panel=ProofReviewPanel(store,shipment_id,identifier,self);layout.addWidget(self.panel,1)
        actions=QHBoxLayout();actions.addStretch();actions.addWidget(self.panel.confirm_button)
        actions.addWidget(button('닫기',self.reject));layout.addLayout(actions)
        from auxiliary_design import common_owner,review_dialog
        if common_owner(parent)is not None:review_dialog(self)

    def __getattr__(self,name):
        panel=self.__dict__.get('panel')
        if panel is not None and hasattr(panel,name):return getattr(panel,name)
        raise AttributeError(name)

    focus_source=ProofReviewPanel.focus_source

    def reload(self,*_):
        # Keep the existing explicit single-file reload API: show fresh data,
        # retaining its draft. Background OCR refresh uses the guarded panel API.
        self.panel.reload(allow_changed=True)

    def reject(self):
        if not self.panel.may_leave():return
        super().reject()

    def done(self,result):
        self.panel.dispose();super().done(result)
