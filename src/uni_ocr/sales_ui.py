"""Persistent sales workbench; borrows uni_data, never writes original shipments."""
from copy import deepcopy
from datetime import date
from decimal import Decimal
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QWidget,QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QComboBox,
    QCheckBox,QSplitter,QTableWidgetItem,QHeaderView,QStackedWidget,QBoxLayout)
import _uni_ui_library
from uni_ui.design import apply_design,label,button,line_edit,multiline_edit,row,panel,scroll,table,date_edit,STATUS_ROLE
from uni_data.shipping_store import ShippingError
from uni_data.shipment_calculation import TAX,exact_sum
from uni_data.sales.common import amounts
from reference_ui import confirm
from catalog_ui import fit_dialog
from shipping_design import style_dialog
from ui_layout import FlowLayout

STATES={'draft':'검수 사본','confirmed':'판매 확정','cancelled':'판매 취소'}


def money(value):return format(Decimal(value),',f')if value else'미정'


def flow(*controls):
    w=QWidget();layout=FlowLayout(w,spacing=8)
    for c in controls:layout.addWidget(c)
    return w


def fill(view,rows,*,numeric=(),roles=()):
    view.blockSignals(True);view.setRowCount(len(rows))
    for r,values in enumerate(rows):
        for c,value in enumerate(values):
            item=QTableWidgetItem(str(value));item.setToolTip(str(value))
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c in numeric else Qt.AlignmentFlag.AlignLeft))
            if roles and roles[r]:item.setData(STATUS_ROLE,roles[r])
            view.setItem(r,c,item)
    view.blockSignals(False)


def show_text(parent,title,text):
    d=QDialog(parent);d.setWindowTitle(title);lay=QVBoxLayout(d)
    lay.addWidget(label(title,'section'));lay.addWidget(multiline_edit(text,read_only=True),1)
    lay.addWidget(button('닫기',d.accept));style_dialog(d);fit_dialog(d,1080,760);d.exec()


def describe(v):
    p=v['parties']
    return ('판매일: '+(v['day']or'미정')+' / '+STATES[v['state']]+'\n'+p['company_name']+' / '+p['customer_name']+
        '\n납품 장소: '+(p['place_address']or'미연결')+'\n'+ '\n'.join(
            l['name']+' / '+l['specification']+' / '+l['quantity']+' '+l['unit']+
            ' / 단가 '+(l['unit_price']or'미정')+' / 계산 '+(l['calculated']or'미정')+
            ' / 수기 '+(l['manual_amount']or'없음')+' / 최종 '+(l['final']or'미정')+' / '+TAX[l['tax']]+' / '+l['note']for l in v['lines'])+
        '\n메모: '+v['memo']+'\n사유: '+v['reason'])


