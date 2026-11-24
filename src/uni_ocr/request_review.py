"""GUI for local recognition, evidence review, explicit registration, and archive viewing."""
from dataclasses import asdict
from copy import deepcopy
from io import BytesIO
import json
import threading
from PIL import Image
from PySide6.QtCore import QObject, QThread, Signal, QDate, QTime, Qt, QTimer,Slot
from PySide6.QtGui import QKeySequence,QImage,QShortcut
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QDialog,QDialogButtonBox,
    QComboBox,QPlainTextEdit,QTabWidget,QSplitter,QTreeWidget,QTreeWidgetItem,QFileDialog,QProgressBar,QMenu,QGridLayout)
from ocr_view import PageView
from clipboard_output import capture_qimage
from core import selection_text
from shipping_store import ShippingError,STATUSES
from shipping_ui import ShipmentEditor,FIELD_LABELS,TRANSPORT,plain_label,button,combo
from request_document import build_packet,RequestError
from request_classification import classify,date_value,time_value,LABELS
from request_storage import RegistrationEvidence,export_original


class RecognitionWorker(QObject):
    ready=Signal(object)
    failed=Signal(str)
    stage=Signal(str)

    def __init__(self,inputs):
        super().__init__()
        self.inputs=inputs
        self.cancelled=threading.Event()

    def run(self):
        try:self.ready.emit(build_packet(self.inputs,cancelled=self.cancelled.is_set,progress=self.stage.emit))
        except RequestError as exc:self.failed.emit(str(exc))
        except Exception:self.failed.emit('요청서 OCR을 완료하지 못했습니다. 기존 출고와 문서는 유지됩니다. 파일과 메모리를 확인한 뒤 다시 시도해 주세요.')


class RecognitionDialog(QDialog):
    def __init__(self,inputs,parent=None):
        super().__init__(parent)
        self.setWindowTitle('요청서 로컬 OCR')
        self.setMinimumWidth(430)
        self.packet=None
        self.message=''
        self.running=True
        self.executing=False
        layout=QVBoxLayout(self)
        layout.addWidget(plain_label('선택한 문서의 모든 페이지를 읽습니다. 요청서는 OCR 후 미검토 출고로 자동 접수합니다.\n'
            '분리 대상 표는 행별로 접수하며, 발주서는 직접 입력하고 거래명세서는 증빙으로 확인합니다.'))
        self.stage=plain_label('요청서를 준비하고 있습니다…')
        layout.addWidget(self.stage)
        bar=QProgressBar();bar.setRange(0,0);layout.addWidget(bar)
        self.cancel_button=button('인식 취소',self.cancel)
        layout.addWidget(self.cancel_button)
        self.worker=RecognitionWorker(inputs)
        self.thread=QThread(self)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.stage.connect(self.stage.setText)
        self.worker.ready.connect(self.ready)
        self.worker.failed.connect(self.failed)
        self.thread.finished.connect(self.finished_work)
        self.thread.finished.connect(self.worker.deleteLater)
        from ocr_review_design import common_owner,apply_auxiliary
        if common_owner(parent) is not None:apply_auxiliary(self)
        self.thread.start()

    def exec(self):
        # The worker starts during construction. Native window preparation or
        # another event loop can deliver its completion before modal exec starts.
        # QDialog.exec resets the result, so never reopen an already finished job.
        if not self.running:return int(QDialog.DialogCode.Accepted if self.packet is not None else QDialog.DialogCode.Rejected)
        self.executing=True
        try:return super().exec()
        finally:self.executing=False

    def ready(self,packet):
        if not self.worker.cancelled.is_set():self.packet=packet
        self.thread.quit()

    def failed(self,message):
        self.message=message
        self.thread.quit()

    def finished_work(self):
        self.running=False
        # Completion may arrive while Qt is preparing the modal window, before
        # its event loop exists. Queue done so that loop receives the close.
        if self.executing:QTimer.singleShot(0,self.complete)
        else:self.complete()

    def complete(self):
        self.done(QDialog.DialogCode.Accepted if self.packet is not None else QDialog.DialogCode.Rejected)

    def cancel(self):
        self.worker.cancelled.set()
        self.packet=None
        self.message='요청서 인식을 취소했습니다. 출고와 문서는 저장하지 않았습니다.'
        self.cancel_button.setEnabled(False)
        self.stage.setText('현재 페이지 처리가 끝나면 취소합니다. 기존 작업은 유지됩니다…')

    def reject(self):
        if self.running:self.cancel()
        else:super().reject()

    def closeEvent(self,event):
        if self.running:self.cancel();event.ignore()
        else:super().closeEvent(event)


