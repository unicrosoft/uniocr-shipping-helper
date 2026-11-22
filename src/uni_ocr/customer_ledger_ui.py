"""Cancellable, owned customer-ledger UI. All operations are read-only."""
from threading import Event
from PySide6.QtCore import Qt,QDate,QObject,QThread,Signal,Slot
from PySide6.QtWidgets import QDialog,QWidget,QVBoxLayout,QBoxLayout,QTableWidgetItem,QHeaderView
import _uni_ui_library
from uni_ui.design import label,button,table,scroll,date_edit,line_edit,STATUS_ROLE
from shipping_design import style_dialog
from catalog_ui import fit_dialog
from shipping_store import ShippingError
from closing_data import Cancelled,check_stop,opened
from monthly_closing_data import ReportReader
from monthly_closing_ui import flow,choice,ReportTable,HtmlDialog
from monthly_closing_preview import evidence_document,text
from customer_ledger_data import Spec,read,fresh,selected,evidence
from customer_ledger_preview import HEADERS,cells,totals,parties,document


def fill(view,values,numeric=(),roles=(),tooltips=()):
    view.blockSignals(True);view.setRowCount(len(values))
    for i,row in enumerate(values):
        for c,v in enumerate(row):
            item=QTableWidgetItem(str(v));item.setToolTip('<qt>'+text(tooltips[i] if tooltips else str(v))+'</qt>')
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c in numeric else Qt.AlignmentFlag.AlignLeft))
            if roles and roles[i]:item.setData(STATUS_ROLE,roles[i])
            view.setItem(i,c,item)
    view.resizeRowsToContents()
    for i in range(view.rowCount()):
        lines=max(view.item(i,c).text().count('\n')+1 for c in range(view.columnCount()))
        view.setRowHeight(i,max(view.rowHeight(i)+16,view.fontMetrics().height()*lines+16))
    view.clearSelection();view.setCurrentCell(-1,-1);view.blockSignals(False)


class LedgerTable(ReportTable):
    def __init__(self,parent=None,*,exceptions=False):
        self.exceptions=exceptions;super().__init__('sales',parent)
        self.table.setColumnCount(len(HEADERS));self.table.setHorizontalHeaderLabels(HEADERS)
        for i,w in enumerate((160,224,120,144,200,280)):self.table.setColumnWidth(i,w)

    def render(self,selected=None):
        rows=self.rows[self.page*100:(self.page+1)*100]
        tips=['당시 '+r['company']+' / '+r['customer']+' / '+(r['customer_business'] or '사업자번호 미확인')+'\n'+'\n'.join(cells(r,exception=self.exceptions)) for r in rows]
        roles=['cancelled' if r['state']=='cancelled' else 'warning' if self.exceptions or r['warning'] else '' for r in rows]
        fill(self.table,[cells(r,exception=self.exceptions) for r in rows],(2,3,4),roles,tips)
        if selected:
            i=next((i for i,r in enumerate(rows) if (r['id'],r['line_key'])==(selected['id'],selected['line_key'])),None)
            if i is not None:self.table.selectRow(i)
        self.previous.setEnabled(self.page>0);self.next.setEnabled((self.page+1)*100<len(self.rows))
        self.caption.setText(f'전체 {len(self.rows)}품목행 · 출처 {len({r["id"] for r in self.rows})}건 · {self.page+1}페이지')
        self.selection_changed.emit()


class ExceptionsDialog(QDialog):
    source_requested=Signal(object)

    def __init__(self,g,parent=None):
        super().__init__(parent);self.setWindowTitle('제외·날짜 미확인 기록');l=QVBoxLayout(self)
        l.addWidget(label('제외·날짜 미확인 기록','title'));l.addWidget(label(parties(g),'section'))
        l.addWidget(label('검수 사본·취소는 소계에서 제외합니다. 날짜 미확인 자료의 기간 포함 여부는 추정하지 않습니다.','warning'))
        self.records=LedgerTable(exceptions=True);l.addWidget(self.records,1)
        self.evidence=button('선택 판매의 저장 근거',self.ask);l.addWidget(flow(self.evidence,button('닫기',self.reject)))
        style_dialog(self);fit_dialog(self,1500,900);self.records.display(g['excluded']+g['unknown']);self.gate()
        self.records.selection_changed.connect(self.gate)

    def gate(self):self.evidence.setEnabled(self.records.selected() is not None)

    def ask(self):
        r=self.records.selected()
        if r:self.source_requested.emit(r)