class SourcePicker(QDialog):
    """Bounded metadata query; no original BLOB decoding or auto-selection."""
    def __init__(self,store,parent=None):
        super().__init__(parent);self.store=store;self.selected=None;self.existing=None;self.offset=0;self.rows=[]
        self.setWindowTitle('출고에서 판매 후보 불러오기');lay=QVBoxLayout(self);lay.setSpacing(16)
        lay.addWidget(label('출고 한 건의 전체 품목을 선택','section'))
        self.query=line_edit(placeholder='거래처 · 장소 · 품목 검색');lay.addWidget(self.query)
        self.list=table(['거래처','상차 / 하차 예정','전체 품목 수','판매 연결'],[]);lay.addWidget(self.list,1)
        self.notice=label('출고 선택은 판매 확정이 아닙니다. 판매일과 전체 품목을 직접 검수합니다.','muted');lay.addWidget(self.notice)
        self.take=button('현재 검수 사본에 불러오기',self.choose,primary=True,enabled=False)
        self.previous=button('이전 100건',lambda:self.move(-100));self.next=button('다음 100건',lambda:self.move(100))
        lay.addWidget(flow(self.previous,self.next,button('취소',self.reject),self.take))
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(180);self.timer.timeout.connect(self.reset)
        self.query.textChanged.connect(lambda *_:self.timer.start());self.list.currentCellChanged.connect(self.selection)
        style_dialog(self);fit_dialog(self,1160,720);self.reload()
    def reset(self):self.offset=0;self.reload()
    def move(self,n):self.offset=max(0,self.offset+n);self.reload()
    def reload(self):
        try:self.rows=self.store.sales.candidates(self.query.text(),offset=self.offset)
        except ShippingError as exc:self.notice.setText(str(exc));return
        fill(self.list,[(r['customer'],(r['loading_date']or'미정')+' / '+(r['unloading_date']or'미정'),r['item_count'],STATES.get(r['sale_state'],'선택 가능'))for r in self.rows],numeric=(2,))
        self.list.setCurrentCell(-1,-1);self.list.clearSelection();self.selection()
        self.previous.setEnabled(self.offset>0);self.next.setEnabled(len(self.rows)==100)
    def selection(self,*_):
        i=self.list.currentRow();r=self.rows[i]if 0<=i<len(self.rows)else None
        self.take.setEnabled(bool(r));self.take.setText('기존 판매 기록 열기'if r and r['sale_id']else'현재 검수 사본에 불러오기')
    def choose(self):
        i=self.list.currentRow()
        if not 0<=i<len(self.rows):return
        r=self.rows[i]
        try:
            if r['sale_id']:self.existing=self.store.sales.get(r['sale_id'])
            else:self.selected=self.store.sales.candidate(r['id'])
        except ShippingError as exc:self.notice.setText(str(exc));return
        self.accept()