class OriginalText(QPlainTextEdit):
    def __init__(self,copy_callback,*,copy_caption='원문 복사'):
        super().__init__()
        self.setReadOnly(True)
        self.copy_callback=copy_callback
        self.copy_caption=copy_caption

    def copy(self):
        text=self.textCursor().selectedText().replace('\u2029','\n')
        if text:self.copy_callback(text)

    def keyPressEvent(self,event):
        if event.matches(QKeySequence.StandardKey.Copy):self.copy();event.accept()
        else:super().keyPressEvent(event)

    def contextMenuEvent(self,event):
        menu=QMenu(self)
        copy_action=menu.addAction(self.copy_caption,self.copy)
        copy_action.setEnabled(self.textCursor().hasSelection())
        menu.addAction('전체 선택',self.selectAll)
        menu.exec(event.globalPos())


class EvidencePane(QWidget):
    page_loaded=Signal()
    def __init__(self,packet,owner,parent=None,*,row_scope=None,dictionary=(),fit_mode='page'):
        super().__init__(parent)
        self.packet,self.owner=packet,owner
        self.initial_fit=False
        self.fit_mode=fit_mode
        self.row_focus=None
        self.page_refs=[(source,page) for source in packet.sources for page in source.pages]
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.pages=QComboBox()
        self.pages.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.pages.setMinimumContentsLength(12)
        self.pages.setMinimumWidth(0)
        for source,page in self.page_refs:self.pages.addItem(f'{source.name} · {page.index+1}/{len(source.pages)}쪽')
        self.pages.setAccessibleName('요청서 파일과 페이지')
        layout.addWidget(self.pages)
        tools=QHBoxLayout()
        # Parent before adding controls: PySide 6.12 otherwise retains temporary
        # widget references that can be traversed while this row is destroyed.
        layout.addLayout(tools)
        self.mode=combo({0:'검수에 사용한 OCR',1:'처음 OCR'},0)
        tools.addWidget(self.mode,1)
        self.view=PageView()
        self.original_copy_shortcut=QShortcut(QKeySequence(QKeySequence.StandardKey.Copy),self.view)
        self.original_copy_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.original_copy_shortcut.activated.connect(lambda:self.copy_text(self.view.selected_text()))
        tools.addWidget(button('−',lambda:self.view.zoom(1/1.2)))
        tools.addWidget(button('+',lambda:self.view.zoom(1.2)))
        tools.addWidget(button('맞춤',self.view.fit_page))
        self.tabs=QTabWidget()
        self.tabs.addTab(self.view,'원본 위 글자 선택')
        self.text=OriginalText(self.copy_text)
        self.tabs.addTab(self.text,'OCR 원문')
        layout.addWidget(self.tabs,1)
        self.copy_button=button('선택 원문 복사',self.copy_selection)
        layout.addWidget(self.copy_button)
        self.notice=plain_label('더블클릭·드래그/Ctrl+C로 OCR 원문을 복사할 수 있습니다.')
        layout.addWidget(self.notice)
        self.view.copy_requested.connect(self.copy_text)
        owner.copy_status.connect(self.notice.setText)
        if row_scope is not None:
            from request_row_focus import RowFocus
            self.row_focus=RowFocus(self,row_scope,dictionary)
            if self.row_focus.target_index is not None:self.pages.setCurrentIndex(self.row_focus.target_index)
        self.pages.currentIndexChanged.connect(self.show_page)
        self.mode.currentIndexChanged.connect(self.show_page)
        self.show_page()

    def showEvent(self,event):
        super().showEvent(event)
        if not self.initial_fit:
            self.initial_fit=True
            QTimer.singleShot(0,self.initial_position)

    def initial_position(self):
        if self.row_focus and self.row_focus.location:self.row_focus.center()
        else:self.fit_document()

    def fit_document(self):
        if self.fit_mode=='page':self.view.fit_page();return
        rect=self.view.sceneRect()
        if rect.isEmpty():return
        scale=max(1,self.view.viewport().width()-20)/rect.width()
        self.view.resetTransform();self.view.scale(scale,scale)
        self.view.centerOn(rect.center().x(),self.view.mapToScene(self.view.viewport().rect().center()).y())
        self.view.zoom_changed.emit(round(scale*100))

    def show_page(self):
        if self.row_focus:self.row_focus.before_page()
        source,page=self.page_refs[self.pages.currentIndex()]
        words=page.original_words if self.mode.currentData()==1 else page.words
        try:
            with Image.open(BytesIO(page.image)) as image:qimage=capture_qimage(image.convert('RGB'))
        except (OSError,ValueError,MemoryError):
            blank=QImage(1,1,QImage.Format.Format_RGB888);blank.fill(Qt.GlobalColor.white)
            self.view.set_page(blank,[])
            if self.row_focus:self.row_focus.page_failed()
            self.text.clear();self.copy_button.setEnabled(False)
            self.notice.setText('페이지 이미지를 표시하지 못했습니다. 기존 보관 자료는 변경하지 않았습니다. 메모리와 정상 백업을 확인해 주세요.')
            self.page_loaded.emit()
            return
        self.copy_button.setEnabled(True)
        self.view.set_page(qimage,list(words))
        if self.fit_mode=='width':self.fit_document()
        self.text.setPlainText(selection_text(words))
        self.pages.setToolTip(source.name)
        if self.row_focus:self.row_focus.page_loaded()
        self.page_loaded.emit()

    def selection(self):
        source,page=self.page_refs[self.pages.currentIndex()]
        if self.tabs.currentIndex()==0:
            text=self.view.selected_text()
            indices=sorted(self.view.selected)
        else:
            text=self.text.textCursor().selectedText().replace('\u2029','\n')
            indices=None
        return text,{'source_id':source.id,'page':page.index,'version':'initial' if self.mode.currentData()==1 else 'used',
                     'word_indices':indices,'text':text}

    def copy_text(self,text):
        if text:self.owner.copy_text(text)

    def copy_selection(self):self.copy_text(self.selection()[0])