class ReadJob(QObject):
    result=Signal(object)
    finished=Signal()

    def __init__(self,path,spec,stop,operation,snapshot,key,row):
        super().__init__();self.path=path;self.spec=spec;self.stop=stop;self.operation=operation;self.snapshot=snapshot;self.key=key;self.row=row

    @Slot()
    def run(self):
        try:
            if self.operation=='query':value=dict(snapshot=read(self.path,self.spec,self.stop))
            else:
                with opened(self.path,self.stop,reader_type=ReportReader) as reader:
                    if self.operation=='evidence':value=dict(html=evidence_document('sales',evidence(reader,self.snapshot,self.key,self.row,self.stop)))
                    else:
                        current=fresh(reader,self.snapshot,self.stop);g=selected(current,self.key)
                        value=dict(html=document(current,self.key,self.stop)) if self.operation=='preview' else dict(group=g)
            check_stop(self.stop);self.result.emit(dict(ok=True,operation=self.operation,**value))
        except Cancelled:self.result.emit(dict(ok=False,cancelled=True,operation=self.operation))
        except Exception as exc:self.result.emit(dict(ok=False,operation=self.operation,message=str(exc) if isinstance(exc,ShippingError) else '판매 마감원장을 읽지 못했습니다. 기존 자료와 입력은 유지합니다. 다시 조회해 주세요.'))
        finally:self.finished.emit()


