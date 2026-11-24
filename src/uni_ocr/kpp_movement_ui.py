"""KPP movement-only forms borrowing the selected repository and common design."""
from copy import deepcopy
from datetime import date
from uuid import uuid4
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QWidget,QVBoxLayout,QComboBox,QDialog,QHeaderView
from uni_ui.design import label,button,line_edit,multiline_edit,date_edit,table,apply_design,mark_form_required
from uni_data.shipping_store import ShippingError
from pallet_ui import SafeDialog,combo,flow,fill
from reference_ui import confirm,customer_caption,place_caption
from catalog_ui import fit_dialog

KINDS={'out':'출고','return':'회수'}


class MovementEditor(SafeDialog):
    def __init__(self,store,parent=None,record=None):
        super().__init__(parent,'KPP 출납 정정' if record else 'KPP 출납 등록')
        self.store=store;self.record=record;self.operation_id=uuid4().hex
        v=record['value'] if record else {}
        self.day=date_edit(QDate.fromString(v['day'],'yyyy-MM-dd') if record else QDate.currentDate())
        self.kind=QComboBox()
        for k,n in KINDS.items():self.kind.addItem(n,k)
        self.kind.setCurrentIndex(max(0,self.kind.findData(v.get('kind'))))
        self.company=combo(store.references.list('companies'),lambda r:r['display_name'],v.get('company_id'),only_ready=True)
        self.customer=combo([r for r in store.references.list('customers') if r['state']=='ready'],customer_caption,v.get('customer_id'))
        self.place=QComboBox();self.customer.currentIndexChanged.connect(self.refresh_places);self.refresh_places(selected=v.get('place_id'))
        self.pallet_kind=line_edit(v.get('pallet_kind',''));self.size=line_edit(v.get('size',''));self.quantity=line_edit(v.get('quantity',''));self.memo=multiline_edit(v.get('memo',''));self.why=line_edit()
        for title,control in [('출납 날짜',self.day),('구분',self.kind),('우리 업체',self.company),('거래처',self.customer),('납품 장소',self.place),('파레트 종류',self.pallet_kind),('규격',self.size),('수량 (장) · 1 이상의 정수',self.quantity),('메모 · 선택',self.memo)]:
            self.form.addRow(title,control);control.setAccessibleName(title)
        if record:self.form.addRow('정정 사유 · 필수',self.why)
        self.required_labels=mark_form_required(self.form,[self.day,self.kind,self.company,self.customer,self.place,self.pallet_kind,self.size,self.quantity,*([self.why] if record else [])])
        self.notice.setText('계정·기초·잔량 없이 출고·회수만 기록합니다. 사용 중지 거래처·장소의 회수는 같은 조건의 과거 유효 출고가 필요합니다.')
        self.finish(self.save)
        from work_drafts import attach_movement
        attach_movement(self)

    def refresh_places(self,*_,selected=None):
        self.place.clear();self.place.addItem('직접 선택','')
        for r in self.store.references.list('places',customer_id=self.customer.currentData() or ''):
            if r['state']=='ready':self.place.addItem(place_caption(r)+(' · 사용 중지' if not r['active'] else ''),r['id'])
        if selected and self.place.findData(selected)<0:self.place.addItem('기존 연결 확인 필요',selected)
        self.place.setCurrentIndex(max(0,self.place.findData(selected)))

    def fields(self):
        return dict(day=self.day.date().toString('yyyy-MM-dd'),kind=self.kind.currentData(),company_id=self.company.currentData(),customer_id=self.customer.currentData(),place_id=self.place.currentData(),pallet_kind=self.pallet_kind.text(),size=self.size.text(),quantity=self.quantity.text(),memo=self.memo.toPlainText())
    def value(self):return self.fields(),self.why.text()
    def save(self):
        try:
            if self.draft_session.defer_incomplete():return
            from uni_data.kpp_movement.schema import validate_value
            v=self.fields();validate_value(v)
            if not confirm(self,'KPP 출납 저장',v['day']+' · '+KINDS[v['kind']]+' '+v['quantity']+'장\n이 출납 기록을 저장할까요? 잔량과 다른 업무 완료는 변경하지 않습니다.','저장'):return
            if self.record:
                from uni_data.pallets.common import reason
                reason(self.why.text())
            if not self.draft_session.begin():return
            r=self.record
            self.saved=self.store.movements.save(v,identifier=r['id'] if r else None,revision=r['revision'] if r else 0,why=self.why.text(),operation_id=self.operation_id)
            self.draft_session.finished(self.saved['id'])
        except ShippingError as exc:self.error(exc);return
        self.accept()


