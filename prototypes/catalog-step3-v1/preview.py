"""DB10 proposal UI only. Synthetic memory; imports no business modules or DBs."""
from copy import deepcopy
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QDialog,QVBoxLayout,QHBoxLayout,
    QFormLayout,QComboBox,QSplitter,QTableWidgetItem,QHeaderView,QAbstractItemView,QCheckBox)
from uni_ui.design import apply_design,label,button,line_edit,row,scroll,table,Prompt
from preview_model import PreviewModel, PRODUCTS, money

SCENARIOS=[('normal','행 검수 완료 · 저장 전'),('unlinked','기존 품목 · 연결 전'),
    ('changed','저장 후 현재 단가 변경'),('manual','수기 정정 후 수량 변경'),
    ('missing','수량·적재 기준 미확정'),('mixed','세금 조건이 다른 품목'),
    ('customer','거래처를 바꾼 편집'),('legacy','과거 출고 · 원래 값 유지')]
TAX={'unknown':'세금 미확인','included':'세금 포함','excluded':'세금 별도'}


def guard(event,args):
    if event=='sqlite3.connect' or event in ('socket.connect','socket.connect_ex','socket.getaddrinfo','socket.bind','socket.sendto') or event.startswith(('winreg.CreateKey','winreg.SetValue','winreg.Delete')):
        raise RuntimeError('Design preview cannot access DB/network or change system settings')


def ask(parent,title,body,action='변경 버리기'):
    d=Prompt(parent,title,body,(('계속 편집','cancel'),(action,'confirm')));d.exec()
    return d.choice=='confirm'


def style_dialog(d):
    d.setProperty('uniDesignDialogRoot',True);apply_design(d)


class ProductPicker(QDialog):
    def __init__(self,editor):
        super().__init__(editor);self.editor=editor;self.selected=None;self.resize(1000,700)
        outer=QVBoxLayout(self);outer.setSpacing(16);outer.addWidget(label('제품 선택 · 현재 행의 계산 후보','title'))
        outer.addWidget(label('제품·규격·단가를 비교하고 직접 선택합니다. 현재 출고의 선택 행에만 반영하며 DB 저장은 하지 않습니다.','muted'))
        self.query=line_edit(placeholder='제품명 · 규격 검색');outer.addWidget(self.query)
        self.list=table(['제품 · 규격','박스당 현재 단가','적재 기준'],[]);outer.addWidget(self.list,1)
        self.compare=label('목록에서 제품을 직접 선택해 주세요.');outer.addWidget(self.compare)
        self.apply=button('현재 행의 후보로 선택',self.accept_candidate,primary=True,icon_name='check')
        outer.addWidget(row(button('취소',self.reject),self.apply))
        self.query.textChanged.connect(self.reload);self.list.currentCellChanged.connect(self.selection);style_dialog(self);self.reload()

    def reload(self):
        self.filtered=[i for i,p in enumerate(self.editor.model.products) if self.query.text().casefold() in (p['name']+' '+p['spec']).casefold()]
        self.list.blockSignals(True);self.list.setRowCount(len(self.filtered))
        for n,i in enumerate(self.filtered):
            p=self.editor.model.products[i];price=self.editor.model.prices.get(p['id']) if self.editor.model.customer['id']=='demo-customer' else None
            values=[p['name']+' / '+p['spec'],money(price['amount'])+'원' if price else '현재 단가 없음',str(p['capacity'])+'박스/판' if p['capacity'] else '미정']
            for c,v in enumerate(values):self.list.setItem(n,c,QTableWidgetItem(v))
        self.list.clearSelection();self.list.setCurrentCell(-1,-1);self.list.blockSignals(False);self.selection()

    def selection(self,*_):
        n=self.list.currentRow();self.selected=self.filtered[n] if 0<=n<len(self.filtered) else None;self.apply.setEnabled(self.selected is not None)
        if self.selected is not None:
            old=self.editor.model.lines[self.editor.current]['item'];p=self.editor.model.products[self.selected]
            self.compare.setText('현재: '+(old['name'] or '미입력')+' / '+(old['specification'] or '규격 미정')+'\n선택 후보: '+p['name']+' / '+p['spec']
                +'\n수량 원문: '+(old['quantity'] or '미정')+' '+old['unit']+' · 기존 수량과 입력된 단위를 유지합니다.\n기존 수기 정정값은 별도로 보존하고, 마지막 출고 저장은 별도입니다.')
        else:self.compare.setText('목록에서 제품을 직접 선택해 주세요.')

    def accept_candidate(self):
        if self.selected is None:return
        self.editor.model.choose_product(self.editor.current,self.selected);self.accept()


