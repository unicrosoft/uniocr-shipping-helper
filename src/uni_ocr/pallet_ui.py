"""Actual AJ/KPP pages. Explicit saves through uni_data, no memory-only ledger."""
from copy import deepcopy
from datetime import date
import json
from uuid import uuid4
from PySide6.QtCore import Qt,QDate
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget,QDialog,QVBoxLayout,QFormLayout,QComboBox,QSplitter,QTabWidget,QTableWidgetItem,QFileDialog,QListWidget,QListWidgetItem,QHeaderView)
import _uni_ui_library
from uni_ui.design import apply_design,label,button,line_edit,multiline_edit,row,scroll,table,date_edit,STATUS_ROLE
from uni_data.shipping_store import ShippingError
from uni_data.pallets.documents import AJ_FIELDS
from uni_data.pallets.documents import AJ_REQUIRED
from uni_ui.design import field_label,AutomaticSaveState
from uni_data.pallets.ledger import KINDS
from reference_ui import confirm,customer_caption,place_caption
from catalog_ui import fit_dialog
from ui_layout import FlowLayout

AJ_CAPTIONS=dict(zip(AJ_FIELDS,('전표 번호','파레트 유형','발송일 (연-월-일)','도착일 · 선택','기재 수량 (장)','이동 방향','발송처 회사명','도착처 회사명','발송처 담당자·연락처','도착처 담당자·연락처','운송회사','차량번호','운송 담당자','운송 연락처','품목','비고')))


def flow(*controls):
    w=QWidget();layout=FlowLayout(w,spacing=8)
    for c in controls:layout.addWidget(c)
    return w


def fill(view,values,*,numeric=(),roles=None,selected=None):
    view.blockSignals(True);view.setRowCount(len(values))
    for i,cols in enumerate(values):
        for j,value in enumerate(cols):
            item=QTableWidgetItem(str(value));item.setToolTip(str(value))
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if j in numeric else Qt.AlignmentFlag.AlignLeft))
            if roles and roles[i]:item.setData(STATUS_ROLE,roles[i])
            view.setItem(i,j,item)
    if values:view.setCurrentCell(min(max(0,selected or 0),len(values)-1),0)
    view.blockSignals(False)


def combo(records,caption,selected=None,*,only_ready=False):
    c=QComboBox();c.addItem('직접 선택','');c.setMinimumWidth(0)
    c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);c.setMinimumContentsLength(10)
    for r in records:
        if not only_ready or r['state']=='ready' and r['active'] or r['id']==selected:
            c.addItem(caption(r)+(' · 사용 상태 확인 필요' if not r.get('active',True) else ''),r['id'])
    index=c.findData(selected)
    if selected and index<0:c.addItem('기존 연결 확인 필요',selected);index=c.count()-1
    c.setCurrentIndex(max(0,index));return c


class SafeDialog(QDialog):
    def __init__(self,parent,title):
        super().__init__(parent);self.setWindowTitle(title);self.setMinimumSize(420,320)
        self.outer=QVBoxLayout(self);self.outer.setSpacing(16);self.outer.addWidget(label(title,'section'))
        self.body=QWidget();self.form=QFormLayout(self.body);self.form.setSpacing(16)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.outer.addWidget(scroll(self.body),1);self.notice=label('','muted');self.outer.addWidget(self.notice)
        self.saved=None;self.initial=None
    def finish(self,save):
        self.save_button=button('저장',save,primary=True,icon_name='save')
        self.outer.addWidget(flow(button('취소',self.reject,icon_name='x'),self.save_button))
        from shipping_design import style_dialog
        style_dialog(self);fit_dialog(self,960,820);self.initial=deepcopy(self.value())
    def error(self,exc):self.notice.setText('저장하지 못했습니다. '+str(exc));self.notice.setStyleSheet('color:#B42318')
    def reject(self):
        from work_input_guard import leave_once
        with leave_once(self) as allowed:
            if not allowed:return
            if self.initial is not None and self.value()!=self.initial and not confirm(self,'미저장 입력','저장하지 않은 입력을 버리고 닫을까요?','변경 버리기'):return
            super().reject()


class ScopeFields:
    def scope_fields(self,store,seed=None):
        self.company=combo(store.references.list('companies'),lambda r:r['display_name'],(seed or {}).get('company_id'),only_ready=True)
        self.customer=combo(store.references.list('customers'),customer_caption,(seed or {}).get('customer_id'),only_ready=True)
        self.place=QComboBox();self.place.setMinimumWidth(0)
        self._scope_store=store
        self.company.setAccessibleName('우리 업체');self.customer.setAccessibleName('거래처');self.place.setAccessibleName('납품 장소')
        self.form.addRow('우리 업체',self.company);self.form.addRow('거래처',self.customer);self.form.addRow('납품 장소',self.place)
        from uni_ui.design import mark_form_required
        self.required_labels=mark_form_required(self.form,[self.company,self.customer,self.place])
        self.customer.currentIndexChanged.connect(self.refresh_places);self.refresh_places(selected=(seed or {}).get('place_id'))
    def refresh_places(self,*_,selected=None):
        self.place.clear();self.place.addItem('직접 선택','')
        for r in self._scope_store.references.list('places',customer_id=self.customer.currentData() or ''):
            if r['state']=='ready' and r['active'] or r['id']==selected:self.place.addItem(place_caption(r),r['id'])
        self.place.setCurrentIndex(max(0,self.place.findData(selected)))


