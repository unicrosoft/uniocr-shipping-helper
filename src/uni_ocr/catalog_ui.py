"""Product/loading/current-price forms; explicit owner and no shipment writes."""
import json
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QFormLayout, QComboBox,
    QCheckBox, QSplitter, QTabBar, QStackedWidget, QTableWidgetItem)
import _uni_ui_library
from uni_ui.design import apply_design, label, button, line_edit, row, scroll, table
from uni_ui.design import field_label,AutomaticSaveState
from shipping_store import ShippingError
from uni_data.catalog_data import PRODUCT_FIELDS, PRICE_FIELDS
from reference_ui import ReferencePage, confirm, customer_caption

CAPTIONS = {'name':'제품명','spec':'규격','box_units':'박스당 제품 수량','unit':'단위',
    'loading':'확인한 1판당 박스 수','pallet_kind':'파레트 종류','pallet_size':'파레트 규격',
    'loading_note':'적재 기준 원래 문구','label_type':'라벨 종류','slots':'칸 수',
    'per_line':'한 줄당 제품 수량','formtec':'폼텍9 파일 이름','memo':'비고',
    'customer_id':'거래처','product_id':'제품 · 규격','amount':'박스당 단가 (원)','tax':'세금 포함 여부','note':'근거 · 비고'}
GROUPS = (('제품 기본 정보',('name','spec','box_units','unit')),
    ('적재 기준 · 준비 계산용',('loading_note','loading','pallet_kind','pallet_size')),
    ('라벨 정보 · 계산/파일 실행 미연결',('label_type','slots','per_line','formtec')),('비고',('memo',)))
TAX = {'unknown':'미확인','excluded':'별도','included':'포함'}


def fit_dialog(dialog,width,height):
    area=dialog.screen().availableGeometry()
    dialog.resize(min(width,area.width()-48),min(height,area.height()-48))


def product_caption(r):
    return (r['name'] or '제품명 미입력 · 임시')+' / '+(r['spec'] or '규격 미정')