class PriceComparison(QDialog):
    def __init__(self,editor):
        super().__init__(editor);self.editor=editor;self.taken=False;self.resize(980,540)
        r=editor.model.lines[editor.current];b=r['binding'] or {};a=b.get('applied') or {};captured=b.get('price') or {};now=editor.model.current_candidate(editor.current)
        outer=QVBoxLayout(self);outer.setSpacing(16);outer.addWidget(label('저장 당시 값 / 현재 단가 비교','title'))
        values=[['박스당 단가',money(captured.get('amount'))+'원',money(a.get('unit_price'))+'원',money(now['amount'])+'원' if now else '참고 단가 없음'],
                ['세금 조건',TAX.get(captured.get('tax'),'미확인'),TAX.get(a.get('tax'),'미확인'),TAX[now['tax']] if now else '미확인']]
        outer.addWidget(table(['비교 항목','선택 당시 기준','이번 출고 적용값','현재 기준정보'],values),1)
        outer.addWidget(label('현재 단가를 조회해도 저장된 출고는 바뀌지 않습니다. 후보를 가져와도 행 검수와 출고 저장은 각각 직접 눌러야 합니다. 수기 금액은 유지합니다.','muted'))
        self.take=button('현재 단가를 후보로 가져오기',self.take_candidate,primary=True,enabled=now is not None)
        outer.addWidget(row(button('닫기',self.reject),self.take));style_dialog(self)

    def take_candidate(self):
        value=self.editor.model.set_current_candidate(self.editor.current)
        self.editor.unit_price.setText(value);self.taken=True;self.accept()


class PlanAdjustment(QDialog):
    def __init__(self,editor):
        super().__init__(editor);self.editor=editor;self.resize(760,500)
        s=editor.model.summary();o=editor.model.plan_override or s
        outer=QVBoxLayout(self);outer.setSpacing(16);outer.addWidget(label('준비수량 수기 정정','title'))
        outer.addWidget(label('계산 기준 '+str(s['pallets'])+'파레트 + '+str(s['loose'])+'박스 · 총 '+str(s['boxes'])+'박스\n품목별 수량은 변경하지 않습니다. 상차 실제 수량·전표 마감과는 별개입니다.'))
        self.pallets=line_edit(str(o['pallets']));self.loose=line_edit(str(o['loose']));self.note=line_edit(o.get('note',''))
        form=QFormLayout();form.setSpacing(16);form.addRow('이번 준비 파레트 수',self.pallets);form.addRow('이번 준비 나머지 박스',self.loose);form.addRow('정정 메모 (선택)',self.note);outer.addLayout(form)
        self.notice=label('확인한 숫자만 반영합니다. 기존 계산값도 함께 남깁니다.','muted');outer.addWidget(self.notice,1)
        outer.addWidget(row(button('취소',self.reject),button('이번 편집에 반영',self.apply,primary=True)));style_dialog(self)
        self.initial=self.values()

    def values(self):return self.pallets.text(),self.loose.text(),self.note.text()
    def apply(self):
        try:
            a,b,n=self.values()
            if not a.isascii() or not b.isascii() or not a.isdigit() or not b.isdigit():raise ValueError()
            self.editor.model.set_plan(int(a),int(b),n);self.accept()
        except ValueError:self.notice.setText('준비수량은 확인한 0 이상의 정수로 입력해 주세요. 입력은 유지합니다.')
    def reject(self):
        if self.values()!=self.initial and not ask(self,'미저장 입력','저장하지 않은 준비수량 정정을 버릴까요?'):return
        super().reject()


