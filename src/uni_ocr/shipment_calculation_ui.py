"""Product/price selection in the existing shipment editor's owned draft."""
from copy import deepcopy
from decimal import Decimal

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QFormLayout, QSplitter,
                              QTableWidgetItem, QCheckBox, QAbstractItemView,QSizePolicy,QLabel,QLayout)
import _uni_ui_library
from uni_ui.design import label, button, line_edit, row, scroll, table, Prompt
from uni_data import shipment_calculation as calc
from shipping_store import ShippingError

KEY = int(Qt.ItemDataRole.UserRole) + 180


def money(value):
    if value is None or value == '': return '미정'
    left, dot, right = format(Decimal(value.replace(',', '')), 'f').partition('.')
    return format(int(left), ',') + dot + right


def same_product_basis(left,right):
    if not left or not right:return False
    for key in calc.PRODUCT:
        if key=='revision':continue
        a,b=left[key],right[key]
        if key in ('loading','box_units'):
            a=Decimal(calc.number(a)) if a.strip() else None
            b=Decimal(calc.number(b)) if b.strip() else None
        if a!=b:return False
    return True


def style(dialog, width, height):
    from shipping_design import style_dialog
    style_dialog(dialog)
    area = dialog.screen().availableGeometry()
    dialog.resize(min(width, area.width()-48), min(height, area.height()-48))


def discard(parent, body):
    d = Prompt(parent, '미저장 입력', body, (('계속 편집','cancel'),('변경 버리기','confirm')))
    d.exec()
    return d.choice == 'confirm'


class ProductPicker(QDialog):
    def __init__(self, controller):
        super().__init__(controller.editor)
        self.controller = controller; self.selected = None; self.result_binding = None
        self.setWindowTitle('제품 선택 · 현재 행의 계산 후보')
        layout = QVBoxLayout(self); layout.addWidget(label(self.windowTitle(), 'section'))
        body=QWidget();body.setMinimumHeight(400);contents=QVBoxLayout(body);contents.setContentsMargins(0,0,0,0);contents.setSpacing(16)
        contents.addWidget(label('현재 출고의 선택 행에만 반영합니다. 수량·기존 단위와 수기값은 유지합니다.', 'muted'))
        self.query = line_edit(placeholder='제품명 · 규격 검색'); contents.addWidget(self.query)
        self.list = table(['제품 · 규격','박스당 현재 단가','적재 기준'], []);self.list.setMinimumHeight(160);contents.addWidget(self.list, 1)
        self.compare = label('제품을 직접 선택해 주세요.');self.compare.setMinimumWidth(0)
        self.compare.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Minimum)
        comparison=scroll(self.compare);comparison.setMinimumHeight(64);comparison.setMaximumHeight(160);contents.addWidget(comparison)
        self.body_scroll=scroll(body);layout.addWidget(self.body_scroll,1)
        self.apply_button = button('현재 행의 후보로 선택', self.apply, primary=True)
        layout.addWidget(row(button('취소', self.reject), self.apply_button))
        # Resolve once per open, not on every selection/keystroke.
        self.candidates = [calc.selected(controller.editor.store, p['id'], controller.customer_id())
                           for p in controller.editor.store.catalog.list('products') if p['state']=='ready' and p['active']]
        self.query.textChanged.connect(self.reload); self.list.currentCellChanged.connect(self.selection)
        style(self, 1000, 700); self.reload()

    def reload(self):
        text = self.query.text().casefold()
        self.filtered = [v for v in self.candidates if text in (v['product']['name']+' '+v['product']['spec']).casefold()]
        with QSignalBlocker(self.list):
            self.list.setRowCount(len(self.filtered))
            for r, b in enumerate(self.filtered):
                p=b['product']; price=b['price']
                values=(p['name']+' / '+p['spec'], money(price['amount_decimal'])+'원' if price else '현재 단가 없음', p['loading']+'박스/판' if p['loading'] else '적재 미정')
                for c,v in enumerate(values): self.list.setItem(r,c,QTableWidgetItem(v))
            self.list.setCurrentCell(-1,-1); self.list.clearSelection()
        self.selection()

    def selection(self, *_):
        index=self.list.currentRow(); self.selected=self.filtered[index] if 0<=index<len(self.filtered) else None
        self.apply_button.setEnabled(self.selected is not None)
        if self.selected:
            before=self.controller.current()['item']; p=self.selected['product']
            self.compare.setText('현재: '+before['name']+' / '+before['specification']+'\n선택 후보: '+p['name']+' / '+p['spec']+
                                 '\n수량·단위 유지: '+before['quantity']+' '+before['unit']+'\n후보 선택·행 계산 반영·출고 저장은 각각 직접 누릅니다.')
        else: self.compare.setText('제품을 직접 선택해 주세요.')

    def apply(self):
        if self.selected is not None:
            self.result_binding=deepcopy(self.selected); self.accept()