class CatalogEditor(QDialog):
    def __init__(self, owner, kind, record=None, parent=None, *, seed=None, review=False):
        super().__init__(parent)
        self.owner=owner; self.kind=kind; self.record=record; self.saved=None; self.review=review
        self.required_fields=('name',) if kind=='products' else ('customer_id','product_id','amount')
        self.field_labels={}
        self.setWindowTitle(('제품' if kind=='products' else '현재 단가')+(' 수정' if record else ' 등록'))
        self.resize(880,800); self.setMinimumSize(560,400)
        fields=PRODUCT_FIELDS if kind=='products' else PRICE_FIELDS
        self.source={f:record[f] for f in fields} if record else dict.fromkeys(fields,'')
        if kind=='prices' and not record:self.source['tax']='unknown'
        if seed:self.source.update(seed)
        outer=QVBoxLayout(self);outer.setSpacing(16);outer.addWidget(label(self.windowTitle(),'section'))
        self.notice=label('저장한 기준은 과거 출고·실제 파레트 출고 수량·전표 완료를 자동 변경하지 않습니다.','muted')
        outer.addWidget(self.notice); body=QWidget(); layout=QVBoxLayout(body);layout.setSpacing(24)
        self.inputs={}; self.selected_revisions={}
        if kind=='products':
            for heading, keys in GROUPS:
                group=QWidget(); form=QFormLayout(group);form.setSpacing(16)
                for key in keys:
                    control=line_edit(self.source[key]);control.setAccessibleName(CAPTIONS[key])
                    self.inputs[key]=control;self.field_labels[key]=field_label(CAPTIONS[key],control,required=key in self.required_fields);form.addRow(self.field_labels[key],control)
                if heading.startswith('라벨'):
                    fold=button('라벨 정보 펼치기');fold.clicked.connect(lambda _,g=group:g.setVisible(not g.isVisible()))
                    layout.addWidget(fold);group.hide()
                else:layout.addWidget(label(heading,'section'))
                layout.addWidget(group)
        else:
            group=QWidget();form=QFormLayout(group);form.setSpacing(16)
            for key,records,caption in (
                ('customer_id',owner.references.list('customers'),customer_caption),
                ('product_id',owner.catalog.list('products'),product_caption)):
                control=QComboBox();control.addItem('직접 선택',None)
                for r in records:
                    if r['active'] and r['state']=='ready' or r['id']==self.source[key]:
                        control.addItem(caption(r)+(' · 사용 상태 확인 필요' if not r['active'] or r['state']!='ready' else ''),r['id'])
                        self.selected_revisions[(key,r['id'])]=r['revision']
                index=control.findData(self.source[key]);control.setCurrentIndex(max(0,index))
                if self.source[key] and index<0:control.addItem('기존 연결 확인 필요',self.source[key]);control.setCurrentIndex(control.count()-1)
                control.setAccessibleName(CAPTIONS[key]);self.inputs[key]=control;self.field_labels[key]=field_label(CAPTIONS[key],control,required=True);form.addRow(self.field_labels[key],control)
            for key in ('amount','note'):
                self.inputs[key]=line_edit(self.source[key]);self.field_labels[key]=field_label(CAPTIONS[key],self.inputs[key],required=key in self.required_fields);form.addRow(self.field_labels[key],self.inputs[key])
            control=QComboBox()
            for k,v in TAX.items():control.addItem(v,k)
            control.setCurrentIndex(control.findData(self.source['tax']));self.inputs['tax']=control;form.addRow(CAPTIONS['tax'],control)
            layout.addWidget(group);layout.addWidget(label('현재 단가만 관리합니다. 출고 당시 단가·금액 연결은 별도 단계입니다. 세액·청구액을 자동 생성하지 않습니다.','muted'))
        self.state=QComboBox();self.state.addItem('임시 저장','draft');self.state.addItem('정식 저장','ready')
        self.state.setCurrentIndex(self.state.findData(record['state'] if record else 'draft'))
        self.active=QCheckBox('사용 중');self.active.setChecked(bool(record['active']) if record else True)
        layout.addWidget(row(label('저장 구분 (자동)'),self.state,self.active));layout.addStretch()
        outer.addWidget(scroll(body),1)
        self.save_button=button('검수 내용 적용' if review else '저장',self.save,primary=True,icon_name='save')
        outer.addWidget(row(button('취소',self.reject,icon_name='x'),self.save_button))
        for key,control in self.inputs.items():
            if hasattr(control,'setMaxLength'):
                control.setMaxLength(2147483647);control.setText(self.source[key])
        self.auto_save_state=AutomaticSaveState(self.state,[self.inputs[k] for k in self.required_fields],self)
        from uni_ui.design import MissingFieldsNotice
        self.missing_notice=MissingFieldsNotice(self,self.auto_save_state.missing,changed=self.auto_save_state.changed)
        outer.insertWidget(outer.count()-1,self.missing_notice)
        from work_action_boundary import install
        install(self,outer,'catalog_review' if review else 'reference')
        self.initial=self.value()
        from shipping_design import style_dialog
        style_dialog(self)
        fit_dialog(self,880,800)
        if kind=='prices' and not review:
            from work_link_drafts import attach
            attach(self,'price_form')

    def value(self):
        return ({k:(c.currentData() or '') if isinstance(c,QComboBox) else c.text() for k,c in self.inputs.items()},self.state.currentData(),self.active.isChecked())

    def decision(self):
        self.auto_save_state.refresh()
        values,state,active=self.value()
        expected=tuple(self.selected_revisions.get((key,values[key]),0) for key in ('customer_id','product_id')) if self.kind=='prices' else None
        return dict(kind=self.kind,values=values,state=state,active=active,identifier=self.record['id'] if self.record else None,
                    revision=self.record['revision'] if self.record else 0,expected=expected)

    def save(self):
        if hasattr(self,'link_drafts') and self.link_drafts.save_instead():return
        from uni_data.catalog_data import check_values
        d=self.decision()
        try:
            check_values(self.kind,d['values'],d['state'])
            if self.review:self.saved=d
            else:
                if hasattr(self,'draft_session') and not self.draft_session.begin():return
                d.pop('kind');self.saved=self.owner.catalog.save(self.kind,**d)
        except ShippingError as exc:
            self.notice.setStyleSheet('color:#B42318');self.notice.setText('저장하지 못했습니다. '+str(exc));return
        if hasattr(self,'draft_session'):self.draft_session.finished(self.saved['id'])
        self.accept()

    def reject(self):
        from work_input_guard import leave_once
        with leave_once(self) as allowed:
            if not allowed:return
            if self.value()!=self.initial and not confirm(self,'미저장 입력','저장하지 않은 입력을 버리고 닫을까요?','변경 버리기'):return
            super().reject()


