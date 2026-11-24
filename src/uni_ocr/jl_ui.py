"""Editable local dispatch forms. Never sends a message or modifies OCR originals."""
from copy import deepcopy
from dataclasses import asdict
from PySide6.QtCore import Qt,QTimer,QObject
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QTableWidget,QTableWidgetItem,
    QHeaderView,QScrollArea,QWidget,QPlainTextEdit,QCheckBox,QMessageBox,QSplitter,QDialogButtonBox,QApplication)
from shipping_ui import plain_label,button,combo
from shipping_input import ShippingLineEdit
from shipping_store import ShippingError
from uni_ui.design import field_label,mark_form_required,mark_required_columns,set_field_required
from jl_dispatch import COMPANIES,METHODS,Confirmation,seed,text
import jl_storage as storage


class CompanySelection(QDialog):
    def __init__(self,records,parent=None,*,companies=None):
        super().__init__(parent);self.selected=None;self.setWindowTitle('출고별 회사 선택 · OCR 접수')
        self.resize(800,460);layout=QVBoxLayout(self)
        layout.addWidget(plain_label('분리된 출고마다 출고 회사를 선택해 주세요. OCR로 회사를 추측하지 않으며, 전체 선택 후 한 번에 접수합니다. 취소하면 출고를 등록하지 않습니다.'))
        self.table=QTableWidget(len(records),3);self.table.setHorizontalHeaderLabels(['출고','품목·수량','출고 회사'])
        mark_required_columns(self.table,{2:('출고 회사','')},purpose='각 출고 등록 시 필수')
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);self.choices=[]
        for i,record in enumerate(records):
            for col,value in enumerate((record.customer or '거래처 미확인',' / '.join(v.name+' '+v.quantity+' '+v.unit for v in record.items))):
                cell=QTableWidgetItem(value);cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable);cell.setToolTip(value);self.table.setItem(i,col,cell)
            choice=combo(COMPANIES if companies is None else companies,'');choice.setAccessibleName(f'{i+1}행 출고 회사 필수');self.table.setCellWidget(i,2,choice);self.choices.append(choice)
        layout.addWidget(self.table,1);self.error=plain_label();layout.addWidget(self.error)
        actions=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        actions.button(QDialogButtonBox.StandardButton.Ok).setText('선택 완료 · 접수');actions.button(QDialogButtonBox.StandardButton.Cancel).setText('취소')
        actions.accepted.connect(self.save);actions.rejected.connect(self.reject);layout.addWidget(actions)
        from auxiliary_design import common_owner,apply
        if common_owner(parent)is not None:apply(self)

    def save(self):
        missing=[str(i+1) for i,c in enumerate(self.choices) if not c.currentData()]
        if missing:self.error.setText('출고 회사를 선택해 주세요: '+', '.join(missing)+'행');return
        self.selected=tuple(c.currentData() for c in self.choices);self.accept()


class CopyReceipt(QObject):
    """Observe the existing writer's bounded retry result, correlated by generation."""
    def __init__(self,owner,body,callback,parent):
        super().__init__(parent);self.owner=owner;self.body=body;self.callback=callback;self.finished=False
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.check_timeout)

    def check_timeout(self):
        if (self.owner.copy_generation==self.generation and not getattr(self.owner,'closing',False)
                and getattr(self.owner,'copy_pending_generation',None)==self.generation):
            # The writer owns a bounded retry sequence; a slow native call is not its final outcome.
            self.timer.start(1000)
            return
        self.finish(False)

    def start(self):
        if not all(hasattr(self.owner,k) for k in ('copy_generation','copy_status','copy_text')):self.finish(False);return
        self.generation=self.owner.copy_generation+1
        self.owner.copy_status.connect(self.observe)
        self.timer.start(1000)
        try:self.owner.copy_text(self.body)
        except (RuntimeError,OSError):self.finish(False)

    def configure(self,body,callback):
        if self.timer.isActive():raise RuntimeError('A clipboard receipt is still pending')
        self.body=body;self.callback=callback;self.finished=False

    def observe(self,message):
        if self.owner.copy_generation!=self.generation:self.finish(False);return
        if message.startswith('✓ 복사했습니다'):self.finish(QApplication.clipboard().text()==self.body)
        elif '실패' in message:self.finish(False)

    def finish(self,success):
        if self.finished:return
        self.finished=True;self.timer.stop()
        try:self.owner.copy_status.disconnect(self.observe)
        except (AttributeError,RuntimeError):pass
        self.callback(success)