class PriceComparison(QDialog):
    def __init__(self, controller):
        super().__init__(controller.editor); self.controller=controller; self.candidate=controller.current_candidate(); self.taken=False
        self.setWindowTitle('저장 당시 값 / 현재 단가 비교')
        line=controller.current(); b=line['binding'] or {}; a=line['applied'] or {}; captured=b.get('price') or {}
        now=(self.candidate or {}).get('price') or {}
        layout=QVBoxLayout(self); layout.addWidget(label(self.windowTitle(),'section'))
        rows=[['박스당 단가',money(captured.get('amount_decimal'))+'원',money(a.get('unit_price'))+'원',money(now.get('amount_decimal'))+'원'],
              ['세금 조건',calc.TAX.get(captured.get('tax'),'미확인'),calc.TAX.get(a.get('tax'),'미확인'),calc.TAX.get(now.get('tax'),'미확인')]]
        layout.addWidget(table(['비교 항목','선택 당시 기준','이번 출고 적용값','현재 기준정보'],rows),1)
        layout.addWidget(label('현재 단가 조회만으로 출고를 바꾸지 않습니다. 수기 금액은 유지하며 행 확인·출고 저장은 별도입니다.','muted'))
        same_product=bool(self.candidate and same_product_basis(self.candidate['product'],b.get('product')))
        if now and not same_product:layout.addWidget(label('제품 기준도 변경되었습니다. 제품 선택에서 변경 전후를 먼저 확인해 주세요.'))
        self.take=button('현재 단가를 후보로 가져오기',self.apply,primary=True,enabled=bool(now) and same_product)
        layout.addWidget(row(button('닫기',self.reject),self.take)); style(self,1000,540)

    def apply(self):
        c=self.controller; line=c.current(); previous=calc.draft(line)
        # Price refresh must not silently refresh product/loading or overwrite
        # manual amounts. Re-select product separately for changed product basis.
        binding=deepcopy(line['binding']); binding['price']=self.candidate['price']; binding['customer']=self.candidate['customer']
        line['binding']=binding
        previous['unit_price']=binding['price']['amount']
        line['pending']=previous; c.active=True; self.taken=True; self.accept()


class PlanAdjustment(QDialog):
    def __init__(self, controller):
        super().__init__(controller.editor); self.controller=controller; self.applied=False
        self.setWindowTitle('준비수량 수기 정정')
        payload=controller.value(); summary=calc.summary(payload,controller.customer_id()); current=(payload or {}).get('plan') or summary
        layout=QVBoxLayout(self); layout.addWidget(label(self.windowTitle(),'section'))
        layout.addWidget(label('계산값 '+str(summary['pallets'])+'판 + '+str(summary['loose'])+'박스 (총 '+str(summary['boxes'])+'박스)\n실제 외부 출고·전표 마감과 별개이며 품목 수량은 바꾸지 않습니다.'))
        body=QWidget(); form=QFormLayout(body);form.setSpacing(16)
        self.pallets=line_edit(str(current['pallets']));self.loose=line_edit(str(current['loose']));self.note=line_edit()
        self.note.setMaxLength(2_147_483_647);self.note.setText(current.get('note',''))
        form.addRow('준비 파레트 수',self.pallets);form.addRow('나머지 박스',self.loose);form.addRow('정정 메모 (선택)',self.note)
        from uni_ui.design import mark_form_required
        self.required_labels=mark_form_required(form,[self.pallets,self.loose])
        layout.addWidget(scroll(body),1);self.error=label('');layout.addWidget(self.error)
        layout.addWidget(row(button('취소',self.reject),button('이번 편집에 반영',self.apply,primary=True)))
        self.initial=self.values();style(self,800,540)

    def values(self): return self.pallets.text(),self.loose.text(),self.note.text()

    def apply(self):
        try:
            a,b,n=self.values()
            if any(not v.isascii() or not v.isdigit() or len(v)>100 for v in (a,b)):raise ShippingError('준비수량은 0 이상의 정수로 입력해 주세요.')
            c=self.controller; c.active=True; payload=c.value();calc.set_plan(payload,int(a),int(b),n);c.plan=payload['plan'];self.applied=True;self.accept()
        except ShippingError as exc:self.error.setText(str(exc)+' 입력은 유지합니다.')

    def reject(self):
        if self.values()!=self.initial and not discard(self,'반영하지 않은 준비수량 정정을 버릴까요?'):return
        super().reject()