class CatalogPage(QWidget):
    changed=Signal()
    def __init__(self,store,parent=None):
        super().__init__(parent);self.store=store;self.editor=None;self.rows=[];self.selected_id=None
        outer=QVBoxLayout(self);outer.setContentsMargins(24,24,24,24);outer.setSpacing(16)
        outer.addWidget(label('제품·적재 기준 / 현재 단가','title'))
        self.kind=QComboBox();self.kind.addItem('제품·규격·적재 기준','products');self.kind.addItem('거래처별 현재 단가','prices')
        self.query=line_edit(placeholder='제품 · 규격 · 거래처 검색')
        outer.addWidget(row(self.kind,self.query,button('등록',self.edit,primary=True,icon_name='plus'),button('xlsx 가져오기',self.import_xlsx,icon_name='file-text')))
        split=QSplitter();self.table=table(['제품 · 규격','거래처 / 적재 기준','현재 단가 / 포장','상태'],[],numeric_columns=(2,))
        split.addWidget(self.table);self.detail=label('목록에서 선택해 주세요.');self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        split.addWidget(scroll(self.detail));split.setSizes([1050,550]);outer.addWidget(split,1)
        self.notice=label('현재 단가·준비용 적재 기준입니다. 실제 출고·증빙·당시 금액은 자동 변경하지 않습니다.','muted');outer.addWidget(self.notice)
        self.edit_button=button('수정',lambda:self.edit(self.selected_id),icon_name='pencil')
        self.toggle_button=button('사용 중지 / 다시 사용',self.toggle)
        self.history_button=button('변경 이력',self.history,icon_name='history')
        outer.addWidget(row(self.edit_button,self.toggle_button,self.history_button))
        self.kind.currentIndexChanged.connect(self.reload);self.query.textChanged.connect(self.reload);self.table.currentCellChanged.connect(self.selected)
        apply_design(self);self.reload()

    def reload(self,*_,select=None):
        selected=select or self.selected_id;kind=self.kind.currentData()
        try:
            rows=self.store.catalog.list(kind)
            customers={r['id']:r for r in self.store.references.list('customers')}
            products={r['id']:r for r in self.store.catalog.list('products')}
            display=[]
            for r in rows:
                if kind=='products':values=[product_caption(r),r['loading']+'박스/판' if r['loading'] else '적재 미정',r['box_units'] or '포장 미정']
                else:
                    basis=json.loads(r['basis_json'])
                    p=products.get(r['product_id'],basis['product']);c=customers.get(r['customer_id'],basis['customer'])
                    values=[product_caption(p),customer_caption(c), (r['amount']+'원' if r['amount'] else '미정')+' · '+TAX[r['tax']]]
                status=('정식' if r['state']=='ready' else '임시')+' · '+('사용 중' if r['active'] else '중지')
                issues=self.store.catalog.issues(r) if kind=='prices' else []
                values.append(status+(' · '+' / '.join(issues) if issues else ''))
                if self.query.text().strip().casefold() in ' '.join(values).casefold():display.append((r,values))
            self.rows=[r for r,_ in display];self.table.blockSignals(True);self.table.setRowCount(len(display))
            for i,(_,values) in enumerate(display):
                for j,value in enumerate(values):
                    item=QTableWidgetItem(value);item.setToolTip(value)
                    if j==2:item.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
                    self.table.setItem(i,j,item)
            index=next((i for i,r in enumerate(self.rows) if r['id']==selected),0 if self.rows else -1)
            self.table.setCurrentCell(index,0)
        except ShippingError as exc:self.notice.setText(str(exc))
        finally:self.table.blockSignals(False)
        self.selected()

    def selected(self,*_):
        i=self.table.currentRow();r=self.rows[i] if 0<=i<len(self.rows) else None
        self.selected_id=r['id'] if r else None
        for b in (self.edit_button,self.toggle_button,self.history_button):b.setEnabled(r is not None)
        if r:
            fields=PRODUCT_FIELDS if self.kind.currentData()=='products' else ('amount','tax','note')
            self.detail.setText('\n\n'.join(CAPTIONS[f]+': '+(TAX.get(r[f],r[f]) if f=='tax' else r[f] or '미정') for f in fields))
        else:self.detail.setText('조회된 내용이 없습니다.')

    def edit(self,identifier=None):
        if isinstance(identifier,bool):identifier=None
        try:
            r=self.store.catalog.get(self.kind.currentData(),identifier) if identifier else None
            self.editor=CatalogEditor(self.store,self.kind.currentData(),r,self)
            if self.editor.exec():self.reload(select=self.editor.saved['id']);self.changed.emit()
        except ShippingError as exc:self.notice.setText(str(exc))
        finally:self.editor=None

    def toggle(self):
        if not self.selected_id:return
        try:
            kind=self.kind.currentData();r=self.store.catalog.get(kind,self.selected_id)
            if not confirm(self,'사용 상태 변경','기존 출고와 변경 이력을 보존하며 사용 상태만 바꿀까요?','변경'):return
            self.store.catalog.set_active(kind,r['id'],r['revision'],not bool(r['active']))
            self.reload();self.changed.emit()
        except ShippingError as exc:self.notice.setText(str(exc))

    def history(self):
        if not self.selected_id:return
        try:
            records=self.store.catalog.history(self.kind.currentData(),self.selected_id)
            d=QDialog(self);d.setWindowTitle('변경 이력');d.resize(900,700);v=QVBoxLayout(d);body=QWidget();content=QVBoxLayout(body)
            for e in records:
                before=json.loads(e['before_json']);after=json.loads(e['after_json'])
                keys=PRODUCT_FIELDS if e['kind']=='products' else PRICE_FIELDS
                changes=[CAPTIONS[k]+': '+((before or {}).get(k,'미등록') or '미정')+' → '+(after.get(k,'') or '미정') for k in keys if (before or {}).get(k)!=after.get(k)]
                changes += ['사용 상태: '+('사용 중' if after['active'] else '중지'),'저장 구분: '+('정식' if after['state']=='ready' else '임시')]
                # IDs are internal. Selection snapshots remain in storage, while
                # human names are displayed in history.
                if e['kind']=='prices':
                    basis=json.loads(after['basis_json']);changes=[s for s in changes if not s.startswith(('거래처:','제품 · 규격:'))]
                    changes.insert(0,customer_caption(basis['customer'])+' / '+product_caption(basis['product']))
                content.addWidget(label(e['at']+'\n'+'\n'.join(changes)))
            content.addStretch();v.addWidget(scroll(body),1);v.addWidget(button('닫기',d.accept))
            from shipping_design import style_dialog
            style_dialog(d);d.exec()
        except ShippingError as exc:self.notice.setText(str(exc))

    def import_xlsx(self):
        from catalog_import_ui import ImportDialog
        self.editor=ImportDialog(self.store,self)
        try:
            self.editor.exec();self.reload();self.changed.emit()
        finally:self.editor=None

    def may_leave(self):
        if self.editor is not None and self.editor.isVisible():
            self.editor.reject();return not self.editor.isVisible()
        return True


class ReferenceHub(QWidget):
    def __init__(self,reference,catalog):
        super().__init__();self.reference=reference;self.catalog=catalog
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0)
        self.tabs=QTabBar();self.tabs.addTab('우리 업체·거래처·납품 장소');self.tabs.addTab('제품·적재 기준·현재 단가')
        self.stack=QStackedWidget();self.stack.addWidget(reference);self.stack.addWidget(catalog)
        outer.addWidget(self.tabs);outer.addWidget(self.stack,1);self.tabs.currentChanged.connect(self.switch)
        apply_design(self)

    def switch(self,index):
        if not self.stack.currentWidget().may_leave():
            self.tabs.blockSignals(True);self.tabs.setCurrentIndex(self.stack.currentIndex());self.tabs.blockSignals(False);return
        self.stack.setCurrentIndex(index)
        if index==1:self.catalog.reload()

    def may_leave(self):return self.reference.may_leave() and self.catalog.may_leave()
