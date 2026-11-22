"""Isolated sales UI proposal. Synthetic memory only; never connects to a DB."""
from copy import deepcopy
from datetime import date
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
from PySide6.QtCore import Qt,QDate,QSignalBlocker
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,
    QComboBox,QCheckBox,QTableWidgetItem,QHeaderView,QSplitter,QSizePolicy,QStackedWidget)
from uni_ui.design import apply_design,label,button,module_button,line_edit,multiline_edit,row,panel,scroll,table,date_edit,Prompt,STATUS_ROLE
from uni_ui.design.assets import read_resource
from model import PreviewState,ProposalError,DAY,TAX,STATES,numbers,money,basis


def guard(event,args):
    if event=='sqlite3.connect' or event.startswith(('socket.','winreg.CreateKey','winreg.SetValue','winreg.Delete')):
        raise PermissionError('Synthetic UI design cannot access DB/network/system settings')


def style(dialog):
    dialog.setProperty('uniDesignDialogRoot',True);apply_design(dialog)


def inside(root,widget):
    from PySide6.QtCore import QRect,QPoint
    return root.rect().contains(QRect(widget.mapTo(root,QPoint()),widget.size()))


def ask(parent,title,body,action):
    d=Prompt(parent,title,body,(('계속 편집','cancel'),(action,'confirm')))
    d.exec();return d.choice=='confirm'


def fill(view,rows,numeric=()):
    view.setRowCount(len(rows))
    for r,values in enumerate(rows):
        for c,value in enumerate(values):
            item=QTableWidgetItem(str(value));item.setToolTip(str(value))
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c in numeric else Qt.AlignmentFlag.AlignLeft))
            view.setItem(r,c,item)


class SourcePicker(QDialog):
    def __init__(self,state,parent=None):
        super().__init__(parent);self.state=state;self.chosen=None;self.keys=list(state.sources);self.resize(1180,720)
        self.setWindowTitle('출고에서 판매 후보 불러오기 · 시제품')
        lay=QVBoxLayout(self);lay.setContentsMargins(24,24,24,24);lay.setSpacing(16)
        lay.addWidget(label('출고에서 후보 불러오기','title'))
        lay.addWidget(label('출고 한 건의 전체 품목을 가져옵니다. 후보 선택은 판매 확정이 아니며 원래 출고는 바꾸지 않습니다.','muted'))
        self.list=table(['거래처 · 장소','상차 / 하차 예정','품목 · 수량','기존 판매 연결'],[]);lay.addWidget(self.list,1)
        fill(self.list,[(s['customer']+'\n'+s['place'],s['loading']+' / '+s['unloading'],str(len(s['lines']))+'품목 · '+(' / '.join(i['quantity']+' '+i['unit']for i in s['lines'])),'판매 이력 있음'if state.linked(k)else'선택 가능')for k,s in state.sources.items()])
        self.notice=label('출고를 직접 선택해 주세요.','warning');lay.addWidget(self.notice)
        self.take=button('현재 검수 사본에 불러오기',self.apply,primary=True,enabled=False,icon_name='check')
        lay.addWidget(row(button('취소',self.reject),self.take));self.list.currentCellChanged.connect(self.selection)
        self.list.setCurrentCell(-1,-1);self.list.clearSelection();style(self)

    def selection(self,*_):
        n=self.list.currentRow();linked=self.state.linked(self.keys[n])if n>=0 else None
        self.take.setEnabled(n>=0 and linked is None)
        self.notice.setText('이미 판매 이력이 있습니다. 기존 기록에서 정정·취소 이력을 확인해 주세요.'if linked else'불러온 뒤 판매일·전체 품목·당시 단가·수기 금액을 직접 검수합니다.'if n>=0 else'출고를 직접 선택해 주세요.')

    def apply(self):
        if self.list.currentRow()<0 or not self.take.isEnabled():return
        self.chosen=self.state.candidate(self.keys[self.list.currentRow()]);self.accept()