class AccountEditor(SafeDialog,ScopeFields):
    def __init__(self,store,parent=None,record=None):
        super().__init__(parent,'KPP 계정 연결 정정' if record else 'KPP 계정 등록');self.store=store;self.record=record
        self.scope_fields(store,record)
        self.kind=line_edit(record['kind'] if record else '');self.size=line_edit(record['size'] if record else '');self.why=line_edit()
        self.form.addRow('파레트 종류',self.kind);self.form.addRow('규격',self.size)
        if record:
            self.kind.setReadOnly(True);self.size.setReadOnly(True);self.form.addRow('연결 정정 사유 · 필수',self.why)
        from uni_ui.design import mark_form_required
        self.required_labels.update(mark_form_required(self.form,[self.kind,self.size,*([self.why] if record else [])]))
        self.notice.setText('계정은 업체·거래처·납품 장소·종류·규격별로 분리됩니다. 기초는 등록 후 직접 입력합니다.');self.finish(self.save)
    def value(self):return (self.company.currentData(),self.customer.currentData(),self.place.currentData(),self.kind.text(),self.size.text(),self.why.text())
    def save(self):
        try:
            co,cu,pl,kind,size,why=self.value()
            if self.record:self.saved=self.store.pallets.relink_account(self.record['id'],self.record['revision'],co,cu,pl,why=why)
            else:self.saved=self.store.pallets.create_account(co,cu,pl,kind,size)
        except ShippingError as exc:self.error(exc);return
        self.accept()


class SourcePicker(QDialog):
    def __init__(self,store,parent=None):
        super().__init__(parent);self.store=store;self.selected=None;self.candidates=[];self.setWindowTitle('현재 기록에만 출고·전표 연결')
        layout=QVBoxLayout(self);self.query=line_edit(placeholder='거래처 검색');layout.addWidget(self.query)
        self.list=QListWidget();layout.addWidget(self.list,1);self.notice=label('출고 선택은 수량·배차·증빙 완료를 바꾸지 않습니다. 전표를 선택하면 원본 사본을 이 AJ/KPP 기록에 보관합니다.','muted');layout.addWidget(self.notice)
        layout.addWidget(flow(button('취소',self.reject),button('선택한 후보 적용',self.choose,primary=True)))
        self.query.textChanged.connect(self.reload)
        from shipping_design import style_dialog
        style_dialog(self);fit_dialog(self,1000,700);self.reload()
    def reload(self):
        self.list.clear();self.candidates=[]
        from uni_data.proof_storage import listing
        for row_ in self.store.list(query=self.query.text()):
            r=self.store.get(row_['id'])
            if not all((r.reference or {}).get(k) for k in ('company_id','customer_id','place_id')):continue
            caption=r.customer+' · '+(r.loading_date or '일정 미정')+' · '+r.unloading_place
            for proof in [None]+[f for f in listing(self.store,r.id) if f['kind']=='pallet_slip']:
                self.candidates.append((r.id,proof['id'] if proof else None))
                item=QListWidgetItem(caption+(' / 전표: '+proof['name'] if proof else ' / 출고 정보만'));item.setToolTip(item.text());self.list.addItem(item)
    def choose(self):
        i=self.list.currentRow()
        if i<0:self.notice.setText('연결할 출고 또는 전표를 선택해 주세요.');return
        shipment,proof=self.candidates[i]
        if proof and not confirm(self,'원본 사본 보관','기존 출고 전표 원본은 유지하고 현재 기록에 별도 사본을 보관할까요?','사본 연결'):return
        try:self.selected=self.store.pallets.capture_source(shipment,proof)
        except ShippingError as exc:self.notice.setText(str(exc));return
        self.accept()


class Sources:
    def source_fields(self,store,record):
        self.store=store;self.files=[];self.link=store.pallets.source(record['id']) if record else None
        self.file_notice=label('');self.link_notice=label('');self.form.addRow('첨부 원본',self.file_notice);self.form.addRow('출고 연결',self.link_notice)
        self.form.addRow(flow(button('원본 첨부',self.attach,icon_name='file-text'),button('추가 원본 비우기',self.clear_files),button('출고·전표 연결',self.choose_source),button('연결 해제',self.unlink)))
        self.ocr_notice=label('');self.form.addRow('기존 증빙 OCR · 후보',self.ocr_notice)
        stored=button('보관 원본 보기',self.show_originals,enabled=bool(record));stored.setToolTip('저장한 현재 기록의 원본과 사용 해제한 원본을 확인합니다.');self.form.addRow(stored)
        self.refresh_source_labels()
    def refresh_source_labels(self):
        saved=self.store.pallets.files(self.record['id']) if self.record else []
        self.file_notice.setText('\n'.join(f['name'] for f in saved)+('\n' if saved and self.files else '')+'\n'.join(f.name for f in self.files) or '원본 미첨부')
        self.link_notice.setText((self.link['customer']+' · '+self.link['place_address']+(' · '+self.link.get('proof_name','') if self.link.get('proof_id') else '')+'\n'+self.store.pallets.source_health(self.link)) if self.link else '출고 미연결 · 독립 저장 가능')
        if self.link and self.link.get('unloading_place') and self.link['unloading_place']!=self.link['place_address']:
            self.link_notice.setText(self.link_notice.text()+'\n출고 하차지 수기값: '+self.link['unloading_place']+' · 기준 주소와 다름 / 연결 확인 필요')
        ocr=(self.link or {}).get('proof_ocr') or {};raw=ocr.get('raw')
        self.ocr_notice.setText('\n'.join(w['text'] for page in raw['pages'] for w in page['words'])+'\nOCR 후보 · 수량 자동 적용 안 함' if raw else '기존 OCR 결과 없음 · 원본을 직접 확인해 입력합니다.')
    def show_originals(self):
        if self.record:originals_dialog(self.store,self.record['id'],self).exec();self.refresh_source_labels()
    def clear_files(self):self.files=[];self.refresh_source_labels()
    def attach(self):
        from uni_data.proof_files import load
        paths,_=QFileDialog.getOpenFileNames(self,'원본 선택','','PDF · 이미지 (*.pdf *.png *.jpg *.jpeg)')
        try:
            candidates=[load(p) for p in paths]
            self.files.extend(f for f in candidates if f.sha256 not in {x.sha256 for x in self.files});self.refresh_source_labels()
        except ShippingError as exc:self.error(exc)
    def choose_source(self):
        d=SourcePicker(self.store,self)
        if d.exec()==QDialog.DialogCode.Accepted:self.link=d.selected;self.refresh_source_labels()
    def unlink(self):self.link=None;self.refresh_source_labels()