class RequestReview(ShipmentEditor):
    def create_tabs(self):
        from ocr_review_design import ReviewTabs
        return ReviewTabs()

    def __init__(self,store,packet,owner, *, record=None, archive=None,automatic=False):
        self.packet=packet
        self.automatic=automatic
        self.existing=record is not None
        if self.existing:
            from request_intake import restore_classification
            self.classification=restore_classification(archive['classification'],record)
        else:self.classification=classify(packet,store.dictionary_entries())
        self.classification_source=deepcopy(archive['classification'] if archive else self.classification.evidence())
        from destination_review import prepare
        prepare(self)
        intake=store.intake(record.id) if record else None
        self.assignments=deepcopy(archive.get('assignments',[])) if archive else []
        if intake:
            latest=json.loads(intake['assignments_json'])
            # New reviews carry the registration prefix; older reviews stored
            # only subsequent assignments. Preserve repeated explicit actions.
            self.assignments=(latest if latest[:len(self.assignments)]==self.assignments
                              else self.assignments+latest)
        self.dictionary_dialog=None
        self.destination_dialog=None
        super().__init__(store,self.classification.record,owner,grouped=False,customer_required=False)
        proposed=self.classification_source.get('proposed',{})
        filled=sum(bool(proposed.get(key)) and not (key=='transport' and proposed.get(key)=='unknown') for key in LABELS if not key.startswith('item_'))
        self.intro.setText(f'최초 자동 입력 {filled}항목 · 현재 저장값을 표시합니다. 필요한 항목만 수정하세요. '+
            ('항목 연결에 실패했다면 빈 항목 자동 채우기 또는 원문 선택으로 보정할 수 있습니다.' if not filled else
             '읽지 못한 정보는 미정으로 두어도 됩니다.'))
        if self.classification.row_scope:
            scope=self.classification.row_scope
            self.intro.setText(f'표 출고 {scope["row"]}/{scope["row_count"]}행 · 이 출고 행만 수정합니다. '+self.intro.text())
        self.setWindowTitle('요청서 검토 · 출고 수정' if self.existing else '요청서 검수 · 출고 등록')
        self.setMinimumSize(720,440)
        area=self.screen().availableGeometry()
        self.resize(min(1240,area.width()-24),min(820,area.height()-48))
        existing=self.layout()
        form=QWidget()
        form_layout=QVBoxLayout(form)
        form_layout.setContentsMargins(0,0,0,0)
        while existing.count():
            item=existing.takeAt(0)
            if item.widget():form_layout.addWidget(item.widget())
            elif item.layout():
                child=item.layout();child.setParent(None);form_layout.addLayout(child)
            else:form_layout.addItem(item)
        self.autofill_button=button('빈 항목 자동 채우기',self.fill_empty_fields)
        self.autofill_button.setToolTip('현재 규칙과 승인한 사전으로 빈칸만 채웁니다. 기존 입력과 원문은 유지하며 저장 버튼을 눌러야 반영합니다.')
        form_layout.insertWidget(1,self.autofill_button)
        self.save_button.setText('검토 완료 · 일력으로' if self.existing else '검수 완료 · 출고 등록')
        self.evidence=EvidencePane(packet,owner,self,row_scope=self.classification.row_scope,dictionary=self.classification.dictionary,fit_mode='width')
        self.evidence.layout().setContentsMargins(0,0,0,0);self.evidence.layout().setSpacing(3)
        # Compact this editable review only; archive/standalone OCR layouts stay unchanged.
        from PySide6.QtWidgets import QSizePolicy
        tools=next(self.evidence.layout().itemAt(i).layout() for i in range(self.evidence.layout().count())
            if self.evidence.layout().itemAt(i).layout() is not None and self.evidence.layout().itemAt(i).layout().indexOf(self.evidence.mode)>=0)
        self.evidence.layout().removeWidget(self.evidence.pages);tools.insertWidget(0,self.evidence.pages,1)
        self.evidence.mode.setItemText(0,'검수 OCR');self.evidence.mode.setItemText(1,'최초 OCR')
        self.evidence.mode.setToolTip('검수에 사용한 OCR / 처음 OCR 선택')
        self.evidence.pages.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.evidence.mode.setMinimumWidth(0);self.evidence.mode.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        left=QWidget()
        left_layout=QVBoxLayout(left)
        left_layout.setContentsMargins(0,0,0,0)
        self.left_tabs=QTabWidget()
        self.left_tabs.addTab(self.evidence,'요청서 원문')
        reason=QWidget();reasons=QVBoxLayout(reason)
        reasons.addWidget(plain_label('추출값은 검토할 초안입니다. 항목별 출처를 확인하고, 날짜 판단 근거는 오른쪽 날짜 항목의 안내에서 확인하세요.'))
        self.candidates=QTreeWidget()
        self.candidates.setHeaderLabels(['항목','추출값','출처'])
        from request_destination import SUGGESTIONS,CAPTION
        for key,values in self.classification.candidates.items():
            for candidate in values:
                source=next(s for s in packet.sources if s.id==candidate.source_id)
                item=QTreeWidgetItem([CAPTION if key==SUGGESTIONS else FIELD_LABELS.get(key,{'item_name':'품목','item_quantity':'수량','item_unit':'단위'}.get(key,key)),
                                      candidate.value,f'{source.name} {candidate.page+1}쪽'])
                item.setData(0,Qt.ItemDataRole.UserRole,candidate)
                if key==SUGGESTIONS:
                    self.destination_items.append(item)
                    item.setToolTip(1,'납품처인지 확인 후 적용하는 후보입니다. 거래처·상차지를 자동 확정하지 않습니다.')
                if candidate.dictionary_ids:
                    item.setToolTip(1,'승인한 사전 적용 · 추출 원문: '+candidate.original_value)
                elif key=='visit_date' and candidate.original_value:
                    item.setToolTip(1,'날짜 영역 재인식 2회 일치 · 재인식: '+candidate.original_value+'\n기본 OCR 원문: '+candidate.raw_line)
                self.candidates.addTopLevelItem(item)
        self.candidates.itemDoubleClicked.connect(self.use_candidate)
        reasons.addWidget(self.candidates,1)
        warnings=QPlainTextEdit();warnings.setReadOnly(True)
        messages=[]
        for value in self.classification.warnings:
            key,_,message=value.partition(':')
            caption=FIELD_LABELS.get(key,{'items':'품목·수량','urgent':'긴급','page':'페이지'}.get(key,key))
            messages.append(caption+':'+message)
        if self.classification.dictionary:
            from dictionary_ui import target_caption
            from request_dictionary import KINDS
            messages.append('\n승인한 로컬 사전 적용:')
            messages.extend(f'{KINDS[e.kind]}: {e.expression} → {target_caption(e)}' for e in self.classification.dictionary)
        warnings.setPlainText('\n'.join(messages))
        reasons.addWidget(warnings)
        self.left_tabs.addTab(reason,'추출 근거·확인 필요')
        left_layout.addWidget(plain_label('원문 대조 · 이 출고만 수정' if self.existing else '원문 대조 · 미정은 그대로'))
        left_layout.addWidget(self.left_tabs,1)
        from shipping_widgets import FoldSection
        utility=QWidget();utility_layout=QVBoxLayout(utility);utility_layout.setContentsMargins(0,0,0,0)
        self.review_tools=FoldSection('원문 지정·승인 사전 · 펼치기',utility)
        self.review_tools.toggle.setToolTip('원문 글자를 먼저 선택한 뒤 펼쳐 항목에 지정하거나 사전에 등록할 수 있습니다. 접어도 선택과 입력은 유지됩니다.')
        left_layout.addWidget(self.review_tools)
        assignment=QHBoxLayout()
        utility_layout.addLayout(assignment)
        targets={key:caption for key,caption in FIELD_LABELS.items() if key not in ('urgent','status','cancel_reason','memo','shipping_company','dispatch_method')}
        targets.update({'item_name':'선택 품목 행의 품목명','item_quantity':'선택 품목 행의 수량','item_unit':'선택 품목 행의 단위'})
        self.target=combo(targets,'customer')
        self.assign_button=button('선택 글자를 항목에 넣기',self.assign_selection)
        assignment.addWidget(self.target,1);assignment.addWidget(self.assign_button)
        dictionary_actions=QGridLayout()
        utility_layout.addLayout(dictionary_actions)
        self.dictionary_label_button=button('항목명 등록',lambda:self.edit_dictionary('label'))
        self.dictionary_customer_button=button('거래처 표현 등록',lambda:self.edit_dictionary('customer'))
        self.dictionary_destination_button=button('하차지 표현 등록',lambda:self.edit_dictionary('destination'))
        self.dictionary_manage_button=button('사전 관리',self.manage_dictionary)
        for n,control in enumerate((self.dictionary_label_button,self.dictionary_customer_button,self.dictionary_destination_button,self.dictionary_manage_button)):
            dictionary_actions.addWidget(control,n//2,n%2)
        splitter=QSplitter(Qt.Orientation.Horizontal)
        self.review_splitter=splitter;self.review_form=form
        splitter.addWidget(left);splitter.addWidget(form)
        splitter.setCollapsible(0,False);splitter.setCollapsible(1,False)
        splitter.setSizes([600,600])
        existing.addWidget(splitter)
        from review_status import arrange
        arrange(self)
        from destination_review import install
        install(self,self.editor_layout.layout)
        self.install_assistance()
        from review_assistance import ReviewAssistance
        self.review_assistance=ReviewAssistance(self)
        from review_workspace import ReviewWorkspace
        self.review_workspace=ReviewWorkspace(self)
        self.initial=asdict(self.value())
        self.initial_assignments=deepcopy(self.assignments)
        from ocr_review_design import common_owner,apply_review
        if common_owner(owner) is not None:apply_review(self)

    def choose_destination(self):
        from destination_picker import DestinationPicker
        dialog=DestinationPicker(self)
        self.destination_dialog=dialog
        try:dialog.exec()
        finally:self.destination_dialog=None;dialog.deleteLater()

    def fill_empty_fields(self):
        try:
            from request_split import classify_for_review
            classification=classify_for_review(self.packet,self.store.dictionary_entries(),self.classification.row_scope)
            before=self.value();filled=[]
            boundary_keys=[key for key,entry in classification.date_provenance.items()
                if entry['reason']=='year_boundary' and not getattr(before,key)]
            for key in boundary_keys:self.review_date_provenance[key]=classification.date_provenance[key]
            from visit_shipping import is_visit
            keys=list(LABELS)
            if is_visit(before) and is_visit(classification.record):keys+=['visit_date','visit_start','visit_end','visit_place']
            for key in keys:
                if key.startswith('item_'):continue
                old,value=getattr(before,key),getattr(classification.record,key)
                empty=not old or (key=='transport' and old=='unknown')
                if not empty or not value or (key=='transport' and value=='unknown'):continue
                if key in ('loading_time','unloading_time'):
                    control=self.loading if key=='loading_time' else self.unloading
                    if control.value()!=getattr(classification.record,key.replace('_time','_date')):continue
                self.apply_value(key,TRANSPORT[value] if key=='transport' else value)
                filled.append(key)
            if not before.items and classification.record.items:
                for item in classification.record.items:self.add_item(item)
                filled.append('items')
            if filled or boundary_keys:
                for key in filled:
                    if key in self.review_labels:
                        self.review_proposal[key]=getattr(classification.record,key)
                        if key in classification.year_estimates:self.review_year_estimates[key]=classification.year_estimates[key]
                        else:self.review_year_estimates.pop(key,None)
                        if key in classification.date_provenance:self.review_date_provenance[key]=classification.date_provenance[key]
                from product_version import VERSION
                self.assignments.append({'method':'reclassification','version':VERSION,'fields':filled,
                    'evidence':classification.evidence()})
                self.evidence.notice.setText((f'빈 항목 {len(filled)}개를 채웠습니다. ' if filled else '')+
                    ('연도 확인 필요: 12월 접수의 1월 일정은 직접 연도를 확인해 주세요. ' if boundary_keys else '')+
                    '기존 입력과 원문은 유지하며 저장해야 반영됩니다.')
                self.error.clear()
            elif self.destination_items:
                self.error.clear()
                self.evidence.notice.setText('하차지 후보는 자동 확정하지 않습니다. 후보의 원문을 확인한 뒤 하차지에 넣기를 선택해 주세요.')
            else:self.error.setText('빈 항목에 넣을 값을 확실하게 연결하지 못했습니다. 추출 근거나 원문 선택으로 확인해 주세요.')
        except (ShippingError,RequestError,ValueError,TypeError) as exc:
            self.error.setText(str(exc) if isinstance(exc,(ShippingError,RequestError)) else '자동 분류를 완료하지 못했습니다. 기존 자료는 저장 변경하지 않았습니다.')

    def apply_value(self,key,text):
        if key in self.inputs:self.inputs[key].setText(text)
        elif key=='special':self.special.setPlainText(text)
        elif key=='transport':
            value={'자차':'own','용차':'hired'}.get(text.strip())
            if not value:raise RequestError('자차 또는 용차인지 직접 확인해 주세요.')
            self.transport.setCurrentIndex(self.transport.findData(value))
        elif key=='shipment_type':
            value={'visit':'visit','방문출고':'visit','일반 출고':'general','general':'general'}.get(text.strip())
            if not value:raise RequestError('출고 유형을 직접 선택해 주세요.')
            self.shipment_type.setCurrentIndex(self.shipment_type.findData(value))
        elif key=='visit_date':
            day,_=date_value(text)
            if not day:raise RequestError('명시된 연도를 포함한 방문 날짜를 확인해 주세요.')
            self.visit_date.known.setChecked(True);self.visit_date.day.setDate(QDate.fromString(day,'yyyy-MM-dd'))
        elif key in ('visit_start','visit_end'):
            clock=time_value(text)
            if not clock:raise RequestError('방문 시작·종료 시각을 확인해 주세요.')
            control=getattr(self,key);control.known.setChecked(True);control.time.setTime(QTime.fromString(clock,'HH:mm'))
        elif key in ('request_date','loading_date','unloading_date'):
            day,clock=date_value(text)
            if not day:raise RequestError('연도를 포함한 날짜를 확인해 주세요. 연도 없는 날짜는 자동 추정하지 않습니다.')
            control={'request_date':self.request_date,'loading_date':self.loading,'unloading_date':self.unloading}[key]
            control.known.setChecked(True);control.day.setDate(QDate.fromString(day,'yyyy-MM-dd'))
            if clock and key!='request_date':control.time_known.setChecked(True);control.time.setTime(QTime.fromString(clock,'HH:mm'))
        elif key in ('loading_time','unloading_time'):
            control=self.loading if key=='loading_time' else self.unloading
            clock=time_value(text)
            if not clock or not control.value():raise RequestError('날짜와 정확한 시각을 먼저 확인해 주세요.')
            control.time_known.setChecked(True);control.time.setTime(QTime.fromString(clock,'HH:mm'))
        elif key.startswith('item_'):
            from PySide6.QtWidgets import QTableWidgetItem
            if not self.items.rowCount():self.add_item()
            row=max(0,self.items.currentRow())
            column={'item_name':0,'item_quantity':1,'item_unit':2}[key]
            self.items.setItem(row,column,QTableWidgetItem(text))
            self.items.setCurrentCell(row,column)
            self.tabs.setCurrentIndex(1)
        self.error.clear()
        self.evidence.notice.setText('선택한 원문을 넣었습니다. 내용을 검수한 뒤 등록해 주세요.')

    def edit_dictionary(self,kind):
        from dictionary_ui import DictionaryEditor
        text,_=self.evidence.selection()
        if kind=='destination':
            target=self.inputs['unloading_place'].text()
            if not text and self.destination_items:
                candidate=self.destination_items[self.destination_choices.currentIndex()].data(0,Qt.ItemDataRole.UserRole)
                text=candidate.original_value or candidate.value
        elif kind=='customer':
            target=self.inputs['customer'].text()
            if not text:
                candidates=self.classification.candidates.get('customer',[])
                values=list(dict.fromkeys(c.original_value or c.value for c in candidates))
                if len(values)==1:text=values[0]
        else:
            from request_classification import LABELS
            target=self.target.currentData()
            if target not in LABELS:target='customer'
        self.run_dictionary_dialog(DictionaryEditor(self.store,self,kind=kind,expression=text,target=target))

    def manage_dictionary(self):
        from dictionary_ui import DictionaryManager
        self.run_dictionary_dialog(DictionaryManager(self.store,self))

    def run_dictionary_dialog(self,dialog):
        self.dictionary_dialog=dialog
        try:dialog.exec()
        finally:self.dictionary_dialog=None;dialog.deleteLater()
        self.assistance.refresh_choices()
        self.evidence.notice.setText('자동 분류는 다음 요청서부터 반영합니다. 기존·승인 값 선택 목록은 갱신했으며 현재 입력과 OCR 원문은 유지합니다.')

    def reject(self):
        if self.destination_dialog is not None:
            self.destination_dialog.reject()
            if self.destination_dialog.isVisible():return
        if self.dictionary_dialog is not None:
            self.dictionary_dialog.reject()
            if self.dictionary_dialog.isVisible():return
        if (hasattr(self,'initial_assignments') and self.assignments!=self.initial_assignments
                and self.initial==asdict(self.value())):
            from PySide6.QtWidgets import QMessageBox
            choice=QMessageBox.question(self,'원문 지정 근거 보관','아직 저장하지 않은 원문 지정 근거가 있습니다. 저장하지 않고 닫을까요?',
                QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)
            if choice!=QMessageBox.StandardButton.Discard:return
        super().reject()

    def assign_selection(self):
        text,origin=self.evidence.selection()
        if not text:self.error.setText('원본 위의 글자나 OCR 원문을 먼저 선택해 주세요.');return
        key=self.target.currentData()
        try:self.apply_value(key,text)
        except RequestError as exc:self.error.setText(str(exc));return
        self.assignments.append({'field':key,**origin})

    def use_candidate(self,item,column):
        candidate=item.data(0,Qt.ItemDataRole.UserRole)
        try:self.apply_value(candidate.field,candidate.value)
        except RequestError as exc:self.error.setText(str(exc));return
        self.assignments.append({'field':candidate.field,'source_id':candidate.source_id,'page':candidate.page,
                                 'line':candidate.line,'word_indices':list(candidate.words),'text':candidate.value,'version':'used',
                                 'original_value':candidate.original_value,'dictionary_ids':list(candidate.dictionary_ids)})
        self.show_candidate(candidate)

    def show_candidate(self,candidate):
        index=next(i for i,(source,page) in enumerate(self.evidence.page_refs)
                   if source.id==candidate.source_id and page.index==candidate.page)
        self.evidence.pages.setCurrentIndex(index)
        self.evidence.mode.setCurrentIndex(self.evidence.mode.findData(0))
        self.evidence.tabs.setCurrentIndex(0)
        self.evidence.view.select(candidate.words)
        self.left_tabs.setCurrentIndex(0)
        self.pending_candidate_focus=(index,tuple(candidate.words))
        self.focus_candidate()
        # A page/mode change also queues the row annotation's initial positioning.
        # Keep this explicit source-location request last, after that layout pass.
        QTimer.singleShot(0,self.focus_candidate)

    @Slot()
    def focus_candidate(self):
        index,words=self.pending_candidate_focus
        if (not self.isVisible() or self.evidence.pages.currentIndex()!=index or
                self.evidence.mode.currentData()!=0 or self.evidence.view.selected!=set(words)):return
        if words:
            rect=self.evidence.view.polygons[words[0]].boundingRect()
            for i in words[1:]:rect=rect.united(self.evidence.view.polygons[i].boundingRect())
            self.evidence.view.ensureVisible(rect,12,12)

    def save(self):
        if self.saved is not None:return
        try:
            if not self.approve_visit_change(self.value()):return
            self.save_button.setEnabled(False)
            if self.existing:self.saved=self.store.review_request(self.value(),tuple(self.assignments))
            else:
                evidence=RegistrationEvidence(self.packet,self.classification_source,tuple(self.assignments))
                if self.automatic:self.saved=self.store.register_request(self.value(),evidence,automatic=True)
                else:self.saved=self.store.register_request(self.value(),evidence)
        except (ShippingError,MemoryError,ValueError,TypeError) as exc:
            self.error.setText(str(exc) if isinstance(exc,ShippingError) else '등록하지 못했습니다. 기존 내용은 유지됩니다. 요청서와 메모리를 확인한 뒤 다시 시도해 주세요.')
            self.save_button.setEnabled(True);return
        self.accept()


class AttachmentPreview(QDialog):
    """An unassociated statement is viewable, never an automatic shipment."""
    def __init__(self,packet,owner):
        super().__init__(owner)
        self.saved=None
        self.setWindowTitle('거래명세서 · 원본 확인')
        self.resize(900,650);self.setMinimumSize(640,420)
        layout=QVBoxLayout(self)
        layout.addWidget(plain_label('거래명세서만으로 출고를 만들지 않았습니다. 출고요청서와 함께 파일을 선택하면 원본 증빙으로 보관됩니다. 지금 이 창을 닫으면 별도로 저장하지 않습니다.'))
        self.evidence=EvidencePane(packet,owner,self);layout.addWidget(self.evidence,1)
        layout.addWidget(button('닫기',self.reject))
        from ocr_review_design import common_owner,apply_auxiliary
        if common_owner(owner) is not None:apply_auxiliary(self)


class ArchiveViewer(QDialog):
    def __init__(self,archive,owner):
        super().__init__(owner)
        self.setWindowTitle('등록 당시 요청서 · OCR 원문')
        self.setMinimumSize(640,420)
        area=self.screen().availableGeometry()
        self.resize(min(1100,area.width()-24),min(800,area.height()-48))
        layout=QVBoxLayout(self)
        layout.addWidget(plain_label('원본 요청서와 등록 당시 OCR을 읽기 전용으로 표시합니다. 현재 출고 수정 내용과 원문은 별도로 보존됩니다.'))
        metadata=archive['classification']
        if not isinstance(metadata,dict):metadata={}
        self.evidence=EvidencePane(archive['packet'],owner,self,row_scope=metadata.get('row_scope'),dictionary=metadata.get('dictionary',()))
        tabs=QTabWidget()
        tabs.addTab(self.evidence,'원본·OCR')
        reviewed=OriginalText(owner.copy_text)
        lines=['등록 당시 검수값']
        for key,caption in FIELD_LABELS.items():
            value=archive['reviewed'].get(key,'')
            if key=='transport':value=TRANSPORT.get(value,value)
            if key=='status':value=STATUSES.get(value,value)
            if key in ('shipping_company','dispatch_method'):
                from jl_dispatch import COMPANIES,METHODS
                value=((archive['reviewed'].get('reference') or {}).get('company_name') or COMPANIES.get(value,'회사 확인 필요')) if key=='shipping_company' else METHODS.get(value,'미지정')
            if key=='urgent':value='긴급' if value else '일반'
            lines.append(caption+': '+str(value))
        lines.append('\n품목·수량')
        lines.extend(i['name']+' / '+i['quantity']+' '+i['unit'] for i in archive['reviewed']['items'])
        reviewed.setPlainText('\n'.join(lines))
        tabs.addTab(reviewed,'등록 당시 입력값')
        dictionary=OriginalText(owner.copy_text)
        self.dictionary_text=dictionary
        rules=archive.get('classification',{}).get('dictionary',[])
        from dictionary_ui import TARGET_LABELS
        from request_dictionary import KINDS
        dictionary.setPlainText('등록 당시 사용한 승인 사전입니다. 현재 사전을 수정·삭제해도 이 기록은 유지됩니다.\n\n'+
            ('\n'.join(f"{KINDS.get(e.get('kind'),'표현')}: {e.get('expression','')} → "+
                       (TARGET_LABELS.get(e.get('target'),e.get('target','')) if e.get('kind')=='label' else e.get('target','')) for e in rules)
             if rules else '사용한 로컬 사전 표현이 없습니다.'))
        tabs.addTab(dictionary,'등록 당시 사전')
        layout.addWidget(tabs,1)
        buttons=QHBoxLayout()
        buttons.addWidget(button('원본 파일 내보내기',self.export))
        buttons.addStretch();buttons.addWidget(button('닫기',self.accept))
        layout.addLayout(buttons)

        from ocr_review_design import common_owner,apply_auxiliary
        if common_owner(owner) is not None:apply_auxiliary(self)

    def export(self):
        source,_=self.evidence.page_refs[self.evidence.pages.currentIndex()]
        path,_=QFileDialog.getSaveFileName(self,'원본 요청서를 새 파일로 내보내기',source.name,'요청서 (*.pdf *.png *.jpg *.jpeg)')
        if not path:return
        try:export_original(source,path);self.evidence.notice.setText('원본을 새 파일로 내보냈습니다.')
        except ShippingError as exc:self.evidence.notice.setText(str(exc))