class SalesEditor(QDialog):
    def __init__(self,store,value,parent=None,*,record=None,reopen=False):
        super().__init__(parent);self.store=store;self.base=deepcopy(value);self.record=record;self.reopen=reopen;self.saved=None;self.inputs=[]
        self.setWindowTitle('판매 다시 검수'if reopen else'판매 내용 검수 · 정정'if record and value['first_confirmed_at']else'판매 내용 검수')
        lay=QVBoxLayout(self);lay.setSpacing(16);lay.addWidget(label(self.windowTitle(),'section'))
        lay.addWidget(label('전체 품목을 함께 검수합니다. 판매 확정은 배송·증빙·입금·AJ·KPP 완료와 별개입니다.','muted'))
        body=QWidget();self.columns=QBoxLayout(QBoxLayout.Direction.LeftToRight,body);self.columns.setSpacing(24)
        left,body_lay=panel('판매에 사용할 값');right,rv=panel('출고 근거 · 현재 값과 비교');self.columns.addWidget(left,3);self.columns.addWidget(right,2)
        p=value['parties'];body_lay.addWidget(label(p['company_name']+' / '+p['customer_name'],'section'))
        body_lay.addWidget(label('업체·거래처는 원출고의 명시적 연결을 사용합니다. 장소·제품 기준정보 연결은 선택입니다.','muted'))
        self.known=QCheckBox('판매일 직접 선택');self.known.setChecked(bool(value['day']))
        self.day=date_edit(date.fromisoformat(value['day'])if value['day']else date.today());self.day.setEnabled(self.known.isChecked())
        self.day_stack=QStackedWidget();self.day_stack.addWidget(label('판매일 미정 · 예정일을 자동 사용하지 않습니다.','muted'));self.day_stack.addWidget(self.day)
        self.known.toggled.connect(self.day.setEnabled);self.known.toggled.connect(lambda b:self.day_stack.setCurrentIndex(int(b)));self.day_stack.setCurrentIndex(int(self.known.isChecked()))
        from uni_ui.design import field_label
        self.day_caption=field_label('판매일 · 판매 확정 시',self.day,required=True);body_lay.addWidget(self.day_caption)
        body_lay.addWidget(flow(self.known,self.day_stack))
        self.items=QWidget();self.items_lay=QVBoxLayout(self.items);self.items_lay.setContentsMargins(0,0,0,0);self.items_lay.setSpacing(16);body_lay.addWidget(self.items)
        self.build_lines()
        self.totals=label('');body_lay.addWidget(self.totals)
        self.basis=label('');rv.addWidget(self.basis)
        self.comparison=multiline_edit('현재 출고·단가 비교를 눌러 당시 값과 현재 값을 확인합니다. 조회만으로 판매값은 바뀌지 않습니다.',read_only=True);self.comparison.setMinimumHeight(240);rv.addWidget(self.comparison,1)
        rv.addWidget(flow(button('현재 출고·단가 비교',self.compare,icon_name='eye'),
            button('현재 출고 대조 · 근거만 반영',self.recheck),button('현재 출고 후보 다시 불러오기',self.reload_source)))
        body_lay.addWidget(label('검수 메모','muted'));self.memo=multiline_edit(value['memo']);self.memo.setMinimumHeight(96);body_lay.addWidget(self.memo)
        self.why=line_edit(placeholder='정정·취소 후 다시 검수 사유 · 필수');self.why.setEnabled(bool(value['first_confirmed_at']));body_lay.addWidget(self.why)
        self.why_caption=field_label('정정·다시 검수 사유',self.why,required=bool(value['first_confirmed_at']));body_lay.insertWidget(body_lay.indexOf(self.why),self.why_caption)
        self.body_scroll=scroll(body);lay.addWidget(self.body_scroll,1)
        self.notice=label('','warning');lay.addWidget(self.notice)
        self.draft_button=button('검수 사본 저장',lambda:self.save(False),icon_name='save',enabled=value['state']!='confirmed')
        self.confirm_button=button('전체 품목 판매 확정',lambda:self.save(True),primary=True,icon_name='check')
        lay.addWidget(flow(button('취소',self.reject),self.draft_button,self.confirm_button))
        self.known.toggled.connect(self.refresh);self.day.dateChanged.connect(self.refresh);self.why.textChanged.connect(self.refresh)
        style_dialog(self);fit_dialog(self,1320,900);self.initial=self.value();self.refresh()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.columns.setDirection(QBoxLayout.Direction.TopToBottom if self.width()<1100 else QBoxLayout.Direction.LeftToRight)
    def build_lines(self):
        while self.items_lay.count():
            item=self.items_lay.takeAt(0)
            if item.widget():item.widget().deleteLater()
        self.inputs=[];self.grid=table(['품목 · 규격','수량 · 단위','당시 단가','수기 최종 금액','세금 조건','품목 비고'],[])
        from uni_ui.design import mark_required_columns
        mark_required_columns(self.grid,{0:('품목명',' · 규격(선택)'),1:('박스 수·단위',''),2:('당시 단가','')},purpose='판매 확정 시 필수 · 검수 사본 저장은 기존 조건 유지')
        self.grid.setRowCount(len(self.base['lines']));self.grid.setMinimumHeight(280);self.grid.horizontalHeader().setMinimumSectionSize(152)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for c,width in enumerate((230,160,160,180,180,220)):self.grid.setColumnWidth(c,width)
        self.items_lay.addWidget(self.grid)
        for n,line in enumerate(self.base['lines'],1):
            controls={};self.grid.setRowHeight(n-1,128)
            for c,keys in enumerate((('name','specification'),('quantity','unit'),('unit_price',),('manual_amount',),('tax',),('note',))):
                cell=QWidget();layout=QVBoxLayout(cell);layout.setContentsMargins(4,4,4,4);layout.setSpacing(4)
                if keys==('tax',):cell.deleteLater();continue
                for k in keys:
                    edit=line_edit(line[k]);edit.setAccessibleName(str(n)+'행 '+self.grid.horizontalHeaderItem(c).text());edit.setToolTip('원문: '+line['original']['name']+' / '+line['original']['quantity']+' '+line['original']['unit']);controls[k]=edit;layout.addWidget(edit)
                    if k in ('name','quantity','unit','unit_price'):edit.setAccessibleName(edit.accessibleName()+' · 판매 확정 시 필수')
                    if k in ('quantity','unit_price','manual_amount'):edit.setAlignment(Qt.AlignmentFlag.AlignRight)
                    edit.textChanged.connect(self.refresh)
                self.grid.setCellWidget(n-1,c,cell)
            tax=QComboBox()
            for k,caption in TAX.items():tax.addItem(caption,k)
            tax.setCurrentIndex(tax.findData(line['tax']));tax.currentIndexChanged.connect(self.refresh);controls['tax']=tax
            cell=QWidget();layout=QVBoxLayout(cell);layout.setContentsMargins(4,4,4,4);tax.setMaximumHeight(48);layout.addWidget(tax);self.grid.setCellWidget(n-1,4,cell)
            self.inputs.append(controls)
    def value(self):
        v=deepcopy(self.base);v['day']=self.day.date().toString('yyyy-MM-dd')if self.known.isChecked()else'';v['memo']=self.memo.toPlainText()
        for line,controls in zip(v['lines'],self.inputs):
            for k,w in controls.items():line[k]=w.currentData()if k=='tax'else w.text()
        return dict(value=v,why=self.why.text())
    def refresh(self,*_):
        if not hasattr(self,'notice'):return
        v=self.value()['value'];errors=self.store.sales.confirmation_issues(v,self.record['value']if self.record else None)
        if self.reopen and not v['checked_basis']:errors.append('취소 후 재확정은 현재 출고 대조를 직접 완료해 주세요.')
        if v['first_confirmed_at']and not self.why.text().strip():errors.append('정정·다시 검수 사유를 입력해 주세요.')
        self.confirm_button.setEnabled(not errors);self.confirm_button.setToolTip('\n'.join(errors)or'전체 품목을 확인한 뒤 확정합니다.')
        self.notice.setText(('\n'.join(errors[:3])+('\n외 '+str(len(errors)-3)+'개 항목 · 전체 사유는 도움말에서 확인'if len(errors)>3 else''))or'전체 품목 검수 후 직접 확정해 주세요. 자동 완료·이동하지 않습니다.')
        self.notice.setToolTip('\n'.join(errors))
        result=[];groups={}
        for n,l in enumerate(v['lines'],1):
            try:
                a=amounts(l);groups.setdefault(l['tax'],[]).append(a['final']);result.append(str(n)+'행 계산 '+money(a['calculated'])+'원 / 최종 '+money(a['final'])+'원'+(' · 수기 금액'if l['manual_amount'].strip()else''))
            except ShippingError:result.append(str(n)+'행 수량·단가 확인 필요')
        self.totals.setText('\n'.join(result+[' / '.join(TAX[t]+': '+money(exact_sum(vals))+'원'for t,vals in groups.items())]))
        self.basis.setText('참고 예정일 · 상차 '+(v['basis']['dates']['loading_date']or'미정')+' / 하차 '+(v['basis']['dates']['unloading_date']or'미정')+'\n'+self.store.sales.health(v))
    def compare(self):
        v=self.value()['value']
        try:fresh=self.store.sales.capture(v['source_id'])
        except ShippingError as exc:self.notice.setText(str(exc));return
        old=v['basis']
        def items(s):return '\n'.join(i['name']+' / '+i['specification']+' / '+i['quantity']+' '+i['unit']for i in s['items'])
        lines=['예정일은 판매일이 아닙니다. 현재 단가를 조회해도 저장값을 바꾸지 않습니다.',
            '보관 당시 품목\n'+items(old),'현재 출고 품목\n'+items(fresh)]
        prices=self.store.catalog.list('prices')
        for n,l in enumerate(v['lines']):
            base=(old['calculation']or{}).get('lines',[]);binding=base[n].get('binding')if n<len(base)else None
            product=(binding or{}).get('product')or{};current=[]
            if product:
                for price in prices:
                    if price['product_id']==product['id']and price['customer_id']==v['parties']['customer_id']:
                        flags=self.store.catalog.issues(price)
                        current.append(price['amount']+'원 / '+TAX[price['tax']]+(' · 확인 필요'if flags or not price['active']or price['state']!='ready'else''))
            lines.append(l['name']+' / 판매 당시 단가 '+(l['unit_price']or'미정')+' / 수기 금액 '+(l['manual_amount']or'없음')+' / 현재 기준 단가 '+(' · '.join(current)or'참고 단가 없음'))
        self.comparison.setPlainText('\n\n'.join(lines))
    def recheck(self):
        if not confirm(self,'현재 출고 대조','현재 출고·품목·수량을 비교했나요? 판매값은 유지하고 대조 근거만 반영합니다. 최종 저장은 별도입니다.','근거 반영'):return
        try:self.base=self.store.sales.recheck(self.value()['value'])
        except ShippingError as exc:self.notice.setText(str(exc));return
        self.refresh()
    def reload_source(self):
        if not confirm(self,'현재 후보 다시 불러오기','현재 검수 품목·수량·단가 입력을 현재 출고 후보로 바꿀까요? 저장된 과거 판매 이력은 유지하며 판매일·메모는 유지합니다.','후보 다시 불러오기'):return
        try:fresh=self.store.sales.candidate(self.base['source_id'])
        except ShippingError as exc:self.notice.setText(str(exc));return
        current=self.value()['value']
        for k in ('basis','parties','lines'):current[k]=fresh[k]
        current['checked_basis']='';self.base=current;self.build_lines();self.refresh()
    def save(self,confirmed):
        if confirmed and not self.confirm_button.isEnabled():return
        if not confirm(self,'판매 확정 확인'if confirmed else'검수 사본 저장',
                '출고 전체 품목의 '+('판매를 확정할까요?'if confirmed else'검수 사본을 저장할까요?')+' 원래 출고와 배송·증빙·AJ·KPP 상태는 유지합니다.',
                '판매 확정'if confirmed else'저장'):return
        current=self.value()
        try:self.saved=self.store.sales.save(current['value'],identifier=self.record['id']if self.record else None,revision=self.record['revision']if self.record else 0,confirm=confirmed,why=current['why'],reopen=self.reopen)
        except ShippingError as exc:self.notice.setText(str(exc));return
        self.accept()
    def reject(self):
        if self.value()!=self.initial and not confirm(self,'미저장 입력','저장하지 않은 판매일·품목·금액·메모를 버리고 닫을까요?','변경 버리기'):return
        super().reject()