class Preview(QMainWindow):
    def __init__(self,scenario='normal'):
        super().__init__();self.model=PreviewModel(scenario);self.current=0;self.syncing=False;self.previous_scenario=scenario
        self.setWindowTitle('업무돌이 · 3번 출고 연결 UI 검토 전용');self.resize(1920,1009);self.setMinimumSize(960,650)
        root=QWidget();self.setCentralWidget(root);outer=QVBoxLayout(root);outer.setContentsMargins(24,24,24,24);outer.setSpacing(16)
        self.scenario=QComboBox()
        for key,title in SCENARIOS:self.scenario.addItem(title,key)
        self.scenario.setCurrentIndex(self.scenario.findData(scenario))
        outer.addWidget(row(label('출고 등록·수정 / 품목·수량','title'),label('UI 시제품 · 합성 자료 · DB 미연결','muted'),self.scenario))
        self.customer=label('','section');outer.addWidget(self.customer)
        outer.addWidget(label('기본 정보  /  [ 품목·수량 ]  /  업무 체크리스트  /  메모  — 기존 입력 항목과 저장 절차 유지','muted'))
        self.choose_button=button('선택 행 제품 선택',self.choose,primary=True,icon_name='package')
        self.undo_button=button('제거 취소',self.undo,icon_name='rotate-ccw')
        outer.addWidget(row(self.choose_button,button('품목 추가',self.add,icon_name='plus'),button('선택 품목 제거',self.remove,icon_name='trash-2'),self.undo_button))
        split=QSplitter();outer.addWidget(split,1);left=QWidget();lv=QVBoxLayout(left);lv.setContentsMargins(0,0,0,0);lv.setSpacing(16)
        self.items=table(['품목','수량','단위','규격','품목별 비고'],[])
        self.items.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked|QAbstractItemView.EditTrigger.EditKeyPressed)
        self.items.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i,w in enumerate((260,130,100,180,250)):self.items.setColumnWidth(i,w)
        self.items.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeMode.Stretch)
        lv.addWidget(self.items,1);self.original=label('');self.original.setStyleSheet('background:#F1F5F9;padding:16px;');lv.addWidget(self.original)
        self.scope=label('출고 1건의 품목만 편집합니다. 다른 출고·기준정보·OCR 원문은 변경하지 않습니다.','muted');lv.addWidget(self.scope)
        split.addWidget(left)
        right=QWidget();rv=QVBoxLayout(right);rv.setContentsMargins(16,0,0,0);rv.setSpacing(16)
        panel=QWidget();pv=QVBoxLayout(panel);pv.setContentsMargins(0,0,16,0);pv.setSpacing(16)
        self.row_state=label('');pv.addWidget(row(label('선택 행 · 계산','section'),self.row_state))
        self.source=label('')
        self.compare_button=button('단가 비교',self.compare,icon_name='eye');self.compare_button.setMaximumWidth(168)
        pv.addWidget(row(self.source,self.compare_button));self.proposal=label('');self.proposal.setStyleSheet('background:#EFF8FF;padding:16px;');pv.addWidget(self.proposal)
        self.quantity=line_edit();self.unit=line_edit();self.unit_price=line_edit();self.amount=line_edit(placeholder='비우면 계산금액 사용');self.note=line_edit()
        form=QFormLayout();form.setSpacing(16)
        for caption,control in (('이번 출고 수량',self.quantity),('단위',self.unit),('적용 박스당 단가',self.unit_price),('적용 금액 수기 정정',self.amount),('정정 메모',self.note)):
            control.setAccessibleName(caption);control.setMaxLength(2147483647)
        self.quantity.setAlignment(Qt.AlignmentFlag.AlignRight);self.unit.setMaximumWidth(100)
        self.unit_price.setAlignment(Qt.AlignmentFlag.AlignRight);self.amount.setAlignment(Qt.AlignmentFlag.AlignRight)
        form.addRow('수량 / 단위',row(self.quantity,self.unit));form.addRow('박스당 적용단가 (원)',self.unit_price);pv.addLayout(form)
        self.optional_toggle=button('수기 금액·정정 메모 펼치기',self.toggle_optional,icon_name='chevron-down');pv.addWidget(self.optional_toggle)
        self.optional=QWidget();extra=QFormLayout(self.optional);extra.setSpacing(16);extra.setContentsMargins(0,0,0,0)
        extra.addRow('수기 적용금액 (원)',self.amount);extra.addRow('정정 메모 (선택)',self.note)
        self.manual=QCheckBox('수기 단가를 직접 확인했습니다');extra.addRow(self.manual);pv.addWidget(self.optional);self.optional.hide();pv.addStretch()
        rv.addWidget(scroll(panel),1)
        self.confirm_button=button('현재 행에 계산 반영',self.confirm_line,primary=True,icon_name='check');rv.addWidget(self.confirm_button)
        rv.addWidget(label('현재 편집 사본에 반영 · 마지막 출고 저장은 별도','muted'))
        split.addWidget(right);split.setSizes([1150,650]);split.setChildrenCollapsible(False)
        self.plan=label('');self.total=label('');self.plan.setStyleSheet('background:#F1F5F9;padding:16px;');self.total.setStyleSheet('background:#F1F5F9;padding:16px;')
        outer.addWidget(row(self.plan,self.total,button('준비수량 수기 정정',self.adjust_plan,icon_name='pencil')))
        self.notice=label('검수 시안입니다. 저장은 메모리에만 반영하며 종료하면 초기화됩니다.','muted');outer.addWidget(self.notice)
        self.save_button=button('출고 저장 (시연)',self.save,primary=True,icon_name='save')
        outer.addWidget(row(button('취소',self.close,icon_name='x'),button('저장본 다시 보기 (시연)',self.reopen),self.save_button))
        self.items.currentCellChanged.connect(self.selected);self.items.cellChanged.connect(self.table_changed)
        self.quantity.textChanged.connect(lambda text:self.field_changed('quantity',text));self.unit.textChanged.connect(lambda text:self.field_changed('unit',text))
        for c in (self.unit_price,self.amount,self.note):c.textChanged.connect(self.draft_changed)
        self.manual.toggled.connect(self.draft_changed);self.scenario.currentIndexChanged.connect(self.change_scenario)
        apply_design(root);self.render()

    def render(self):
        with QSignalBlocker(self.items):
            self.items.setRowCount(len(self.model.lines))
            for n,r in enumerate(self.model.lines):
                for c,key in enumerate(('name','quantity','unit','specification','note')):
                    item=QTableWidgetItem(r['item'][key]);item.setToolTip(item.text());item.setData(Qt.ItemDataRole.UserRole,r['key'])
                    if c==1:item.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
                    self.items.setItem(n,c,item)
            self.current=min(self.current,len(self.model.lines)-1);self.items.setCurrentCell(self.current,0)
        self.undo_button.setEnabled(bool(self.model.removed));self.choose_button.setEnabled(self.current>=0);self.customer.setText(self.model.customer['name']+' · 합성 납품 장소 / 이번 출고 1건')
        self.load_row();self.refresh_summary()

    def selected(self,row_index,*_):
        if row_index>=0:self.current=row_index;self.load_row()

    def load_row(self):
        self.syncing=True
        try:
            valid=0<=self.current<len(self.model.lines)
            for c in (self.quantity,self.unit,self.unit_price,self.amount,self.note,self.manual,self.confirm_button,self.compare_button):c.setEnabled(valid)
            if not valid:return
            r=self.model.lines[self.current];b=r['binding'] or {};a=b.get('applied') or {};p=b.get('product') or {};price=b.get('price') or {}
            self.quantity.setText(r['item']['quantity']);self.unit.setText(r['item']['unit']);values=self.model.draft(self.current)
            for c,v in zip((self.unit_price,self.amount,self.note),values):c.setText(v)
            pending=r.get('pending_input');self.manual.setChecked(pending['manual_confirm'] if pending else a.get('origin')=='manual')
            current=self.model.current_candidate(self.current)
            source_price=money(price['amount'])+'원' if price else '미정'
            info='선택 기준: '+source_price+' · '+TAX.get(price.get('tax'),'미확인')
            if current and current['amount']!=price.get('amount'):info+='\n현재 '+money(current['amount'])+'원 · 저장 당시 값 유지'
            self.source.setText(p.get('name','기준정보 미연결')+' / '+p.get('spec','')+'\n'+info)
            show=bool(values[1] or values[2] or self.manual.isChecked() or self.previous_scenario=='customer')
            self.optional.setVisible(show);self.optional_toggle.setText('수기 금액·정정 메모 접기' if show else '수기 금액·정정 메모 펼치기')
            original=r['original'];self.original.setText('선택 전 원래 입력 · 원문 보존\n'+original['name']+' / '+original['quantity']+' '+original['unit']+' / '+original['specification']+'\n표의 이번 출고 값을 수정해도 원래 요청서·OCR 원문은 유지합니다.')
        finally:self.syncing=False
        self.update_proposal()

    def toggle_optional(self):
        show=self.optional.isHidden();self.optional.setVisible(show)
        self.optional_toggle.setText('수기 금액·정정 메모 접기' if show else '수기 금액·정정 메모 펼치기')

    def field_changed(self,key,text):
        if self.syncing or self.current<0:return
        self.model.edit(self.current,key,text)
        col={'quantity':1,'unit':2}[key]
        with QSignalBlocker(self.items):self.items.item(self.current,col).setText(text)
        self.update_proposal();self.refresh_summary()

    def table_changed(self,row_index,column):
        if self.syncing:return
        self.model.edit(row_index,('name','quantity','unit','specification','note')[column],self.items.item(row_index,column).text())
        if row_index==self.current:self.load_row()
        self.refresh_summary()

    def draft_changed(self,*_):
        if self.syncing or self.current<0:return
        self.model.set_draft(self.current,self.unit_price.text(),self.amount.text(),self.note.text(),self.manual.isChecked())
        self.update_proposal();self.refresh_summary()

    def update_proposal(self):
        if self.current<0:return
        state=self.model.state(self.current);self.row_state.setText(state)
        self.row_state.setStyleSheet('color:'+('#087443' if state=='행 검수 완료' else '#9A5700')+';font-weight:600;')
        try:
            p=self.model.proposal(self.current,self.unit_price.text(),self.amount.text())
            self.proposal.setText('수량 × 적용단가 = '+money(p['calculated'])+'원\n이번 적용금액 = '+money(p['final'])+'원'
                + ('\n준비 계산: '+str(p['pallets'])+'파레트 + '+str(p['loose'])+'박스' if p['pallets'] is not None else '\n적재 기준 미정 · 파레트 계산 보류'))
        except ValueError as exc:self.proposal.setText(str(exc)+'\n출고 자체는 기존 필수정보 기준으로 저장하는 제안입니다.')

    def refresh_summary(self):
        s=self.model.summary();partial='확인된 행만 · ' if s['pending'] else ''
        self.plan.setText(partial+'계산 기준: '+str(s['pallets'])+'파레트 + '+str(s['loose'])+'박스 / 총 '+str(s['boxes'])+'박스'
            + ('\n적재 미정 '+str(s['loading_pending'])+'행 · 전체 준비수량 확인 필요' if s['loading_pending'] else '')
            + ('\n'+('수기 준비수량: ' if self.model.plan_is_current() else '이전 수기값 · 재확인: ')+str(self.model.plan_override['pallets'])+'파레트 + '+str(self.model.plan_override['loose'])+'박스' if self.model.plan_override else '')
            +'\n배차 준비용 · 실제 파레트 출고·전표 완료는 기존 절차')
        if s['groups']:
            totals=' / '.join(TAX[t]+': '+money(v)+'원' for t,v in s['groups'].items())
            if len(s['groups'])>1:totals+='\n세금 조건이 달라 전체 금액 합계는 보류'
        else:totals='확인된 금액 없음 · 0원으로 채우지 않음'
        self.total.setText('이번 출고의 제품 금액\n'+totals+'\n행 검수: '+str(len(self.model.lines)-s['pending'])+' / '+str(len(self.model.lines))+'행 · 운송비와 별도')

    def choose(self):
        d=ProductPicker(self)
        if d.exec():self.render()
    def compare(self):
        d=PriceComparison(self);d.exec();self.update_proposal();self.refresh_summary()
    def confirm_line(self):
        try:self.model.confirm(self.current,self.unit_price.text(),self.amount.text(),self.note.text(),self.manual.isChecked())
        except ValueError as exc:self.notice.setText(str(exc)+' 입력은 유지합니다.');return
        self.notice.setText('현재 행의 계산을 편집 사본에 반영했습니다. 아직 출고 저장 전입니다.');self.load_row();self.refresh_summary()
    def adjust_plan(self):
        d=PlanAdjustment(self);d.exec();self.refresh_summary()
    def add(self):self.model.add();self.current=len(self.model.lines)-1;self.render()
    def remove(self):
        if self.current>=0:self.model.remove(self.current);self.render()
    def undo(self):self.model.undo();self.render()
    def save(self):
        try:self.model.save()
        except OSError as exc:self.notice.setText(str(exc)+' · 입력을 유지하므로 다시 시도할 수 있습니다.');return
        self.notice.setText('합성 메모리에 출고 편집값을 보관했습니다. 실제 DB 저장·완료 처리는 하지 않았습니다.')
    def reopen(self):
        if self.model.saved is None:self.notice.setText('먼저 시연 저장을 눌러 주세요.');return
        if self.model.dirty() and not ask(self,'미저장 입력','현재 입력을 버리고 시연 저장본을 다시 볼까요?'):return
        saved=deepcopy(self.model.saved);self.model.lines=saved['lines'];self.model.customer=saved['customer'];self.model.plan_override=saved['plan_override'];self.current=0;self.render()
    def change_scenario(self,*_):
        target=self.scenario.currentData()
        if self.model.dirty() and not ask(self,'미저장 입력','현재 시안의 입력을 버리고 다른 합성 사례로 이동할까요?'):
            with QSignalBlocker(self.scenario):self.scenario.setCurrentIndex(self.scenario.findData(self.previous_scenario))
            return
        self.model=PreviewModel(target);self.previous_scenario=target;self.current=0;self.render();self.notice.setText('합성 사례를 표시했습니다. 현재 단가·출고 저장은 실제 제품과 연결되지 않습니다.')
    def closeEvent(self,event):
        if self.model.dirty() and not ask(self,'미저장 입력','저장하지 않은 시안 입력을 버리고 닫을까요?'):event.ignore()
        else:event.accept()