class SalesEditor(QDialog):
    def __init__(self,state,draft,parent=None):
        super().__init__(parent);self.state=state;self.draft=deepcopy(draft);self.saved=None;self.loading=False
        self.resize(1460,900);self.setWindowTitle('판매 검수 · 메모리 시연')
        lay=QVBoxLayout(self);lay.setContentsMargins(24,24,24,24);lay.setSpacing(16)
        lay.addWidget(label('판매 내용 검수'+(' · 확정 기록 정정'if draft['state']!='draft'else''),'title'))
        lay.addWidget(label('판매일 직접 선택 → 전체 품목 검수 → 판매 확정. 출고·배송·증빙·입금·AJ·KPP는 자동 변경하지 않습니다.','muted'))
        body=QWidget();cols=QHBoxLayout(body);cols.setContentsMargins(0,0,0,0);cols.setSpacing(24)
        left,lv=panel('판매에 사용할 값');right,rv=panel('출고 근거 · 현재 값과 비교');cols.addWidget(left,3);cols.addWidget(right,2)
        lv.addWidget(label(draft['company']+'  /  '+draft['customer'],'section'))
        self.known=QCheckBox('판매일 직접 선택');self.known.setChecked(bool(draft['day']))
        self.day=date_edit(date.fromisoformat(draft['day']or DAY));self.day.setEnabled(self.known.isChecked())
        self.known.toggled.connect(self.day.setEnabled)
        self.day_stack=QStackedWidget();self.day_stack.addWidget(label('판매일 미정 · 직접 선택 필요','muted'));self.day_stack.addWidget(self.day)
        self.day_stack.setCurrentIndex(1 if self.known.isChecked()else 0)
        self.known.toggled.connect(lambda checked:self.day_stack.setCurrentIndex(1 if checked else 0));lv.addWidget(row(self.known,self.day_stack))
        self.date_notice=label('미지정이면 판매 확정할 수 없습니다. 예정일을 판매일로 자동 입력하지 않습니다.','muted');lv.addWidget(self.date_notice)
        self.fields=[];self.grid=table(['품목 · 규격','박스 수','당시 단가','수기 금액','세금 조건'],[]);self.grid.setMinimumHeight(230)
        self.grid.setRowCount(len(draft['lines']))
        for r,item in enumerate(draft['lines']):
            self.grid.setItem(r,0,QTableWidgetItem(item['name']+'\n'+item['spec']))
            controls={}
            for c,k in [(1,'quantity'),(2,'unit_price'),(3,'manual_amount')]:
                w=line_edit(item[k]);w.setAlignment(Qt.AlignmentFlag.AlignRight);w.setToolTip(k+' · 합성 검수값');controls[k]=w;self.grid.setCellWidget(r,c,w)
            self.grid.setItem(r,4,QTableWidgetItem(TAX[item['tax']]));self.fields.append(controls)
        lv.addWidget(self.grid,1)
        self.amounts=label('');lv.addWidget(self.amounts)
        self.memo=multiline_edit(draft['memo']);self.memo.setMinimumHeight(96);self.memo.setPlaceholderText('판매 검수 메모 · 원문과 별도');lv.addWidget(label('검수 메모','muted'));lv.addWidget(self.memo)
        self.reason=line_edit(placeholder='정정 사유 필수 · 이전 값과 이력을 보존합니다.');lv.addWidget(label('정정 사유','muted'));lv.addWidget(self.reason);self.reason.setEnabled(draft['state']!='draft')
        source=state.sources[draft['source']]
        rv.addWidget(label('예정일은 참고 정보입니다.','warning'))
        rv.addWidget(label('상차 예정 '+source['loading']+'\n하차 예정 '+source['unloading']+'\n납품 장소 '+source['place']))
        compare=table(['품목','출고 당시 단가','현재 기준 단가'],[])
        fill(compare,[(i['name'],money(i['unit_price'])+'원',money(state.current_prices.get(i['name'],i['unit_price']))+'원')for i in draft['lines']],(1,2));rv.addWidget(compare,1)
        rv.addWidget(label('현재 단가를 조회해도 판매값은 바뀌지 않습니다. 수기 금액은 계산값과 구분해 그대로 보존합니다.','muted'))
        changes=state.source_changes(draft)
        rv.addWidget(label('원출고 변경: '+' · '.join(changes)if changes else'현재 연결 근거와 일치합니다.','warning'if changes else'muted'))
        rv.addWidget(label('원출고 당시 수량: '+' / '.join(i['quantity']+' '+i['unit']for i in draft['source_basis']['lines'])+'\n현재 원출고 수량: '+' / '.join(i['quantity']+' '+i['unit']for i in source['lines']),'muted'))
        self.recheck=button('현재 출고와 대조 · 확인 근거 반영',self.check_source,icon_name='eye');rv.addWidget(self.recheck)
        rv.addWidget(label('회사 양식·세액 계산·청구·수금은 이번 시안의 대상이 아닙니다.','muted'))
        self.body_scroll=scroll(body);lay.addWidget(self.body_scroll,1)
        self.error=label('','warning');lay.addWidget(self.error)
        self.back=button('취소',self.reject);self.save_draft=button('검수 사본 저장 · 시연',lambda:self.save(False),icon_name='save')
        self.confirm=button('전체 품목 판매 확정 · 시연',lambda:self.save(True),primary=True,icon_name='check')
        if draft['state']!='draft':self.save_draft.setEnabled(False)
        lay.addWidget(row(self.back,self.save_draft,self.confirm));style(self)
        self.initial=self.value()
        for values in self.fields:
            for w in values.values():w.textChanged.connect(self.refresh)
        self.known.toggled.connect(self.refresh);self.day.dateChanged.connect(self.refresh);self.reason.textChanged.connect(self.refresh);self.refresh()

    def value(self):
        result=deepcopy(self.draft);result['day']=self.day.date().toString('yyyy-MM-dd')if self.known.isChecked()else''
        result['memo']=self.memo.toPlainText()
        for item,controls in zip(result['lines'],self.fields):
            for key,w in controls.items():item[key]=w.text()
        result['why']=self.reason.text();return result

    def refresh(self,*_):
        v=self.value();issues=self.state.issues(v)
        if self.draft['state']!='draft'and not v['why'].strip():issues.append('정정 사유를 입력해 주세요.')
        self.confirm.setEnabled(not issues);self.error.setText('\n'.join(issues)if issues else'전체 품목을 검수한 뒤 직접 판매 확정하세요. 이 화면은 메모리 시연입니다.')
        try:
            groups={}
            for i in v['lines']:
                calc,final=numbers(i);groups.setdefault(i['tax'],[]).append(final)
            from model import total
            self.amounts.setText(' / '.join(TAX[k]+': '+money(total(vals))+'원'for k,vals in groups.items())+'\n세금 조건이 다른 금액은 합치지 않습니다.')
        except ProposalError:self.amounts.setText('수량·단가 확인 전에는 금액을 확정하지 않습니다.')

    def save(self,confirmed):
        v=self.value();why=v.pop('why')
        if not ask(self,'판매 확정 확인'if confirmed else'검수 사본 저장','현재 출고 전체 품목의 '+('판매 실적을 확정할까요?'if confirmed else'검수 사본을 저장할까요?')+'\n시제품 메모리에만 반영합니다. 원래 출고와 다른 업무 상태는 유지합니다.','판매 확정'if confirmed else'저장'):return
        try:self.saved=self.state.save(v,confirm=confirmed,why=why)
        except ProposalError as exc:self.error.setText(str(exc));return
        self.accept()

    def check_source(self):
        if ask(self,'현재 출고 대조 확인','현재 출고의 품목·수량·계산값을 확인했나요?\n대조 근거만 현재 시점으로 바꾸며 판매값은 자동 수정하지 않습니다. 마지막 판매 저장은 별도입니다.','확인 근거에 반영'):
            self.draft['source_basis']=basis(self.state.sources[self.draft['source']]);self.recheck.setText('대조 근거 반영됨 · 최종 저장 필요')

    def reject(self):
        if self.value()!=self.initial and not ask(self,'저장하지 않은 변경','판매일·수량·단가·메모에 저장하지 않은 변경이 있습니다.','변경 버리기'):return
        super().reject()