class EntryEditor(SafeDialog,Sources):
    def __init__(self,store,accounts,record=None,parent=None,*,opening=False):
        super().__init__(parent,'KPP 이동 정정' if record else 'KPP 기초 잔량' if opening else 'KPP 출고·회수·조정');self.record=record
        self.account_box=combo(accounts,lambda r:r['company_name']+' / '+r['customer_name']+' / '+r['place_name']+' / '+r['kind']+' '+r['size'],record['account_id'] if record else None)
        self.kind=QComboBox()
        for k,v in KINDS.items():
            if record or (k=='opening')==opening:self.kind.addItem(v,k)
        if record:self.kind.setCurrentIndex(self.kind.findData(record['kind']))
        self.date=line_edit(record['day'] if record else '',placeholder='연-월-일 · 직접 확인');self.quantity=line_edit(record['quantity'] if record else '')
        self.direction=QComboBox();self.direction.addItem('증가 (+)',1);self.direction.addItem('감소 (−)',-1)
        if record:self.direction.setCurrentIndex(self.direction.findData(record['direction']))
        self.memo=line_edit(record['memo'] if record else '');self.why=line_edit();self.operation=uuid4().hex
        for caption,c in [('계정',self.account_box),('이동 구분',self.kind),('효력일',self.date),('확인한 수량 · 장',self.quantity),('조정 방향',self.direction),('메모 · 근거',self.memo),('정정·조정 사유',self.why)]:self.form.addRow(caption,c)
        from uni_ui.design import mark_form_required
        self.required_labels=mark_form_required(self.form,[self.account_box,self.kind,self.date,self.quantity])
        self.reason_caption=self.form.labelForField(self.why);self.direction_caption=self.form.labelForField(self.direction)
        self.source_fields(store,record);self.impact=label('');self.form.addRow('저장 전 영향',self.impact)
        self.finish(self.save)
        for c in (self.account_box,self.kind,self.direction):c.currentIndexChanged.connect(self.preview)
        for c in (self.date,self.quantity,self.why):c.textChanged.connect(self.preview)
        self.preview()
    def value(self):return (self.account_box.currentData(),self.kind.currentData(),self.date.text(),self.quantity.text(),self.direction.currentData(),self.memo.text(),self.why.text(),self.link,[(f.name,f.sha256) for f in self.files])
    def preview(self):
        from uni_ui.design import set_field_required
        adjusting=self.kind.currentData()=='adjust'
        set_field_required(self.reason_caption,'정정·조정 사유',self.why,required=bool(self.record) or adjusting)
        set_field_required(self.direction_caption,'조정 방향',self.direction,required=adjusting)
        try:
            from uni_data.pallets.common import day,number,reason
            k=self.kind.currentData();n=number(self.quantity.text(),zero=k=='opening');when=day(self.date.text())
            if k=='adjust' or self.record:reason(self.why.text())
            direction=-1 if k=='return' else self.direction.currentData() if k=='adjust' else 1
            account=self.store.pallets.account(self.account_box.currentData())
            self.store.pallets.check_entry_account(account,k,existing=bool(self.record))
            candidate=dict(id=self.record['id'] if self.record else '',account_id=account['id'],account_snapshot=account,kind=k,day=when,quantity=str(n),direction=direction,state='active',memo=self.memo.text(),reason=self.why.text())
            p=self.store.pallets;before=p.project(candidate['account_id']);after=p.project(candidate['account_id'],replacement=candidate)
            if self.record and self.record['account_id']!=candidate['account_id']:
                p.project(self.record['account_id'],replacement=dict(self.record,state='cancelled'))
            self.impact.setText('저장 전 '+(str(before['balance']) if before['confirmed'] else '기초 미등록')+' → 저장 후 '+str(after['balance'])+'장 · 이후 모든 일자 음수 검사')
            self.save_button.setEnabled(True)
        except ShippingError as exc:self.impact.setText(str(exc));self.save_button.setEnabled(False)
        self.direction.setEnabled(self.kind.currentData()=='adjust')
    def save(self):
        if not confirm(self,'KPP 기록 저장',self.impact.text()+'\n실제 확인한 이동을 저장할까요? 출고·증빙 완료는 변경하지 않습니다.','저장'):return
        try:
            a,k,d,n,direction,memo,why,_,_=self.value()
            self.saved=self.store.pallets.save_entry(a,k,d,n,direction=direction if k=='adjust' else 1,memo=memo,why=why,identifier=self.record['id'] if self.record else None,revision=self.record['revision'] if self.record else 0,operation_id=self.operation,source=self.link,files=self.files)
        except ShippingError as exc:self.error(exc);return
        self.accept()