def capture(app,folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    output=[]
    for scenario,title in SCENARIOS:
        w=Preview(scenario);w.show();w.resize(1920,1009);app.processEvents();w.grab().save(str(folder/(scenario+'.png')));output.append(dict(scenario=scenario,title=title,width=w.width(),height=w.height()))
        if scenario=='changed':
            d=PriceComparison(w);d.show();app.processEvents();d.grab().save(str(folder/'price-comparison.png'));d.hide()
        if scenario=='unlinked':
            d=ProductPicker(w);d.list.setCurrentCell(0,0);d.show();app.processEvents();d.grab().save(str(folder/'product-picker.png'));d.hide()
        if scenario=='normal':
            w.model.edit(0,'note','합성 미저장 메모');w.model.fail_save=True;w.save();app.processEvents();w.grab().save(str(folder/'save-failure.png'))
            p=Prompt(w,'미저장 입력','저장하지 않은 시안 입력을 버리고 닫을까요?',(('계속 편집','cancel'),('변경 버리기','confirm')));p.show();app.processEvents();p.grab().save(str(folder/'unsaved.png'));p.hide()
            w.resize(960,700);app.processEvents();w.grab().save(str(folder/'narrow.png'))
        w.hide();w.deleteLater();app.processEvents()
    from uni_ui.design.assets import read_resource
    for weight in ('Regular','SemiBold','Bold'):(folder/('Pretendard-'+weight+'.ttf')).write_bytes(read_resource('fonts/Pretendard-'+weight+'.ttf'))
    (folder/'captures.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    sys.addaudithook(guard);app=QApplication(sys.argv[:1]);app.setQuitOnLastWindowClosed(False)
    if '--capture' in sys.argv:
        capture(app,ROOT/'output/catalog-step3-v1');sys.exit(0)
    w=Preview();w.show();app.setQuitOnLastWindowClosed(True);sys.exit(app.exec())