class MovementPage(QWidget):
    def __init__(self,store,parent=None,legacy=None):
        super().__init__(parent);self.store=store;self.legacy=legacy;self.editor=None;self.rows=[]
        l=QVBoxLayout(self);l.setSpacing(16)
        l.addWidget(label('KPP 출납','section'))
        l.addWidget(label('출고·회수 기록만 관리합니다. 계정·기초 잔량·잔량 계산은 사용하지 않습니다. 기존 장부와 이력은 별도로 보존됩니다.','muted'))
        self.start=line_edit(placeholder='시작일 · 연-월-일 (전체는 비움)');self.end=line_edit(placeholder='종료일 · 연-월-일 (전체는 비움)')
        self.kind=QComboBox();self.kind.addItem('출고·회수 전체','')
        for k,n in KINDS.items():self.kind.addItem(n,k)
        self.query=line_edit(placeholder='업체 · 거래처 · 장소 · 파레트 · 메모 검색')
        l.addWidget(flow(self.start,self.end,self.kind,self.query,button('조회',self.reload),button('출납 등록',self.new,primary=True)))
        self.table=table(['출납일','우리 업체','거래처 · 납품 장소','구분','파레트 · 규격','수량 (장)','메모 · 기록 상태'],[],numeric_columns=(5,))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        for i,width in enumerate((160,160,280,100,200,130,280)):self.table.setColumnWidth(i,width)
        self.table.setWordWrap(False)
        for w,name in ((self.start,'출납 조회 시작일'),(self.end,'출납 조회 종료일'),(self.query,'출납 검색')):
            w.setAccessibleName(name);w.setToolTip(name+' · 날짜는 연-월-일, 비우면 전체 조회')
        l.addWidget(self.table,1);self.table.setMinimumHeight(280);self.table.currentCellChanged.connect(self.selected)
        self.detail=label('조회된 내용이 없습니다.');l.addWidget(self.detail)
        self.edit_button=button('기록 정정',self.edit);self.cancel_button=button('기록 취소',self.cancel,role='danger');self.history_button=button('이력',self.history)
        l.addWidget(flow(self.edit_button,self.cancel_button,self.history_button,button('기존 기록 보기',legacy)))
        self.notice=label('','muted');l.addWidget(self.notice);apply_design(self);self.reload()
    def current(self):
        i=self.table.currentRow();return self.rows[i] if 0<=i<len(self.rows) else None
    def selected(self,*_):
        r=self.current()
        for b in (self.edit_button,self.cancel_button):b.setEnabled(bool(r) and r['state']!='cancelled')
        self.history_button.setEnabled(bool(r))
        if not r:self.detail.setText('조회된 내용이 없습니다.');return
        p=r['parties'];v=r['value'];self.detail.setText(p['customer_name']+' · '+p['place_name']+'\n'+p['place_address']+'\n'+('취소' if r['state']=='cancelled' else '기록됨')+' · '+self.store.movements.health(r)+'\n'+v['memo'])
    def reload(self,*_):
        old=self.current();selected=old['id'] if old else None
        try:rows=self.store.movements.list(start=self.start.text(),end=self.end.text(),kind=self.kind.currentData(),query=self.query.text())
        except ShippingError as exc:self.notice.setText(str(exc));return
        self.rows=rows;values=[];roles=[]
        for r in rows:
            v=r['value'];p=r['parties'];health=self.store.movements.health(r)
            values.append([v['day'],p['company_name'],p['customer_name']+'\n'+p['place_name'],KINDS[v['kind']],v['pallet_kind']+' · '+v['size'],v['quantity'],v['memo']+'\n'+('취소' if r['state']=='cancelled' else '기록됨')+(' · '+health if health else '')]);roles.append('cancelled' if r['state']=='cancelled' else 'warning' if health else None)
        fill(self.table,values,numeric=(5,),roles=roles,selected=next((i for i,r in enumerate(rows) if r['id']==selected),0));self.selected();self.notice.setText(str(len(rows))+'건 · 취소 기록과 이력도 보존합니다.')
    def dialog(self,d):
        self.editor=d
        try:d.exec();self.reload()
        finally:self.editor=None
    def new(self):self.dialog(MovementEditor(self.store,self))
    def edit(self):
        r=self.current()
        if r and r['state']!='cancelled':self.dialog(MovementEditor(self.store,self,r))
    def cancel(self):
        r=self.current()
        if not r or r['state']=='cancelled':return
        from pallet_ui import ActionDialog
        d=ActionDialog('KPP 출납 취소 · 사유 필수',self)
        key=uuid4().hex
        def perform(a):
            if not confirm(a,'KPP 출납 취소','이 기록만 취소하고 이전 값과 이력을 보존합니다. 다른 출납·출고·증빙은 바꾸지 않습니다. 취소할까요?','기록 취소'):raise ShippingError('취소를 중지했습니다. 입력과 이전 기록은 유지합니다.')
            return self.store.movements.save(r['value'],identifier=r['id'],revision=r['revision'],why=a.note.text(),cancel=True,operation_id=key)
        d.handler=perform;self.dialog(d)
    def history(self):
        r=self.current()
        if not r:return
        d=QDialog(self);d.setWindowTitle('KPP 출납 정정·취소 이력');l=QVBoxLayout(d);lines=[]
        for h in self.store.movements.history(r['id']):
            p=h['payload'];v=p['value'];s=p['parties'];lines.append(h['at']+' · '+{'register':'등록','correct':'정정','cancel':'취소'}[h['action']]+'\n'+v['day']+' · '+KINDS[v['kind']]+' '+v['quantity']+'장 · '+v['pallet_kind']+' '+v['size']+'\n'+s['company_name']+' / '+s['customer_name']+' / '+s['place_name']+'\n'+v['memo']+'\n사유: '+p['reason'])
        l.addWidget(multiline_edit('\n\n'.join(lines),read_only=True));l.addWidget(button('닫기',d.accept));apply_design(d);fit_dialog(d,960,720);self.dialog(d)
    def may_leave(self):
        if self.editor is not None:
            self.editor.reject();return not self.editor.isVisible()
        return True