class AJEditor(SafeDialog,Sources):
    def __init__(self,store,record=None,parent=None):
        super().__init__(parent,'AJ 전표 정정' if record else 'AJ 전표 등록');self.record=record;self.operation=uuid4().hex
        self.company=combo(store.references.list('companies'),lambda r:r['display_name'],record['company']['id'] if record and record['company'] else None,only_ready=True);self.form.addRow(field_label('우리 업체',self.company,required=True),self.company)
        self.inputs={};self.field_labels={}
        for key in AJ_FIELDS:
            heading={'number':'전표 기본 정보','sender':'발송처 · 도착처','transport_company':'운송 정보','items':'품목 · 비고'}.get(key)
            if heading:self.form.addRow(label(heading,'section'))
            control=line_edit(record['fields'][key] if record else '');control.setMaxLength(2147483647);control.setAccessibleName(AJ_CAPTIONS[key]);self.inputs[key]=control
            self.field_labels[key]=field_label(AJ_CAPTIONS[key],control,required=key in AJ_REQUIRED)
            self.form.addRow(self.field_labels[key],control)
        self.state=QComboBox();self.state.addItem('임시 저장','draft');self.state.addItem('정식 저장','ready');self.state.setCurrentIndex(self.state.findData(record['state'] if record else 'draft'))
        self.why=line_edit();self.form.addRow('저장 구분 (자동)',self.state)
        if record:self.form.addRow(field_label('정정 사유',self.why,required=True),self.why)
        self.source_fields(store,record)
        self.auto_save_state=AutomaticSaveState(self.state,[self.company,*[self.inputs[k] for k in AJ_REQUIRED],*([self.why] if record else [])],self)
        from uni_ui.design import MissingFieldsNotice
        self.missing_notice=MissingFieldsNotice(self,self.auto_save_state.missing,changed=self.auto_save_state.changed)
        self.outer.insertWidget(self.outer.count()-1,self.missing_notice)
        self.notice.setText('빨간 *가 비면 임시, 모두 입력하면 정식으로 구분합니다. 저장 후에도 기재 수량 검수·실제 이동·마감 완료는 별도입니다.');self.finish(self.save)
    def value(self):return ({k:c.text() for k,c in self.inputs.items()},self.company.currentData(),self.state.currentData(),self.why.text(),self.link,[(f.name,f.sha256) for f in self.files])
    def save(self):
        try:
            self.auto_save_state.refresh()
            values,company,state,why,_,_=self.value()
            matches=self.store.pallets.duplicate_documents(values,company,exclude=self.record['id'] if self.record else None)
            message='입력한 전표 내용을 저장할까요? 기재 수량 검수·실제 이동 확인·기존 증빙 마감은 별도입니다.'
            if matches:message+='\n같은 업체·전표번호의 기록 '+str(len(matches))+'건이 있습니다. 자동 합치지 않습니다. 확인 후 별도 저장할까요?'
            if not confirm(self,'AJ 전표 저장',message,'저장'):return
            self.saved=self.store.pallets.save_document(values,company_id=company,state=state,identifier=self.record['id'] if self.record else None,revision=self.record['revision'] if self.record else 0,why=why,operation_id=self.operation,files=self.files,source=self.link)
        except ShippingError as exc:self.error(exc);return
        self.accept()


class ActionDialog(SafeDialog):
    def __init__(self,title,parent=None,*,quantity=False,actual=False,reason_required=None):
        super().__init__(parent,title);self.qty=line_edit();self.day=line_edit(placeholder='연-월-일');self.note=line_edit()
        if quantity:self.form.addRow('확인한 수량 · 장',self.qty)
        if actual:self.form.addRow('실제 이동일',self.day)
        self.form.addRow('확인 근거 / 사유',self.note);self.handler=None;self.finish(self.submit)
        from uni_ui.design import mark_form_required
        if reason_required is None:reason_required=actual or not quantity
        self.required_labels=mark_form_required(self.form,[*([self.qty] if quantity else []),*([self.day] if actual else []),*([self.note] if reason_required else [])])
    def value(self):return self.qty.text(),self.day.text(),self.note.text()
    def submit(self):
        try:
            if self.handler:self.saved=self.handler(self)
        except ShippingError as exc:self.error(exc);return
        self.accept()