class SalesPage(QWidget):
    def __init__(self,store):
        super().__init__();self.store=store;self.rows=[];self.selected=None;self.offset=0;self.active_dialog=None
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);content=QWidget()
        lay=QVBoxLayout(content);lay.setContentsMargins(24,24,24,24);lay.setSpacing(16)
        self.page_scroll=scroll(content);outer.addWidget(self.page_scroll)
        lay.addWidget(flow(label('판매 실적 · 판매일보','title'),button('출고에서 후보 불러오기',self.new,primary=True,icon_name='plus')))
        lay.addWidget(label('판매일 직접 지정 · 출고 당시 값 보존 · 업체/세금 조건별 소계 · 청구·입금 완료와 별개','muted'))
        self.day=date_edit(date.today());self.all_days=QCheckBox('전체 판매일');self.undated=QCheckBox('판매일 미정 포함');self.undated.setChecked(True)
        self.company=QComboBox();self.refresh_companies()
        self.query=line_edit(placeholder='거래처 · 장소 · 품목 검색');self.state_filter=QComboBox();self.state_filter.addItem('상태 전체','')
        for key,caption in STATES.items():self.state_filter.addItem(caption,key)
        lay.addWidget(flow(self.day,self.all_days,self.company,self.query,self.state_filter,self.undated))
        self.summary=label('','section');lay.addWidget(self.summary)
        self.split=QSplitter();self.split.setChildrenCollapsible(False);lay.addWidget(self.split,1)
        left,lv=panel('판매 기록 · 출고별 한 행');self.list=table(['상태 · 확인','판매일','거래처 · 전체 품목','수량 · 박스','확정 금액'],[]);lv.addWidget(self.list,1)
        header=self.list.horizontalHeader();header.setMinimumSectionSize(144);header.setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        for c,width in ((0,170),(1,152),(3,100),(4,180)):header.setSectionResizeMode(c,QHeaderView.ResizeMode.Fixed);self.list.setColumnWidth(c,width)
        self.list.verticalHeader().setDefaultSectionSize(96)
        self.previous=button('이전 100건',lambda:self.move(-100));self.next=button('다음 100건',lambda:self.move(100));self.page_label=label('','muted');lv.addWidget(flow(self.previous,self.next,self.page_label))
        right,rv=panel('선택 판매 기록');self.details=multiline_edit('',read_only=True);rv.addWidget(self.details,1)
        self.edit=button('내용 검토 · 정정',self.edit_current,icon_name='pencil');self.history_button=button('전체 이력',self.history,icon_name='history');self.cancel_button=button('판매 취소',self.cancel,role='danger')
        rv.addWidget(flow(self.edit,self.history_button,self.cancel_button));self.split.addWidget(left);self.split.addWidget(right);self.split.setSizes([900,700])
        self.notice=label('','muted');lay.addWidget(self.notice)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(180);self.timer.timeout.connect(self.reset)
        self.query.textChanged.connect(lambda *_:self.timer.start())
        self.list.currentCellChanged.connect(self.selection)
        self.day.dateChanged.connect(self.reset);self.company.currentIndexChanged.connect(self.reset);self.state_filter.currentIndexChanged.connect(self.reset)
        self.all_days.toggled.connect(lambda b:self.day.setEnabled(not b));self.all_days.toggled.connect(self.reset);self.undated.toggled.connect(self.reset)
        apply_design(self);self.reload()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        vertical=self.width()<1100
        self.split.setOrientation(Qt.Orientation.Vertical if vertical else Qt.Orientation.Horizontal)
        self.split.setMinimumHeight(500 if vertical else 300)
    def filters(self):return dict(on_day=None if self.all_days.isChecked()else self.day.date().toString('yyyy-MM-dd'),company_id=self.company.currentData(),query=self.query.text(),state=self.state_filter.currentData(),undated=self.undated.isChecked())
    def refresh_companies(self):
        selected=self.company.currentData();self.company.blockSignals(True);self.company.clear();self.company.addItem('우리 업체 전체','')
        for c in self.store.references.list('companies'):self.company.addItem(c['display_name'],c['id'])
        self.company.setCurrentIndex(max(0,self.company.findData(selected)));self.company.blockSignals(False)
    def reset(self,*_):self.offset=0;self.reload()
    def move(self,n):self.offset=max(0,self.offset+n);self.reload()
    def reload(self,*_):
        keep=self.selected
        try:
            filters=self.filters();self.rows=self.store.sales.listing(offset=self.offset,**filters);s=self.store.sales.summary(**filters)
            self.summary.setText('확정 '+str(s['confirmed'])+'건 · '+str(s['boxes'])+'박스\n'+' / '.join(g['company_name']+' · '+TAX[g['tax']]+' '+money(g['amount'])+'원'for g in s['groups']))
            roles=[];values=[]
            for r in self.rows:
                v=r['value'];warning=self.store.sales.health(v);roles.append('cancelled'if v['state']=='cancelled'else'warning'if warning else'');groups={}
                if v['state']!='draft':
                    for l in v['lines']:groups.setdefault(l['tax'],[]).append(l['final'])
                total='\n'.join(TAX[t]+' '+money(exact_sum(vals))+'원'for t,vals in groups.items())or'검수 중'
                values.append((STATES[v['state']]+('\n'+warning if warning else''),v['day']or'미정',v['parties']['customer_name']+'\n'+' / '.join(l['name']for l in v['lines']),str(sum(amounts(l)['boxes']for l in v['lines']))if v['state']!='draft'else'검수 중',total))
            fill(self.list,values,numeric=(3,4),roles=roles)
            index=next((i for i,r in enumerate(self.rows)if r['id']==keep),-1);self.list.setCurrentCell(index,0 if index>=0 else-1)
            if index<0:self.list.clearSelection()
            self.page_label.setText(str(s['rows'])+'건 중 '+str(self.offset+1 if self.rows else 0)+'–'+str(self.offset+len(self.rows)))
            self.previous.setEnabled(self.offset>0);self.next.setEnabled(self.offset+len(self.rows)<s['rows']);self.notice.setText('조회된 내용이 없습니다.'if not self.rows else'검수 사본·취소 기록은 확정 소계에서 제외합니다. 세금 조건이 다른 금액은 합치지 않습니다.');self.selection()
        except ShippingError as exc:self.notice.setText(str(exc))
    def selection(self,*_):
        i=self.list.currentRow();r=self.rows[i]if 0<=i<len(self.rows)else None;self.selected=r['id']if r else None
        self.edit.setEnabled(bool(r));self.history_button.setEnabled(bool(r));self.cancel_button.setEnabled(bool(r and r['value']['state']=='confirmed'))
        self.edit.setText('다시 검수'if r and r['value']['state']=='cancelled'else'내용 검토 · 정정')
        self.details.setPlainText(describe(r['value'])+'\n'+self.store.sales.health(r['value'])if r else'기록을 선택해 주세요.')
    def dialog(self,d):
        self.active_dialog=d
        try:return d.exec()
        finally:self.active_dialog=None
    def new(self):
        d=SourcePicker(self.store,self)
        if self.dialog(d)!=QDialog.DialogCode.Accepted:return
        if d.existing:r=d.existing;self.open_editor(r)
        else:self.open_editor(None,d.selected)
    def open_editor(self,r,value=None):
        d=SalesEditor(self.store,r['value']if r else value,self,record=r,reopen=bool(r and r['value']['state']=='cancelled'))
        if self.dialog(d)==QDialog.DialogCode.Accepted:
            self.selected=d.saved['id'];self.reload()
            if not any(x['id']==self.selected for x in self.rows):self.notice.setText('저장했습니다. 현재 날짜·조회 조건과 달라 목록 밖에 있습니다. 조회 조건을 직접 바꾸면 확인할 수 있습니다.')
    def edit_current(self):
        if self.selected:
            try:self.open_editor(self.store.sales.get(self.selected))
            except ShippingError as exc:self.notice.setText(str(exc))
    def history(self):
        if not self.selected:return
        try:records=self.store.sales.history(self.selected)
        except ShippingError as exc:self.notice.setText(str(exc));return
        show_text(self,'판매 정정·취소·재확정 이력','\n\n'.join(e['at']+' · '+e['action']+'\n'+describe(e['value'])for e in records))
    def cancel(self):
        if not self.selected:return
        r=self.store.sales.get(self.selected)
        class CancellationDialog(QDialog):
            def reject(dialog):
                if reason.text()and not confirm(dialog,'미저장 입력','저장하지 않은 취소 사유를 버리고 닫을까요?','변경 버리기'):return
                super().reject()
        d=CancellationDialog(self);d.setWindowTitle('판매 취소 · 사유 필수');lay=QVBoxLayout(d);reason=line_edit(placeholder='취소 사유 · 필수');notice=label('출고·증빙·AJ·KPP는 유지하며 이전 판매 값과 이력을 보존합니다.','muted');lay.addWidget(notice)
        from uni_ui.design import field_label
        lay.addWidget(field_label('취소 사유',reason,required=True));lay.addWidget(reason)
        def save():
            if not confirm(d,'판매 취소 확인','이 판매 기록만 취소할까요? 이전 이력과 다른 업무 기록은 유지합니다.','판매 취소'):return
            try:self.store.sales.cancel(r['id'],r['revision'],reason.text())
            except ShippingError as exc:notice.setText(str(exc));return
            d.accept()
        b=button('판매 취소',save,role='danger',enabled=False);reason.textChanged.connect(lambda t:b.setEnabled(bool(t.strip())));lay.addWidget(flow(button('닫기',d.reject),b));style_dialog(d);fit_dialog(d,760,300)
        if self.dialog(d)==QDialog.DialogCode.Accepted:self.reload()
    def may_leave(self):return self.active_dialog is None