class SavedDialog(QDialog):
    def setup(self,title,parent):
        from uni_ui.widgets import inherit_workspace_palette
        inherit_workspace_palette(self,parent)
        self.setWindowTitle(title);self.setMinimumSize(560,380)
        area=self.screen().availableGeometry();self.resize(min(1100,area.width()-32),min(740,area.height()-48))
        self.saved=None;self.pending=False;self.receipt=None
        self.outer=QVBoxLayout(self);self.error=plain_label()
        self.error.setStyleSheet('color:'+ (self.property('ownedNoticeColor') or '#b42318')+';')

    def reject(self):
        if self.pending:return
        if self.state()!=self.initial and QMessageBox.question(self,'입력 내용 보관','저장하지 않은 배차 입력을 버리고 닫을까요?',
                QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Discard:return
        super().reject()


class RequestDialog(SavedDialog):
    def __init__(self,store,record,parent=None,*,copy_factory=CopyReceipt,rules=None,on_saved=None,copy_owner=None):
        super().__init__(parent);self.setup('제이엘 배차 요청서 작성',parent)
        self.store=store;self.record=deepcopy(record);self.copy_factory=copy_factory;self.on_saved=on_saved;self.copy_owner=copy_owner
        stored,self.revision=storage.read(store,record.id)
        self.draft=stored or seed(record)
        self.basis=storage.date_basis(store,record);self.held=storage.holds(store,record)
        self.outer.addWidget(plain_label('출고 정보로 시작하는 별도 요청문입니다. 초안과 보완 내용은 이 출고에 연결되며 OCR 원문·원래 일정은 덮어쓰지 않습니다. 복사는 카카오톡 전송이나 기사 배정 확인이 아닙니다.'))
        form_widget=QWidget();form_widget.setObjectName('ownedDialogForm')
        form=QFormLayout(form_widget);form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows);form_widget.setMinimumWidth(0)
        self.company=combo(store.company_choices(record,selectable=True),record.shipping_company);self.method=combo(METHODS,record.dispatch_method)
        form.addRow('출고 회사',self.company);form.addRow('배차 수단',self.method)
        self.inputs={}
        captions=(('customer','상호'),('loading_place','상차지'),('unloading_place','하차지'),('pallet_kind','파레트 종류(AJ 등)'),
            ('pallet_specification','파레트 규격'),('pallet_quantity','파레트 수량'),('boxes','박스 수'),('vehicle','차량 종류'),
            ('goods','물품'),('destination_phone','하차지 연락처'),('loading_date','상차일(연-월-일)'),('loading_time','상차시간(24시간 시:분)'),
            ('unloading_date','하차일(선택 · 연도 확인 필요 시 필수)'),('unloading_time','하차시간(선택 · 시:분)'),
            ('delivery','하차일시 및 배송 조건'),('reference_fare','기존 운임비'),('payment','운임 지급 조건'))
        for key,caption in captions:
            edit=ShippingLineEdit(getattr(self.draft,key));edit.setAccessibleName(caption);self.inputs[key]=edit;form.addRow(caption,edit)
        from dispatch_request import recommended_origin
        address=recommended_origin(record.items,rules,self.draft.loading_place)
        self.origin_hint=plain_label('상조용품 · 신내로 추천: '+address if address else '원문 상차지 우선 · 미확인일 때 주소를 선택하거나 입력하세요.')
        form.insertRow(4,self.origin_hint)
        if rules is not None:
            origins=QWidget();origin_layout=QHBoxLayout(origins);origin_layout.setContentsMargins(0,0,0,0)
            for caption,address in (('대소',rules.daeso),('신내로',rules.sinnaero)):
                origin_layout.addWidget(button(caption,lambda checked=False,address=address:self.choose_origin(address)))
            form.insertRow(4,'기본 상차지 선택',origins)
        self.special=QPlainTextEdit(self.draft.special);self.special.setMaximumHeight(100);form.addRow('특이사항 원문/전달 사항',self.special)
        required=('customer','loading_place','unloading_place','vehicle','goods','destination_phone','loading_date','loading_time','reference_fare','payment')
        self.required_labels=mark_form_required(form,[self.company,self.method,self.special,*[self.inputs[k] for k in required]])
        for caption in self.required_labels.values():caption.setToolTip('요청문 복사 시 필수 · 초안 저장 조건은 그대로 유지합니다.')
        self.quantity_labels={k:form.labelForField(self.inputs[k]) for k in ('boxes','pallet_kind','pallet_quantity','unloading_date')}
        self.quantity_captions={k:c.text() for k,c in self.quantity_labels.items()}
        self.inputs['boxes'].setAccessibleName('박스 수 · 파레트 수량과 둘 중 하나')
        self.quantity_caption=field_label('화물 수량 · 박스 수 또는 파레트 수량 중 하나',self.inputs['boxes'],required=True)
        form.insertRow(form.getWidgetPosition(self.inputs['pallet_kind'])[0],self.quantity_caption)
        for key in ('boxes','pallet_quantity'):
            self.quantity_labels[key].setToolTip('박스 수 또는 파레트 수량 중 하나를 입력합니다. 파레트 종류·규격을 입력하면 파레트 수량도 필요합니다. 기존 복사 검증은 그대로입니다.')
        def required_quantities(*_):
            pallet=bool(self.inputs['pallet_quantity'].text().strip())
            needs={'pallet_quantity':bool(self.inputs['pallet_kind'].text().strip() or self.inputs['pallet_specification'].text().strip()),'pallet_kind':pallet,'unloading_date':bool(self.inputs['unloading_time'].text().strip()) or 'unloading_date' in self.held}
            for key,needed in needs.items():set_field_required(self.quantity_labels[key],self.quantity_captions[key],self.inputs[key],required=needed)
        for key in ('boxes','pallet_kind','pallet_quantity','pallet_specification','unloading_time'):self.inputs[key].textChanged.connect(required_quantities)
        required_quantities()
        form.addRow(button('특이사항 없음 확인',lambda:self.special.setPlainText('없음')))
        self.include=QCheckBox('카카오톡 본문에 출고 회사명 표시');self.include.setChecked(self.draft.include_company);form.addRow(self.include)
        self.date_check=QCheckBox('연도 확인 필요 날짜를 원문과 대조했고 위 일정을 확인했습니다')
        self.date_check.setChecked(self.draft.date_confirmed and self.draft.date_basis==self.basis)
        self.date_check.setVisible(bool(self.held));form.addRow(self.date_check)
        pane=QScrollArea();pane.setWidgetResizable(True);pane.setWidget(form_widget)
        right=QWidget();right_layout=QVBoxLayout(right)
        right_layout.addWidget(plain_label('복사할 요청문 · 자유 문구를 편집할 수 있습니다. 필수 주소·수량·운임은 왼쪽 입력을 수정한 뒤 다시 생성하세요.'))
        self.body=QPlainTextEdit(self.draft.body);self.body.setAccessibleName('카카오톡 배차 요청문');right_layout.addWidget(self.body,1)
        self.generate_button=button('입력으로 요청문 다시 생성',self.generate);right_layout.addWidget(self.generate_button)
        pane.setMinimumWidth(0);right.setMinimumWidth(0);self.body.setMinimumWidth(0)
        splitter=QSplitter(Qt.Orientation.Horizontal);splitter.addWidget(pane);splitter.addWidget(right);splitter.setSizes([500,500]);self.outer.addWidget(splitter,1)
        self.splitter=splitter;self.reflow()
        self.input_pane=pane;self.preview_pane=right
        self.outer.addWidget(self.error);actions=QHBoxLayout()
        self.save_button=button('초안 저장',self.save);self.copy_button=button('배차 요청문 복사',self.copy)
        actions.addWidget(self.save_button);actions.addStretch();actions.addWidget(self.copy_button);actions.addWidget(button('닫기',self.reject));self.outer.addLayout(actions)
        for name in ('loading_date','loading_time','unloading_date','unloading_time'):self.inputs[name].textEdited.connect(lambda *_:self.date_check.setChecked(False))
        self.initial=self.state()
        if not self.body.toPlainText():self.body.setPlainText(text(self.value(),self.company.currentData(),companies=self.store.company_choices(self.working_record())));self.initial=self.state()
        self.generated=self.body.toPlainText()

    def reflow(self):
        orientation=Qt.Orientation.Vertical if self.width()<880 else Qt.Orientation.Horizontal
        if self.splitter.orientation()!=orientation:
            self.splitter.setOrientation(orientation);self.splitter.setSizes([300,300])

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'splitter'):self.reflow()

    def choose_origin(self,address):
        control=self.inputs['loading_place']
        if control.text().strip() and control.text()!=address and QMessageBox.question(self,'상차지 변경','입력된 상차지를 선택한 주소로 바꿀까요? OCR 원문은 유지됩니다.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        control.setText(address)

    def value(self):
        result=deepcopy(self.draft)
        for key,control in self.inputs.items():setattr(result,key,control.text())
        result.special=self.special.toPlainText();result.body=self.body.toPlainText()
        result.include_company=self.include.isChecked();result.date_confirmed=self.date_check.isChecked()
        result.date_basis=self.basis if result.date_confirmed else ''
        return result

    def working_record(self):
        record=deepcopy(self.record);record.shipping_company=self.company.currentData();record.dispatch_method=self.method.currentData();return record

    def state(self):return (asdict(self.value()),self.company.currentData(),self.method.currentData())

    def generate(self):
        generated=text(self.value(),self.company.currentData(),companies=self.store.company_choices(self.working_record()))
        if self.body.toPlainText()!=self.generated and self.body.toPlainText() and QMessageBox.question(self,'요청문 다시 생성','편집 중인 본문을 현재 입력으로 다시 만들까요?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.body.setPlainText(generated)
        self.generated=generated

    def changed(self):
        self.saved=self.record;self.initial=self.state()
        if self.on_saved:self.on_saved(self.record.id)

    def save(self):
        try:self.record,self.revision=storage.save_draft(self.store,self.working_record(),self.value(),self.revision)
        except ShippingError as exc:self.error.setText(str(exc));return
        self.draft=self.value();self.changed();self.error.setText('초안을 저장했습니다. 배차 접수는 완료하지 않았습니다.')

    def copy(self):
        if self.pending:return
        record=self.working_record();draft=self.value()
        try:storage.preflight(self.store,record,draft,self.revision)
        except ShippingError as exc:
            self.error.setText(str(exc));QMessageBox.information(self,'배차 요청문 확인',str(exc));return
        self.pending=True;self.copy_button.setEnabled(False);self.save_button.setEnabled(False);self.generate_button.setEnabled(False)
        self.input_pane.setEnabled(False);self.body.setReadOnly(True)
        def result(success):
            self.pending=False;self.copy_button.setEnabled(True);self.save_button.setEnabled(True);self.generate_button.setEnabled(True)
            self.input_pane.setEnabled(True);self.body.setReadOnly(False)
            if not success:self.error.setText('클립보드 복사에 실패했습니다. 초안 입력은 유지하며 배차 접수를 완료하지 않았습니다.');return
            try:self.record,self.revision=storage.copied(self.store,record,draft,self.revision)
            except ShippingError as exc:self.error.setText('요청문은 복사됐지만 배차 접수 저장에 실패했습니다. 완료로 처리하지 않았습니다.\n'+str(exc));return
            self.draft=deepcopy(draft);self.changed();self.error.setText('배차 요청문이 복사되었습니다. 배차 접수 완료 · 전송·기사 배정은 별도로 확인하세요.')
        if isinstance(self.receipt,CopyReceipt):self.receipt.configure(draft.body,result)
        else:self.receipt=self.copy_factory(self.copy_owner if self.copy_owner is not None else (self.window().parentWidget().window() if self.parentWidget() else None),draft.body,result,self)
        self.receipt.start()


class ConfirmationDialog(SavedDialog):
    def __init__(self,store,record,parent=None,*,on_saved=None):
        super().__init__(parent);self.setup('배차 완료 정보 · 기사 배정 확인',parent)
        self.store=store;self.record=deepcopy(record);self.on_saved=on_saved
        previous,self.revision=storage.read(store,record.id,confirmation=True)
        self.previous=previous or Confirmation(driver=record.driver,vehicle=record.vehicle)
        self.outer.addWidget(plain_label('배차 접수·배송 완료와 별도입니다. 기사 배정이 확인된 정보를 저장하세요. 확정 운임은 요청문의 기존 운임을 덮어쓰지 않습니다.'))
        form_widget=QWidget();form=QFormLayout(form_widget);self.inputs={}
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for key,caption in (('driver','기사명 · 필수'),('vehicle','차량정보 · 필수'),('phone','기사 전화번호 · 필수'),('confirmed_fare','확정 운임비 · 필수'),
                ('payment','운임 지급 조건'),('note','기사 관련 메모'),('confirmed_at','배차 확정 시각(선택: 연-월-일 시:분)')):
            control=ShippingLineEdit(getattr(self.previous,key));control.setAccessibleName(caption);self.inputs[key]=control;form.addRow(caption,control)
        self.required_labels=mark_form_required(form,[self.inputs[k] for k in ('driver','vehicle','phone','confirmed_fare')])
        area=QScrollArea();area.setWidgetResizable(True);area.setWidget(form_widget);self.outer.addWidget(area,1)
        self.outer.addWidget(self.error);actions=QHBoxLayout();actions.addStretch();self.save_button=button('배차 완료 저장',self.save)
        actions.addWidget(self.save_button);actions.addWidget(button('취소',self.reject));self.outer.addLayout(actions);self.initial=self.state()
        from auxiliary_design import common_owner,apply
        if common_owner(parent)is not None:apply(self,primary=self.save_button)

    def value(self):return Confirmation(**{k:c.text() for k,c in self.inputs.items()})
    def state(self):return asdict(self.value())
    def save(self):
        try:self.revision=storage.save_confirmation(self.store,self.record,self.value(),self.revision)
        except ShippingError as exc:self.error.setText(str(exc));return
        self.saved=self.record;self.initial=self.state()
        if self.on_saved:self.on_saved(self.record.id)
        self.accept()


from jl_request_review import reviewed_dialog
RequestDialog = reviewed_dialog(RequestDialog)