def originals_dialog(store,owner,parent=None):
    d=QDialog(parent);d.setWindowTitle('보관 원본 · 사용 이력');layout=QVBoxLayout(d);listing=QListWidget();layout.addWidget(listing,1);notice=label('사용 해제 후에도 원본·이력은 보존합니다.');layout.addWidget(notice)
    files=store.pallets.files(owner,include_retired=True)
    for f in files:listing.addItem(f['name']+(' · 사용 해제 / 보존' if f['retired_at'] else ' · 사용 중'))
    def export():
        i=listing.currentRow()
        if i<0:return
        f=files[i];path,_=QFileDialog.getSaveFileName(d,'원본 저장',f['name'])
        if not path:return
        try:
            from uni_data.proof_files import export as write
            write(store.pallets.original(owner,f['id']),path);notice.setText('원본 사본을 저장했습니다.')
        except ShippingError as exc:notice.setText(str(exc))
    def change_file(restore=False):
        i=listing.currentRow()
        if i<0:return
        a=ActionDialog(('원본 다시 사용' if restore else '원본 사용 해제')+' · 사유 필수',d)
        def perform(action):
            method=store.pallets.restore_file if restore else store.pallets.retire_file
            method(owner,files[i]['id'],files[i]['revision'],why=action.note.text());return True
        a.handler=perform
        if a.exec()==QDialog.DialogCode.Accepted:d.accept()
    layout.addWidget(flow(button('선택 원본 사본 저장',export),button('원본 사용 해제',lambda:change_file(False)),button('원본 다시 사용',lambda:change_file(True)),button('닫기',d.accept)))
    from shipping_design import style_dialog
    style_dialog(d);fit_dialog(d,800,600);return d