class SalesPage(QWidget):
    def __init__(self,state):
        super().__init__();self.state=state;self.selected=None;lay=QVBoxLayout(self);lay.setContentsMargins(24,24,24,24);lay.setSpacing(16)
        add=button('출고에서 후보 불러오기',self.new,primary=True,icon_name='plus');add.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed)
        heading=row(label('판매 실적 · 판매일보','title'),add);heading.layout().setStretch(0,1);lay.addWidget(heading)
        lay.addWidget(label('판매 실적 확인용 · 판매일 직접 지정 · 출고 당시 값 보존 · 합성 메모리 시제품','muted'))
        self.day=date_edit(date.fromisoformat(DAY));self.company=QComboBox();self.company.addItems(['우리 업체 전체','합성 우리 업체 A','합성 우리 업체 B'])
        self.query=line_edit(placeholder='거래처 · 장소 · 품목 검색');self.state_filter=QComboBox();self.state_filter.addItem('상태 전체','')
        for k,v in STATES.items():self.state_filter.addItem(v,k)
        self.undated=QCheckBox('판매일 미정 포함');self.undated.setChecked(True)
        lay.addWidget(row(self.day,self.company,self.query,self.state_filter,self.undated))
        cards=QHBoxLayout();cards.setSpacing(16);self.count=label('','hero');self.boxes=label('','hero');self.totals=label('','section')
        for title,value in [('확정 판매 건수',self.count),('확인된 판매 수량',self.boxes),('확정 금액 · 업체/세금 조건별',self.totals)]:
            card,cv=panel(title);cv.addWidget(value);cards.addWidget(card,2 if value is self.totals else 1)
        lay.addLayout(cards)
        self.split=QSplitter();self.split.setChildrenCollapsible(False);lay.addWidget(self.split,1)
        left,lv=panel('조회된 판매 기록');self.list=table(['상태 · 확인','판매일','거래처 · 품목','수량','확정 금액'],[],numeric_columns=(3,4))
        header=self.list.horizontalHeader();header.setMinimumSectionSize(140)
        for index,width in [(0,160),(1,168),(3,140),(4,192)]:header.setSectionResizeMode(index,QHeaderView.ResizeMode.Fixed);self.list.setColumnWidth(index,width)
        self.list.verticalHeader().setDefaultSectionSize(96);self.list.setMinimumHeight(170);lv.addWidget(self.list,1)
        self.empty=label('조회된 내용이 없습니다.','section');lv.addWidget(self.empty);self.note=label('','muted');lv.addWidget(self.note)
        right,rv=panel();self.name=label('기록을 선택해 주세요.','title');rv.addWidget(self.name)
        content=QWidget();detail=QVBoxLayout(content);detail.setContentsMargins(0,0,0,0);detail.setSpacing(16)
        self.details=label('');self.warning=label('','warning');self.line_table=table(['품목 · 규격','확정 수량','당시 단가','판매 금액'],[],numeric_columns=(1,2,3));self.line_table.setMinimumHeight(225)
        self.line_table.horizontalHeader().setMinimumSectionSize(132)
        detail.addWidget(self.details);detail.addWidget(self.warning);detail.addWidget(self.line_table,1);self.memo=label('','muted');detail.addWidget(self.memo)
        rv.addWidget(scroll(content),1)
        self.edit=button('내용 검토 · 정정',self.edit_current,icon_name='pencil');self.history=button('확정 이력',self.show_history,icon_name='history');self.cancel=button('판매 취소',self.cancel_current,role='danger',icon_name='trash-2')
        rv.addWidget(row(self.edit,self.history));rv.addWidget(self.cancel)
        self.split.addWidget(left);self.split.addWidget(right);self.split.setSizes([1040,650]);self.split.setStretchFactor(0,3);self.split.setStretchFactor(1,2)
        self.list.currentCellChanged.connect(self.selection)
        for w in (self.day,):w.dateChanged.connect(self.reload)
        self.query.textChanged.connect(self.reload);self.company.currentIndexChanged.connect(self.reload);self.state_filter.currentIndexChanged.connect(self.reload);self.undated.toggled.connect(self.reload)
        self.reload()

    def reload(self,*_):
        selected=self.selected['id']if self.selected else None
        self.rows=self.state.query(self.day.date().toString('yyyy-MM-dd'),company=self.company.currentText()if self.company.currentIndex()else'',text=self.query.text(),state=self.state_filter.currentData(),undated=self.undated.isChecked())
        values=[]
        for r in self.rows:
            amounts={};qty=0
            for i in r['lines']:
                try:_,n=numbers(i);amounts.setdefault(i['tax'],[]).append(n);qty+=int(i['quantity'])
                except ProposalError:pass
            from model import total
            amount=' / '.join(money(total(v))+'원'for v in amounts.values())if r['state']=='confirmed'else'검수 중'if r['state']=='draft'else'집계 제외'
            changes=self.state.source_changes(r);status=STATES[r['state']]+('\n원출고 변경'if changes else'')
            values.append((status,r['day'].replace('-','.')or'미정',r['customer']+'\n'+str(len(r['lines']))+'품목',str(qty)+'박스'if r['state']=='confirmed'else'확인 필요'if r['state']=='draft'else'이력 보존',amount))
        with QSignalBlocker(self.list):
            fill(self.list,values,(3,4))
            for n,r in enumerate(self.rows):
                role='cancelled'if r['state']=='cancelled'else'warning'if r['state']=='draft'or self.state.source_changes(r)else None
                for c in range(self.list.columnCount()):self.list.item(n,c).setData(STATUS_ROLE,role)
            index=next((n for n,r in enumerate(self.rows)if r['id']==selected),0 if self.rows else-1)
            self.list.setCurrentCell(index,0);self.list.selectRow(index)if index>=0 else self.list.clearSelection()
        result=self.state.summary(self.rows);self.count.setText(str(result['count'])+'건');self.boxes.setText(str(result['boxes'])+'박스')
        companies={company for company,tax in result['groups']}
        self.totals.setText('\n'.join((company+' · 'if len(companies)>1 else'')+TAX[tax]+' '+money(v)+'원'for (company,tax),v in result['groups'].items())or'확정 금액 없음')
        self.empty.setVisible(not self.rows);self.list.setVisible(bool(self.rows));self.note.setText('출고 건수와 품목 행 수는 별개입니다. 검수 중·취소는 합계에서 제외합니다.\n원출고 변경이 있어도 이전 확정값을 자동 재계산하지 않습니다.')
        self.selection()

    def selection(self,*_):
        n=self.list.currentRow();self.selected=self.rows[n]if 0<=n<len(self.rows)else None;r=self.selected
        self.edit.setEnabled(bool(r and r['state']!='cancelled'));self.cancel.setEnabled(bool(r and r['state']!='cancelled'));self.history.setEnabled(bool(r))
        if not r:self.name.setText('기록을 선택해 주세요.');self.details.setText('');self.warning.hide();fill(self.line_table,[]);self.memo.setText('');return
        self.name.setText(r['customer']);s=self.state.sources[r['source']]
        self.details.setText(STATES[r['state']]+'  |  '+r['company']+'\n판매일 '+(r['day'].replace('-','.')or'미정 · 직접 선택 필요')+'\n납품 장소 '+r['place']+'\n금액 조건: '+' / '.join(dict.fromkeys(TAX[i['tax']]for i in r['lines']))+'\n참고: 상차 예정 '+s['loading']+' / 하차 예정 '+s['unloading'])
        changes=self.state.source_changes(r);self.warning.setVisible(bool(changes)or r['state']=='draft')
        self.warning.setText('원출고 변경 · 재확인 필요: '+' · '.join(changes)+'\n이전 확정값을 유지합니다. 수정하려면 정정 사유를 남기세요.'if changes else'판매일·수량·단가 확인 필요. 미정을 0으로 채우지 않습니다.')
        data=[]
        for i in r['lines']:
            try:calc,amount=numbers(i)
            except ProposalError:calc=amount=''
            data.append((i['name']+'\n'+i['spec'],i['quantity']+' '+i['unit'],money(i['unit_price'])+'원',money(amount)+'원'+('\n수기 금액'if i['manual_amount']else'')))
        fill(self.line_table,data,(1,2,3));self.memo.setText('현재 기준 단가가 달라도 이 화면의 당시 단가·수기값은 유지합니다.\n판매 확정은 입금·정산·기존 업무 완료와 별개입니다.')

    def new(self):
        picker=SourcePicker(self.state,self)
        if picker.exec()!=QDialog.DialogCode.Accepted:return
        self.open_editor(picker.chosen)

    def open_editor(self,r):
        d=SalesEditor(self.state,r,self)
        if d.exec()==QDialog.DialogCode.Accepted:self.selected=d.saved;self.reload()

    def edit_current(self):
        if self.selected:self.open_editor(self.selected)

    def show_history(self):
        if not self.selected:return
        d=QDialog(self);d.resize(1100,600);lay=QVBoxLayout(d);lay.addWidget(label('판매 확인 · 정정 · 취소 이력','title'))
        lay.addWidget(table(['회차','조작','판매일','사유','기록 시각'],[(h['revision'],h['action'],h['day']or'미정',h['reason'],h['at'])for h in self.selected['history']]),1)
        lay.addWidget(label('원래 출고/증빙 이력과 별도입니다. 이전 품목·수량·금액 스냅샷을 보존하는 설계입니다.','muted'));lay.addWidget(button('닫기',d.accept));style(d);d.exec()

    def cancel_current(self):
        if not self.selected:return
        d=QDialog(self);d.resize(760,440);lay=QVBoxLayout(d);lay.addWidget(label('판매 기록 취소','title'));lay.addWidget(label('판매 집계에서 제외하되 이력은 남깁니다. 원래 출고·증빙·AJ·KPP는 유지합니다.'))
        reason=multiline_edit();reason.setPlaceholderText('취소 사유 필수');lay.addWidget(reason,1);error=label('');lay.addWidget(error)
        def cancel():
            try:self.state.cancel(self.selected['id'],reason.toPlainText())
            except ProposalError as exc:error.setText(str(exc));return
            d.accept();self.reload()
        lay.addWidget(row(button('계속 편집',d.reject),button('판매 취소',cancel,role='danger')));style(d);d.exec()


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.state=PreviewState();self.resize(1920,1080);self.setWindowTitle('업무돌이 · 판매 실적/판매일보 UI·저장 설계')
        root=QWidget();layout=QHBoxLayout(root);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        side=QWidget();side.setObjectName('sidebar');side.setFixedWidth(208);nav=QVBoxLayout(side);nav.setContentsMargins(16,24,16,24);nav.setSpacing(16)
        nav.addWidget(label('업무돌이','title'));nav.addWidget(label('UI 검토 시제품','muted'))
        for text,glyph in [('홈','house'),('출고 조회','truck'),('판매 실적','clipboard-check'),('달력','calendar-days'),('업무일지','pencil')]:nav.addWidget(module_button(text,checked=text=='판매 실적',enabled=text=='판매 실적',icon_name=glyph))
        nav.addStretch();nav.addWidget(label('합성 메모리 전용\n제품/DB 미연결','muted'));layout.addWidget(side)
        self.page=SalesPage(self.state);layout.addWidget(self.page,1);self.setCentralWidget(root);apply_design(root)