class CustomerLedgerDialog(QDialog):
    loaded=Signal()

    def __init__(self,store,parent=None,*,day=None):
        super().__init__(parent);self.path=store.path;self.snapshot=None;self.thread=None;self.worker=None;self.stop=None;self.closing=False;self.failed=False
        self.child_dialog=None;self.evidence_dialog=None;self.evidence_owner=None
        self.setWindowTitle('거래처별 판매 마감원장 · 사내 검토용');self.setMinimumSize(600,420)
        outer=QVBoxLayout(self);content=QWidget();l=QVBoxLayout(content);l.setContentsMargins(0,0,0,0);l.setSpacing(16)
        l.addWidget(label('거래처별 판매 마감원장','title'))
        l.addWidget(label('당시 확정 판매 검토 · 입금·이월·미수·잔액은 계산하지 않습니다. 회사 양식 미확정 · 팩스/실제 인쇄 보류','muted'))
        d=day or QDate.currentDate();self.start=date_edit(QDate(d.year(),d.month(),1));self.end=date_edit(QDate(d.year(),d.month(),d.daysInMonth()))
        self.company=choice({'all':'전체 회사',**store.company_choices()});self.company.setMinimumWidth(224)
        self.search=line_edit(placeholder='거래처명·사업자번호');self.search.setMinimumWidth(240)
        self.query=button('조회',self.reload,primary=True,icon_name='search')
        l.addWidget(flow(label('판매일'),self.start,label('~'),self.end,label('우리 업체'),self.company,self.search,self.query))
        self.applied=label('아직 조회하지 않았습니다.','info');l.addWidget(self.applied)
        split=QWidget();self.columns=QBoxLayout(QBoxLayout.Direction.LeftToRight,split);self.columns.setContentsMargins(0,0,0,0);self.columns.setSpacing(24)
        left=QWidget();ll=QVBoxLayout(left);ll.setContentsMargins(0,0,0,0);ll.setSpacing(16)
        ll.addWidget(label('거래처 목록 · 업체별로 분리','section'))
        self.groups=table(['거래처 / 우리 업체','확정 판매','확정 금액 · 세금별'],[],numeric_columns=(1,2));self.groups.setMinimumHeight(220)
        self.groups.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i,w in enumerate((248,112,240)):self.groups.setColumnWidth(i,w)
        ll.addWidget(self.groups,1);ll.addWidget(label('동명 거래처도 연결이 다르면 합치지 않습니다. 전화번호를 팩스번호로 사용하지 않습니다.','warning'))
        right=QWidget();rl=QVBoxLayout(right);rl.setContentsMargins(0,0,0,0);rl.setSpacing(16)
        self.heading=label('거래처를 선택해 주세요.','section');self.scope=label('','muted');rl.addWidget(self.heading);rl.addWidget(self.scope)
        self.records=LedgerTable();rl.addWidget(self.records,1);self.total=label('','section');rl.addWidget(self.total)
        self.exception_note=label('','warning');rl.addWidget(self.exception_note)
        self.columns.addWidget(left,1);self.columns.addWidget(right,2);l.addWidget(split,1);self.scroll=scroll(content);outer.addWidget(self.scroll,1)
        self.status=label('기존 출고·당시 금액·완료 이력은 변경하지 않습니다.','muted');outer.addWidget(self.status)
        self.exclusions=button('제외·날짜 미확인 기록 보기',lambda:self.begin('exceptions'))
        self.preview=button('선택 거래처 미리보기',lambda:self.begin('preview'))
        self.evidence=button('선택 판매의 저장 근거',self.open_evidence);self.close_button=button('닫기',self.reject)
        outer.addWidget(flow(self.exclusions,self.preview,self.evidence,self.close_button))
        for w in (self.start,self.end):w.dateChanged.connect(self.pending)
        self.company.currentIndexChanged.connect(self.pending);self.search.textChanged.connect(self.pending);self.search.returnPressed.connect(self.reload)
        self.groups.currentCellChanged.connect(self.select_group);self.records.selection_changed.connect(self.buttons)
        style_dialog(self);fit_dialog(self,1920,1080)
        self.records.table.setColumnWidth(0,max(160,self.records.table.fontMetrics().horizontalAdvance('2026-11-30')+40));self.buttons()

    @property
    def busy(self):return self.thread is not None

    def spec(self):return Spec(self.start.date().toString('yyyy-MM-dd'),self.end.date().toString('yyyy-MM-dd'),self.company.currentData(),self.search.text())

    def group(self):
        i=self.groups.currentRow()
        return self.snapshot['groups'][i] if self.snapshot and 0<=i<len(self.snapshot['groups']) else None

    def pending(self,*_):
        if self.snapshot and self.spec()!=self.snapshot['spec']:self.status.setText('조회 조건 변경 · 조회를 눌러 표시 자료와 미리보기 범위에 반영해 주세요. 기존 표시는 유지합니다.')
        self.buttons()

    def buttons(self,*_):
        g=self.group();valid=bool(self.snapshot and not self.failed and not self.busy and self.spec()==self.snapshot['spec'] and g)
        for w in (self.start,self.end,self.company,self.search,self.query,self.groups,self.records):w.setEnabled(not self.busy)
        self.preview.setEnabled(valid);self.exclusions.setEnabled(valid and bool(g['excluded'] or g['unknown']));self.evidence.setEnabled(valid and self.records.selected() is not None)
        self.close_button.setText('조회 중지 후 닫기' if self.busy else '닫기')
        if isinstance(self.child_dialog,ExceptionsDialog):self.child_dialog.evidence.setEnabled(valid and self.child_dialog.records.selected() is not None)

    def reload(self):self.begin('query')

    def open_evidence(self):
        r=self.records.selected()
        if self.evidence.isEnabled():self.begin('evidence',r)

    def begin(self,operation,row=None):
        if self.busy or self.closing:return
        g=self.group()
        if operation!='query' and (not g or self.failed or self.spec()!=self.snapshot['spec']):return
        try:self.spec().validate()
        except ShippingError as exc:self.failed=True;self.status.setText(str(exc));self.buttons();return
        self.evidence_owner=self.child_dialog if operation=='evidence' else None
        self.stop=Event();self.thread=QThread(self);self.worker=ReadJob(self.path,self.spec(),self.stop,operation,self.snapshot,g['key'] if g else None,row)
        self.worker.moveToThread(self.thread);self.thread.started.connect(self.worker.run);self.worker.result.connect(self.receive)
        self.worker.finished.connect(self.thread.quit);self.worker.finished.connect(self.worker.deleteLater);self.thread.finished.connect(self.finished_job);self.thread.finished.connect(self.thread.deleteLater)
        self.status.setText('판매 자료를 읽는 중… 원본과 당시 값은 유지합니다.');self.buttons();self.thread.start()

    @Slot(object)
    def receive(self,v):
        if self.closing:return
        if v['operation']=='evidence' and self.evidence_owner is not self.child_dialog:
            self.status.setText('근거를 요청한 창을 닫았습니다. 기존 자료는 유지합니다.');return
        if not v['ok']:self.failed=True;self.status.setText('조회를 중지했습니다. 기존 자료는 유지합니다.' if v.get('cancelled') else v['message']);return
        self.failed=False
        if v['operation']=='query':
            old=self.snapshot;g=self.group();key=g['key'] if g and old['spec']==v['snapshot']['spec'] else None
            self.snapshot=v['snapshot'];self.company.blockSignals(True);self.company.clear()
            for k,t in {'all':'전체 회사',**self.snapshot['companies']}.items():self.company.addItem(t,k)
            self.company.setCurrentIndex(max(0,self.company.findData(self.snapshot['spec'].company)));self.company.blockSignals(False)
            fill(self.groups,[(' / '.join(g['customers'])+'\n'+' / '.join(g['companies'])+'\n'+' / '.join(g['businesses']),f'{g["count"]}건\n{g["lines"]}품목행',totals(g)) for g in self.snapshot['groups']],(1,2))
            self.records.display([]);self.heading.setText('조회된 내용이 없습니다.' if not self.snapshot['groups'] else '거래처를 선택해 주세요.')
            self.scope.setText('');self.total.setText('');self.exception_note.setText('')
            if self.snapshot['groups']:self.groups.selectRow(next((i for i,g in enumerate(self.snapshot['groups']) if g['key']==key),0))
            s=self.snapshot['spec'];self.applied.setText('적용 판매일 '+s.start+' ~ '+s.end+' / '+self.company.currentText()+' / 거래처 검색 '+(s.query or '전체')+'\n조회 시각 '+self.snapshot['created_at'])
        elif v['operation']=='exceptions':
            d=ExceptionsDialog(v['group'],self);self.child_dialog=d;d.source_requested.connect(lambda row:self.begin('evidence',row));d.finished.connect(lambda *_:self.child_finished(d));d.open()
        else:
            d=HtmlDialog('선택 거래처 1곳 · 판매 마감원장 미리보기' if v['operation']=='preview' else '선택 판매의 저장 근거',v['html'],self.child_dialog or self)
            if v['operation']=='preview':self.child_dialog=d;d.finished.connect(lambda *_:self.child_finished(d))
            else:self.evidence_dialog=d;d.finished.connect(lambda *_:self.evidence_finished(d))
            d.open()
        self.status.setText('조회 완료 · 저장값은 변경하지 않았습니다. 인쇄·팩스 전송은 하지 않습니다.');self.loaded.emit()

    def select_group(self,*_):
        g=self.group()
        if g:
            self.heading.setText(parties(g));self.scope.setText(' / '.join(g['businesses'])+f' / 확정 판매 {g["count"]}건 · 품목 {g["lines"]}행 / 선택한 업체·거래처만 표시')
            self.records.display(g['rows']);self.total.setText(totals(g));self.exception_note.setText(f'검수 사본·취소 제외 {len(g["excluded"])}행 / 날짜 미확인 별도 {len(g["unknown"])}행 · 기간 포함 여부 미확정')
        self.buttons()

    def child_finished(self,d):
        if self.busy and self.evidence_owner is d:self.stop.set()
        if self.child_dialog is d:self.child_dialog=None
        d.deleteLater()

    def evidence_finished(self,d):
        if self.evidence_dialog is d:self.evidence_dialog=None
        d.deleteLater()

    @Slot()
    def finished_job(self):
        self.thread=None;self.worker=None;self.evidence_owner=None
        if self.closing:super().reject()
        else:self.buttons()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'columns'):self.columns.setDirection(QBoxLayout.Direction.TopToBottom if self.width()<1150 else QBoxLayout.Direction.LeftToRight)

    def reject(self):
        if self.evidence_dialog:self.evidence_dialog.reject()
        if self.child_dialog:self.child_dialog.reject()
        if self.busy:self.closing=True;self.stop.set();self.status.setText('읽기를 중지한 뒤 닫습니다. 기존 자료는 유지합니다.');return
        super().reject()