class LegacyPalletPage(QWidget):
    def __init__(self,store,parent=None):
        super().__init__(parent);self.store=store;self.editor=None;self.aj_rows=[];self.entry_rows=[];self.accounts=[];self.selected_aj=None;self.selected_entry=None
        outer=QVBoxLayout(self);outer.setContentsMargins(24,24,24,24);outer.setSpacing(16);outer.addWidget(label('AJ 전표 · KPP 관리','title'))
        self.tabs=QTabWidget();outer.addWidget(self.tabs,1);self.notice=label('실제 확인 기록만 저장합니다. 출고·배차·증빙·전표 마감은 자동 처리하지 않습니다.','muted');outer.addWidget(self.notice)
        aj=QWidget();al=QVBoxLayout(aj);self.query=line_edit(placeholder='전표번호 · 거래처 · 발송처 · 도착처 검색');al.addWidget(self.query)
        self.start=line_edit(placeholder='발송일 시작 (연-월-일)');self.end=line_edit(placeholder='발송일 끝 (연-월-일)')
        al.addWidget(flow(self.start,self.end,button('조회',self.reload),button('AJ 전표 등록',self.new_aj,primary=True)))
        split=QSplitter();self.aj_split=split;self.aj_table=table(['전표 · 발송일','업체 · 발송처 → 도착처','기재 수량','검수 · 실제 확인'],[],numeric_columns=(2,));split.addWidget(self.aj_table)
        self.aj_detail=label('전표를 선택해 주세요.');self.aj_detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);split.addWidget(scroll(self.aj_detail));split.setSizes([1100,500]);al.addWidget(split,1)
        self.aj_actions=[button('전표 정정',self.edit_aj),button('기재 수량 검수',lambda:self.confirm_aj(False)),button('실제 이동 수량 확인',lambda:self.confirm_aj(True)),button('원본·연결 관리',self.manage_files),button('전표 취소',self.cancel_aj,role='danger'),button('이력',lambda:self.show_history(self.selected_aj))]
        al.addWidget(flow(*self.aj_actions))
        self.tabs.addTab(aj,'AJ 전표')
        kpp=QWidget();kl=QVBoxLayout(kpp);self.company_filter=combo(store.references.list('companies'),lambda r:r['display_name']);self.customer_filter=combo(store.references.list('customers'),customer_caption)
        self.company_filter.setItemText(0,'우리 업체 · 전체');self.customer_filter.setItemText(0,'거래처 · 전체')
        self.size_filter=line_edit(placeholder='종류 · 규격 검색');self.cutoff=date_edit(date.today());kl.addWidget(flow(self.company_filter,self.customer_filter,self.size_filter,self.cutoff,button('조회',self.reload)))
        self.kpp_split=QSplitter();left=QWidget();ll=QVBoxLayout(left);ll.setContentsMargins(0,0,8,0);ll.addWidget(label('범위별 확인된 소계','section'));self.summary=label('');ll.addWidget(scroll(self.summary),1);self.kpp_split.addWidget(left)
        self.kpp_tabs=QTabWidget();self.account_table=table(['업체 · 거래처','장소 · 종류/규격','기초','출고 (+)','회수 (−)','조정 (±)','마감 잔량'],[],numeric_columns=(2,3,4,5,6));self.kpp_tabs.addTab(self.account_table,'장소별 잔량')
        self.movement_tables=[]
        for title in ('출고 내역','회수 내역','수량 조정 이력'):
            t=table(['효력일 · 구분','장소 · 종류/규격','수량','상태 · 근거'],[],numeric_columns=(2,));self.movement_tables.append(t);self.kpp_tabs.addTab(t,title)
        self.kpp_split.addWidget(self.kpp_tabs);self.kpp_split.setSizes([360,1250]);kl.addWidget(self.kpp_split,1)
        self.entry_detail=label('기초·출고·회수·조정을 구분합니다. 목록은 날짜 종료 시점 기준이며 일중 순서를 추정하지 않습니다.');kl.addWidget(self.entry_detail)
        kl.addWidget(flow(button('계정 등록',self.new_account),button('계정 연결 정정',self.relink_account),button('기초 잔량',lambda:self.new_entry(True)),button('출고·회수·조정',lambda:self.new_entry(False),primary=True),button('기록 정정',self.edit_entry),button('기록 취소',self.cancel_entry,role='danger'),button('보관 원본',self.manage_entry_files),button('이력',lambda:self.show_history(self.selected_entry))))
        self.tabs.addTab(kpp,'KPP 잔량 · 이동')
        self.query.textChanged.connect(self.reload);self.aj_table.currentCellChanged.connect(self.aj_selected)
        for t in self.movement_tables:t.currentCellChanged.connect(self.entry_selected)
        self.company_filter.currentIndexChanged.connect(self.reload);self.customer_filter.currentIndexChanged.connect(self.reload);self.size_filter.textChanged.connect(self.reload);self.cutoff.dateChanged.connect(self.reload);self.kpp_tabs.currentChanged.connect(self.entry_selected)
        self.summary.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
        self.aj_detail.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
        # Preserve readable controls/list minima; a small host scrolls the page
        # instead of compressing the actual ledger into a zero-height viewport.
        self.kpp_split.setMinimumHeight(360);self.kpp_tabs.setMinimumHeight(220)
        self.content=QWidget();self.content.setLayout(self.layout());self.content.setMinimumWidth(480)
        self.page_scroll=scroll(self.content);self.page_scroll.setAccessibleName('AJ·KPP 작업 화면 · 공간이 부족하면 스크롤')
        wrap=QVBoxLayout(self);wrap.setContentsMargins(0,0,0,0);wrap.addWidget(self.page_scroll)
        self.query.setAccessibleName('AJ 전표 검색');self.start.setAccessibleName('발송일 시작');self.end.setAccessibleName('발송일 끝')
        self.start.setToolTip('확인한 발송일 시작 · 연-월-일');self.end.setToolTip('확인한 발송일 끝 · 연-월-일')
        apply_design(self);self.reload()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'kpp_split'):self.kpp_split.setOrientation(Qt.Orientation.Vertical if self.width()<1000 else Qt.Orientation.Horizontal)
        if hasattr(self,'content'):self.content.setMinimumHeight(960 if self.width()<1000 else 700)
        if hasattr(self,'aj_split'):self.aj_split.setOrientation(Qt.Orientation.Vertical if self.width()<1000 else Qt.Orientation.Horizontal)
        if hasattr(self,'account_table'):
            header=self.account_table.horizontalHeader()
            header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive if self.width()<1100 else QHeaderView.ResizeMode.Stretch)
            header.setMinimumSectionSize(128)
    def may_leave(self):
        if self.editor is not None:self.editor.reject();return self.editor.result()==QDialog.DialogCode.Rejected and not self.editor.isVisible()
        return True
    def dialog(self,d):
        self.editor=d
        try:d.exec();self.reload()
        finally:self.editor=None
        return d
    def new_account(self):self.dialog(AccountEditor(self.store,self))
    def selected_account(self):
        i=self.account_table.currentRow();return self.accounts[i] if 0<=i<len(self.accounts) else None
    def relink_account(self):
        a=self.selected_account()
        if a:self.dialog(AccountEditor(self.store,self,a))
    def new_entry(self,opening=False):self.dialog(EntryEditor(self.store,self.store.pallets.accounts(),parent=self,opening=opening))
    def new_aj(self):self.dialog(AJEditor(self.store,parent=self))
    def edit_aj(self):
        if self.selected_aj:
            d=self.store.pallets.document(self.selected_aj)
            if d['state']!='cancelled':self.dialog(AJEditor(self.store,d,self))
    def edit_entry(self):
        if self.selected_entry:
            e=self.store.pallets.entry(self.selected_entry)
            if e['state']!='cancelled':self.dialog(EntryEditor(self.store,self.store.pallets.accounts(),e,self))
    def reload(self,*_):
        try:self._reload()
        except ShippingError as exc:self.notice.setText(str(exc))
    def _reload(self):
        p=self.store.pallets;q=self.query.text().casefold();old=self.selected_aj;old_entry=self.selected_entry;old_account=self.selected_account()
        for control,kind,caption,all_title in ((self.company_filter,'companies',lambda r:r['display_name'],'우리 업체 · 전체'),(self.customer_filter,'customers',customer_caption,'거래처 · 전체')):
            current=control.currentData();control.blockSignals(True);control.clear();control.addItem(all_title,'')
            for r in self.store.references.list(kind):control.addItem(caption(r),r['id'])
            control.setCurrentIndex(max(0,control.findData(current)));control.blockSignals(False)
        start=self.start.text();end=self.end.text()
        from uni_data.pallets.common import day
        if start:start=day(start)
        if end:end=day(end)
        if start and end and start>end:raise ShippingError('발송일 시작과 끝을 다시 확인해 주세요.')
        docs=p.documents();self.aj_rows=[]
        for d in docs:
            f=d['fields'];when=f['sent_day'];valid=True
            try:when=day(when)
            except ShippingError:valid=False
            source=p.source(d['id']) or {}
            if q and q not in (' '.join(f.values())+' '+(d['company'] or {}).get('name','')+' '+source.get('customer','')).casefold():continue
            # Unknown dates remain visible, distinctly labelled; never disappear.
            if valid and (start and when<start or end and when>end):continue
            self.aj_rows.append(d)
        rows=[];roles=[]
        for d in self.aj_rows:
            f=d['fields'];warnings=p.document_health(d);rows.append([f['number']+'\n'+(f['sent_day'] or '날짜 확인 필요'),(d['company']['name'] if d['company'] else '업체 미정')+'\n'+f['sender']+' → '+f['destination'],f['quantity'] or '미확인',('취소' if d['state']=='cancelled' else '임시' if d['state']=='draft' else '정식')+'\n'+' · '.join(warnings[:2])]);roles.append('cancelled' if d['state']=='cancelled' else 'warning' if warnings else None)
        index=next((i for i,d in enumerate(self.aj_rows) if d['id']==old),0);fill(self.aj_table,rows,numeric=(2,),roles=roles,selected=index)
        # A quantity correction has its own orange meaning even while selected.
        for i,d in enumerate(self.aj_rows):
            history=p.history(d['id'])
            quantities=[h['payload']['quantity'] for h in history if 'quantity' in h['payload']]
            if any(a!=b for a,b in zip(quantities,quantities[1:])):
                self.aj_table.item(i,2).setBackground(QColor('#FFDFC0'));self.aj_table.item(i,2).setForeground(QColor('#7A3100'))
        self.aj_selected()
        co=self.company_filter.currentData();cu=self.customer_filter.currentData();query=self.size_filter.text().casefold();cut=self.cutoff.date().toString('yyyy-MM-dd')
        self.accounts=[a for a in p.accounts() if (not co or a['company_id']==co) and (not cu or a['customer_id']==cu) and (not query or query in (a['kind']+' '+a['size']).casefold())]
        amounts=[];totals={};unconfirmed=0
        for a in self.accounts:
            b=p.project(a['id'],on_day=cut);health=p.account_health(a);amounts.append([a['company_name']+'\n'+a['customer_name'],a['place_name']+'\n'+a['kind']+' '+a['size']+('\n'+health if health else ''),b['opening'],b['out'],b['returns'],b['adjust'],str(b['balance']) if b['confirmed'] else '기초 미등록'])
            key=(a['company_id'],a['customer_id'],a['kind'],a['size']);title=a['company_name']+' / '+a['customer_name']+' / '+a['kind']+' '+a['size']
            group=totals.setdefault(key,[title,0,0,[]]);group[1]+=b['balance'] if b['confirmed'] else 0;group[2]+=not b['confirmed'];unconfirmed+=not b['confirmed']
            group[3].append(a['place_name']+': '+(str(b['balance'])+'장' if b['confirmed'] else '기초 미등록')+(' · '+health if health else ''))
        selected=next((i for i,a in enumerate(self.accounts) if old_account and a['id']==old_account['id']),0)
        fill(self.account_table,amounts,numeric=(2,3,4,5,6),selected=selected);self.summary.setText('\n\n'.join(t+'\n확인된 소계 '+str(n)+'장'+(' · 기초 미등록 '+str(u)+'곳' if u else '')+'\n'+'\n'.join(locations) for t,n,u,locations in totals.values()) or '등록한 계정이 없습니다.\n계정과 기초 잔량부터 입력해 주세요.')
        all_entries={a['id']:p.entries(a['id']) for a in self.accounts};self.entry_rows=[]
        for tab,allowed in zip(self.movement_tables,({'out'},{'return'},{'opening','adjust'})):
            entries=[e for a in self.accounts for e in all_entries[a['id']] if e['kind'] in allowed and e['day']<=cut];self.entry_rows.append(entries)
            rows=[]
            for e in entries:
                a=e['account_snapshot'];rows.append([e['day']+'\n'+KINDS[e['kind']],a['place_name']+'\n'+a['kind']+' '+a['size'],('−' if e['direction']<0 else '+')+e['quantity'],('취소' if e['state']=='cancelled' else '유효')+' · '+e['reason']+' '+e['memo']])
            selected=next((i for i,e in enumerate(entries) if e['id']==old_entry),0)
            fill(tab,rows,numeric=(2,),roles=['cancelled' if e['state']=='cancelled' else None for e in entries],selected=selected)
        self.entry_selected()
    def aj_selected(self,*_):
        i=self.aj_table.currentRow();d=self.aj_rows[i] if 0<=i<len(self.aj_rows) else None;self.selected_aj=d['id'] if d else None
        for index,b in enumerate(self.aj_actions):
            enabled=bool(d) and (index in (3,5) or d['state']!='cancelled' and (index not in (1,2) or d['state']=='ready'))
            b.setEnabled(enabled);b.setToolTip('전표를 선택해 주세요.' if not d else '정식 저장한 유효 전표에서 확인할 수 있습니다.' if not enabled else b.text())
        if not d:self.aj_detail.setText('조회된 내용이 없습니다.');return
        p=self.store.pallets;f=d['fields'];review=d['review'];actual=d['actual']
        self.aj_detail.setText('\n'.join(AJ_CAPTIONS[k]+': '+(f[k] or '미확인') for k in AJ_FIELDS)+'\n\n문서 기재: '+(f['quantity'] or '미확인')+'장\n사용자 검수: '+(review['quantity']+'장 · '+review['at'] if review else '미확인')+'\n실제 이동: '+(actual['quantity']+'장 · '+actual['day'] if actual else '미확인')+'\n\n'+'\n'.join(p.document_health(d))+'\n원본 '+str(len(p.files(d['id'])))+'개 · 전표 마감은 기존 출고에서 별도 처리')
    def entry_selected(self,*_):
        index=self.kpp_tabs.currentIndex()-1
        if index<0:self.selected_entry=None;return
        i=self.movement_tables[index].currentRow();entries=self.entry_rows[index] if index<len(self.entry_rows) else [];e=entries[i] if 0<=i<len(entries) else None;self.selected_entry=e['id'] if e else None
        if e:self.entry_detail.setText(e['day']+' · '+KINDS[e['kind']]+' '+e['quantity']+'장 · '+e['memo']+' · '+self.store.pallets.source_health(self.store.pallets.source(e['id'])))
    def show_history(self,identifier):
        if not identifier:return
        d=QDialog(self);d.setWindowTitle('원본 · 정정 · 확인 이력');layout=QVBoxLayout(d)
        lines=[]
        for e in self.store.pallets.history(identifier):
            payload=e['payload'];after=payload.get('after') or {};before=payload.get('before') or {}
            detail=[]
            if payload.get('reason'):detail.append('사유: '+payload['reason'])
            if after.get('quantity') is not None:detail.append('수량: '+str(before.get('quantity','미등록'))+' → '+after['quantity']+'장 / '+after.get('day',''))
            if payload.get('name'):detail.append('원본: '+payload['name'])
            if payload.get('quantity'):detail.append('기재 수량: '+payload['quantity']+'장')
            for key,caption in (('review','사용자 검수'),('actual','실제 확인')):
                if payload.get(key):detail.append(caption+': '+payload[key]['quantity']+'장 · '+payload[key]['at'][:19])
            if payload.get('revision'):detail.append('전표 저장 이력 '+str(payload['revision'])+'회')
            lines.append(e['at'][:19].replace('T',' ')+' · '+e['action']+'\n'+'\n'.join(detail))
        view=multiline_edit('\n\n'.join(lines),read_only=True);layout.addWidget(view);layout.addWidget(button('닫기',d.accept))
        from shipping_design import style_dialog
        style_dialog(d);fit_dialog(d,1000,750);self.dialog(d)
    def confirm_aj(self,actual):
        if not self.selected_aj:return
        doc=self.store.pallets.document(self.selected_aj)
        d=ActionDialog('실제 이동 수량 확인' if actual else '기재 수량 검수',self,quantity=True,actual=actual)
        basis=self.store.pallets.document_basis(doc)
        d.handler=lambda a:self.store.pallets.confirm_document(doc['id'],doc['revision'],a.qty.text(),actual=actual,effective_day=a.day.text(),note=a.note.text(),expected_basis=basis)
        self.dialog(d)
    def cancel_aj(self):
        if not self.selected_aj:return
        doc=self.store.pallets.document(self.selected_aj);d=ActionDialog('AJ 전표 취소 · 사유 필수',self)
        def perform(a):
            if not confirm(a,'AJ 전표 취소','연결된 출고·증빙 마감·KPP는 자동 취소되지 않습니다. 전표만 취소할까요?','전표 취소'):raise ShippingError('취소를 중지했습니다. 입력과 이전 기록은 유지합니다.')
            return self.store.pallets.cancel_document(doc['id'],doc['revision'],why=a.note.text())
        d.handler=perform;self.dialog(d)
    def cancel_entry(self):
        if not self.selected_entry:return
        e=self.store.pallets.entry(self.selected_entry);d=ActionDialog('KPP 기록 취소 · 사유 필수',self)
        def perform(a):
            if not confirm(a,'KPP 기록 취소','이후 모든 날짜의 잔량을 다시 검사합니다. 이전 기록은 보존합니다. 취소할까요?','기록 취소'):raise ShippingError('취소를 중지했습니다. 입력과 이전 기록은 유지합니다.')
            return self.store.pallets.save_entry(e['account_id'],e['kind'],e['day'],e['quantity'],identifier=e['id'],revision=e['revision'],why=a.note.text(),source=self.store.pallets.source(e['id']),cancel=True)
        d.handler=perform;self.dialog(d)
    def manage_files(self):
        if self.selected_aj:self.dialog(originals_dialog(self.store,self.selected_aj,self))
    def manage_entry_files(self):
        if self.selected_entry:self.dialog(originals_dialog(self.store,self.selected_entry,self))
        else:self.notice.setText('출고·회수·수량 조정 내역에서 원본을 확인할 기록을 선택해 주세요.')