def capture():
    out=ROOT/'output/sales-step5-v1';out.mkdir(parents=True,exist_ok=True);app=QApplication.instance()
    window=PreviewWindow();window.show();window.resize(1920,1080)
    def snap(w,name):
        for _ in range(3):app.processEvents()
        assert w.grab().save(str(out/(name+'.png')))
    snap(window,'daily-overview');window.page.list.selectRow(3);snap(window,'source-changed');window.page.list.selectRow(4);snap(window,'cancelled-record')
    picker=SourcePicker(window.state,window);picker.show();snap(picker,'source-picker');picker.list.selectRow(0);snap(picker,'duplicate-source');picker.hide()
    draft=SalesEditor(window.state,window.state.candidate('f'),window);draft.show();snap(draft,'draft-date-needed');draft.known.setChecked(True);draft.memo.setPlainText('사용자가 직접 검수한 합성 메모');snap(draft,'ready-to-confirm');draft.hide()
    failed=SalesEditor(window.state,window.state.candidate('f'),window);failed.known.setChecked(True);failed.memo.setPlainText('저장 실패에도 보존할 메모');failed.show();failed.error.setText('합성 저장 실패 · 입력과 기존 기록은 유지합니다. 다시 시도해 주세요.');snap(failed,'save-failure');failed.hide()
    correction=SalesEditor(window.state,window.state.records[0],window);correction.show();correction.reason.setText('품목 금액 대조 후 직접 정정');snap(correction,'correction-price-compare');correction.hide()
    prompt=Prompt(window,'저장하지 않은 변경','판매일·수량·단가·메모에 저장하지 않은 변경이 있습니다.',(('계속 편집','cancel'),('변경 버리기','confirm')));prompt.show();snap(prompt,'unsaved');prompt.hide()
    window.page.query.setText('존재하지 않는 합성 거래처');snap(window,'empty');window.page.query.clear();window.resize(1280,800);snap(window,'small-window')
    for weight in ('Regular','SemiBold','Bold'):(out/f'Pretendard-{weight}.ttf').write_bytes(read_resource('fonts/Pretendard-'+weight+'.ttf'))
    (out/'capture.json').write_text(json.dumps(dict(synthetic_only=True,storage='memory',product_imported=False,database_used=False,qt_scale='1',reference_size=[1920,1080],capture='Qt client/widget images; not a full Windows desktop',screens=[p.name for p in out.glob('*.png')]),ensure_ascii=False,indent=2),encoding='utf-8')
    for d in (picker,draft,failed,correction,prompt):d.hide();d.deleteLater()
    window.hide();window.deleteLater();app.processEvents();print(str(out))


def main():
    sys.addaudithook(guard);app=QApplication([])
    if '--capture'in sys.argv:capture();return 0
    w=PreviewWindow();w.showMaximized();return app.exec()


if __name__=='__main__':raise SystemExit(main())