class CalculationPanel:
    def __init__(self, editor, page, *, expand=True):
        self.editor=editor;self.active=editor.record.calculation is not None;self.loading=False;self.lines={};self.plan=None
        self.expand_editor=expand
        payload=deepcopy(editor.record.calculation)
        if payload:
            calc.validate(payload,editor.record.items);self.plan=payload['plan']
        for r in range(editor.items.rowCount()):
            line=payload['lines'][r] if payload else calc.new_line(editor.record.items[r]); self.lines[line['key']]=line
            self.set_key(r,line['key'])
        self.original_layout=page.layout();self.original_layout.removeWidget(editor.items)
        self.choose_button=button('선택 행 제품 선택',self.choose,primary=True,icon_name='package')
        self.original_layout.insertWidget(1,self.choose_button)
        self.split=QSplitter();self.split.setChildrenCollapsible(False)
        self.split.addWidget(editor.items);right=QWidget();rv=QVBoxLayout(right);rv.setContentsMargins(8,0,0,0);rv.setSpacing(8)
        body=QWidget();pv=QVBoxLayout(body);pv.setContentsMargins(0,0,8,0);pv.setSpacing(16)
        self.status=label('');pv.addWidget(row(label('선택 행 · 계산','section'),self.status))
        self.source=label('');self.compare_button=button('단가 비교',self.compare,icon_name='eye');pv.addWidget(row(self.source,self.compare_button))
        self.proposal=label('');self.proposal.setStyleSheet('background:#EFF8FF;color:#182230;padding:16px;');pv.addWidget(self.proposal)
        form=QFormLayout();form.setSpacing(16);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.unit_price=line_edit();self.unit_price.setAccessibleName('박스당 적용단가')
        form.addRow('박스당 적용단가 (원)',self.unit_price);pv.addLayout(form)
        from uni_ui.design import mark_form_required
        self.required_labels=mark_form_required(form,[self.unit_price])
        self.required_labels[self.unit_price].setToolTip('현재 행에 계산을 반영할 때 필수 · 출고 저장 전체의 필수 조건을 추가하지 않습니다.')
        self.toggle=button('수기 금액·정정 메모 펼치기',self.toggle_optional);pv.addWidget(self.toggle)
        self.optional=QWidget();of=QFormLayout(self.optional);of.setContentsMargins(0,0,0,0);of.setSpacing(16);of.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.amount=line_edit();self.note=line_edit();self.manual=QCheckBox('수기 단가를 직접 확인했습니다')
        self.amount.setAccessibleName('수기 적용금액');self.note.setAccessibleName('금액 정정 메모')
        of.addRow('수기 적용금액 (원)',self.amount);of.addRow('정정 메모 (선택)',self.note);of.addRow(self.manual)
        pv.addWidget(self.optional);self.optional.hide();self.original=label('');pv.addWidget(self.original);pv.addStretch()
        for caption in body.findChildren(QLabel):
            caption.setSizePolicy(caption.sizePolicy().horizontalPolicy(),QSizePolicy.Policy.Minimum)
        for caption in (self.source,self.original,self.proposal):
            caption.setMinimumWidth(0);caption.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Minimum)
        for control in (self.unit_price,self.amount,self.note):
            control.setMinimumWidth(0)
            # Validate size at the persistence boundary instead of silently
            # truncating a saved draft to QLineEdit's default 32767 characters.
            control.setMaxLength(2_147_483_647)
        self.unit_price.setAlignment(Qt.AlignmentFlag.AlignRight);self.amount.setAlignment(Qt.AlignmentFlag.AlignRight)
        pv.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.body_scroll=scroll(body);rv.addWidget(self.body_scroll,1)
        self.confirm_button=button('현재 행에 계산 반영',self.confirm,primary=True,icon_name='check');rv.addWidget(self.confirm_button)
        self.notice=label('편집 사본에 반영 · 마지막 출고 저장은 별도','muted');rv.addWidget(self.notice)
        self.split.addWidget(right);self.split.setSizes([850,550]);self.split.setStretchFactor(0,3);self.split.setStretchFactor(1,2)
        self.original_layout.insertWidget(2,self.split,1)
        self.totals=label('');self.totals.setStyleSheet('background:#F1F5F9;color:#182230;padding:8px;')
        self.plan_button=button('준비수량 수기 정정',self.adjust_plan,icon_name='pencil');self.original_layout.addWidget(row(self.totals,self.plan_button))
        self.compact_scroll=None
        if not expand or editor.screen().availableGeometry().height()<750:
            # Keep the same controls/order; scroll this page instead of forcing
            # the entire dialog beyond the available screen. Save stays outside.
            # An embedded OCR review can be short even on a tall monitor. Its
            # inactive item page must not impose a native window minimum height.
            content=QWidget();content.setLayout(page.layout());content.setMinimumHeight(620)
            outer=QVBoxLayout(page);outer.setContentsMargins(0,0,0,0)
            self.compact_scroll=scroll(content);outer.addWidget(self.compact_scroll)
            # QTabWidget takes the minimum of ALL pages into account, including
            # two multiline memo editors. Keep those same controls scrollable
            # so an inactive tab cannot force Save below the physical screen.
            for index in (2,3):
                previous=editor.tabs.widget(index);caption=editor.tabs.tabText(index)
                editor.tabs.removeTab(index);editor.tabs.insertTab(index,scroll(previous),caption)
        editor.items.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        editor.items.currentCellChanged.connect(lambda *_:self.refresh())
        editor.items.itemChanged.connect(lambda *_:self.refresh())
        editor.items.model().rowsRemoved.connect(lambda *_:self.refresh())
        for control in (self.unit_price,self.amount,self.note):control.textChanged.connect(self.changed)
        self.manual.toggled.connect(self.changed)
        editor.inputs['customer'].textChanged.connect(lambda *_:self.refresh())
        editor.reference_unlink.clicked.connect(self.refresh)
        editor.tabs.currentChanged.connect(lambda *_:self.refresh())
        editor.tabs.currentChanged.connect(self.fit_items)
        if editor.items.rowCount():editor.items.setCurrentCell(0,0)
        self.refresh()

    def fit_items(self,index):
        if index==1 and self.expand_editor:
            area=self.editor.screen().availableGeometry()
            self.editor.resize(min(1600,area.width()-48),min(920,area.height()-48))

    def customer_id(self):return (self.editor.reference_value or {}).get('customer_id')

    def set_key(self,r,key):
        with QSignalBlocker(self.editor.items):
            for c in range(5):
                cell=self.editor.items.item(r,c)
                if cell is not None:cell.setData(KEY,key)

    def row_key(self,r):
        return next((self.editor.items.item(r,c).data(KEY) for c in range(5) if self.editor.items.item(r,c) is not None and self.editor.items.item(r,c).data(KEY)),None)

    def collect(self):
        rows=[];view=self.editor.items
        for r in range(view.rowCount()):
            if any(view.item(r,c) is None for c in range(5)):continue # row insertion is not yet complete
            item=dict(zip(calc.ITEM,(view.item(r,c).text() for c in range(5))))
            key=self.row_key(r)
            if key is None:
                line=calc.new_line(item);key=line['key'];self.lines[key]=line;self.set_key(r,key)
            line=self.lines[key];line['item']=item;rows.append(deepcopy(line))
        return rows

    def value(self):
        rows=self.collect()
        return dict(version=1,lines=rows,plan=deepcopy(self.plan)) if self.active else None

    def current(self):
        self.collect();r=self.editor.items.currentRow();key=self.row_key(r) if r>=0 else None
        return self.lines.get(key)

    def current_candidate(self):
        line=self.current();p=((line or {}).get('binding') or {}).get('product')
        if not p:return None
        try:return calc.selected(self.editor.store,p['id'],self.customer_id())
        except ShippingError:return None

    def toggle_optional(self):
        show=self.optional.isHidden();self.optional.setVisible(show);self.toggle.setText('수기 금액·정정 메모 접기' if show else '수기 금액·정정 메모 펼치기')

    def refresh(self):
        if self.loading:return
        self.loading=True
        try:
            line=self.current();valid=line is not None
            for control in (self.choose_button,self.compare_button,self.confirm_button,self.unit_price,self.amount,self.note,self.manual):control.setEnabled(valid)
            if line:
                values=calc.draft(line)
                for control,key in ((self.unit_price,'unit_price'),(self.amount,'manual_amount'),(self.note,'note')):control.setText(values[key])
                self.manual.setChecked(values['manual_confirm'])
                b=line['binding'] or {};p=b.get('product') or {};price=b.get('price') or {}
                self.source.setText(p.get('name','제품 미연결')+' / '+p.get('spec','')+'\n선택 당시: '+money(price.get('amount_decimal'))+'원 · '+calc.TAX.get(price.get('tax'),'미확인'))
                basis='선택 당시 적재 기준: '+(p.get('loading')+'박스/판' if p.get('loading') else '미정')+'\n파레트 종류: '+(p.get('pallet_kind') or '미정')+'\n파레트 규격: '+(p.get('pallet_size') or '미정')
                self.source.setToolTip(basis)
                original=line['original'];self.original.setText('선택 전 입력: '+original['name']+' / '+original['quantity']+' '+original['unit']+'\n요청서·OCR 원문은 그대로 보관합니다.')
                self.original.setText(self.original.text()+'\n'+basis)
                if values['manual_amount'] or values['note'] or values['manual_confirm']:self.optional.show();self.toggle.setText('수기 금액·정정 메모 접기')
            else:
                self.source.setText('품목을 선택해 주세요.');self.proposal.clear();self.status.clear();self.original.clear()
        finally:self.loading=False
        self.update_summary()

    def values(self):return dict(unit_price=self.unit_price.text(),manual_amount=self.amount.text(),note=self.note.text(),manual_confirm=self.manual.isChecked())

    def changed(self,*_):
        if self.loading:return
        line=self.current()
        if line is not None:self.active=True;line['pending']=self.values()
        self.update_summary()

    def update_summary(self):
        line=self.current()
        if line:
            self.status.setText(calc.state(line,self.customer_id()))
            try:
                p=calc.calculate(line['item'],line['binding'],self.unit_price.text(),self.amount.text())
                self.proposal.setText('수량 × 적용단가 = '+money(p['calculated'])+'원\n이번 적용금액 = '+money(p['final'])+'원\n'+
                    ('준비 계산: '+str(p['pallets'])+'판 + '+str(p['loose'])+'박스' if p['pallets'] is not None else '적재 기준 미정 · 파레트 계산 보류'))
            except ShippingError as exc:self.proposal.setText(str(exc))
        payload=self.value();s=calc.summary(payload,self.customer_id());pending=len(self.collect()) if not payload else s['pending']
        text=('확인된 행만 · ' if pending else '')+str(s['pallets'])+'판 + '+str(s['loose'])+'박스 (총 '+str(s['boxes'])+'박스)'
        if s['loading_pending']:text+=' · 적재 미정 '+str(s['loading_pending'])+'행'
        if self.plan:text+='\n'+('수기 준비수량: ' if calc.plan_current(payload,self.customer_id()) else '이전 수기값 · 재확인: ')+str(self.plan['pallets'])+'판 + '+str(self.plan['loose'])+'박스'
        totals=' / '.join(calc.TAX[t]+': '+money(v)+'원' for t,v in s['groups'].items()) or '확인된 금액 없음'
        self.totals.setText(text+'\n제품 금액: '+totals+(' · 전체 금액 합계 보류' if len(s['groups'])>1 else '')+'\n미확인 '+str(pending)+'행 · 준비용 수량이며 실제 파레트 출고·전표 마감·운송비와 별도')

    def choose(self):
        try:
            d=ProductPicker(self)
            if d.exec() and d.result_binding:
                line=self.current();calc.choose(line,d.result_binding);self.active=True;r=self.editor.items.currentRow()
                values=deepcopy(line['item']);self.loading=True
                try:
                    # Retain native item/cell change notifications used by the
                    # existing origin recommendation and OCR review markers.
                    # Only our own inspector waits for the coherent final row.
                    for col,field in ((0,'name'),(2,'unit'),(3,'specification')):
                        self.editor.items.item(r,col).setText(values[field])
                finally:self.loading=False
                self.refresh()
        except ShippingError as exc:self.editor.error.setText(str(exc))

    def compare(self):
        try:d=PriceComparison(self);d.exec();self.refresh()
        except ShippingError as exc:self.editor.error.setText(str(exc))

    def confirm(self):
        try:
            ref=self.editor.reference_value or {}; customer={k:ref.get('customer_'+k if k in ('id','revision','name') else k,'') for k in calc.CUSTOMER} if ref.get('customer_id') else None
            if customer:
                # The source snapshot is read explicitly; contact/recipient are unrelated.
                source=self.editor.store.references.get('customers',ref['customer_id']);customer={k:source[k] for k in calc.CUSTOMER}
            calc.confirm(self.current(),self.customer_id(),self.values(),customer=customer);self.active=True
            self.editor.error.clear();self.notice.setText('현재 행 계산 반영 · 최종 출고 저장은 별도');self.refresh()
        except ShippingError as exc:self.editor.error.setText(str(exc)+' 입력은 유지합니다.')

    def adjust_plan(self):
        d=PlanAdjustment(self);d.exec();self.update_summary()