class PalletPage(LegacyPalletPage):
    """AJ is unchanged; normal KPP input has no legacy account dependency."""
    def __init__(self,store,parent=None):
        super().__init__(store,parent)
        from kpp_movement_ui import MovementPage
        self.legacy_kpp=self.tabs.widget(1);self.tabs.removeTab(1)
        self.movements=MovementPage(store,self,legacy=self.show_legacy_kpp)
        self.tabs.addTab(self.movements,'KPP 출납')

    def show_legacy_kpp(self):
        from PySide6.QtWidgets import QPushButton
        d=QDialog(self);d.setWindowTitle('기존 KPP 기록 · 원본 · 이력');l=QVBoxLayout(d)
        l.addWidget(label('보존된 기존 장부입니다. 새 출납은 KPP 출납에서 등록합니다. 기존 정정·취소는 원래 장부 검증을 적용합니다.','muted'))
        l.addWidget(self.legacy_kpp);l.addWidget(button('닫기',d.accept))
        from shipping_design import style_dialog
        style_dialog(d);fit_dialog(d,1440,900)
        for b in self.legacy_kpp.findChildren(QPushButton):
            if b.text() in ('계정 등록','기초 잔량','출고·회수·조정'):b.hide()
        try:self.dialog(d)
        finally:self.legacy_kpp.setParent(self);self.legacy_kpp.hide()
        self.movements.reload()

    def may_leave(self):
        return self.movements.may_leave() and super().may_leave()
