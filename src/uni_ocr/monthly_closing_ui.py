"""Owned, cancellable read-only monthly reporting. User actions stay separate."""
from threading import Event
from PySide6.QtCore import Qt,QDate,QThread,QObject,Signal,Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QBoxLayout,QComboBox,QCheckBox,
    QTextBrowser,QTableWidgetItem,QHeaderView,QStackedWidget)
import _uni_ui_library
from uni_ui.design import label,button,module_button,panel,table,scroll,date_edit,multiline_edit,STATUS_ROLE
from shipping_design import style_dialog
from catalog_ui import fit_dialog
from ui_layout import FlowLayout
from shipping_store import ShippingError
from closing_data import Cancelled,opened,check_stop
from monthly_closing_data import Spec,ReportReader,read,collect,evidence,FREIGHT_BASES,AJ_BASES
from monthly_closing_preview import CARRIERS,TITLES,HEADERS,cells,totals,scope_caption,document,evidence_document


def flow(*widgets):
    w=QWidget();layout=FlowLayout(w,spacing=8)
    for child in widgets:layout.addWidget(child)
    return w


def choice(values):
    w=QComboBox();w.setMinimumHeight(48)
    for key,name in values.items():w.addItem(name,key)
    return w


class ReadJob(QObject):
    result=Signal(object)
    finished=Signal()

    def __init__(self,path,spec,stop,operation,*,snapshot=None,sections=(),selected=None):
        super().__init__();self.path=path;self.spec=spec;self.stop=stop;self.operation=operation
        self.snapshot=snapshot;self.sections=tuple(sections);self.selected=selected

    @Slot()
    def run(self):
        try:
            if self.operation=='query':value=dict(snapshot=read(self.path,self.spec,self.stop))
            elif self.operation=='evidence':
                kind,row=self.selected;revision=row['revision'] if kind!='freight' else row['version']
                data=evidence(self.path,self.snapshot,kind,row['id'],revision,self.stop)
                value=dict(html=evidence_document(kind,data))
            else:
                with opened(self.path,self.stop,reader_type=ReportReader) as reader:
                    fresh=collect(reader,self.spec,self.stop)
                    if fresh['token']!=self.snapshot['token']:raise ShippingError('조회 후 자료가 변경됐습니다. 다시 조회한 뒤 출력 범위를 확인해 주세요. 기존 자료는 유지합니다.')
                    value=dict(html=document(self.snapshot,self.sections,self.stop))
            check_stop(self.stop);self.result.emit(dict(ok=True,operation=self.operation,**value))
        except Cancelled:self.result.emit(dict(ok=False,cancelled=True,operation=self.operation))
        except Exception as exc:
            self.result.emit(dict(ok=False,operation=self.operation,message=str(exc) if isinstance(exc,ShippingError) else '마감 자료를 읽지 못했습니다. 기존 자료와 입력은 유지합니다. 다시 조회해 주세요.'))
        finally:self.finished.emit()


class ReportTable(QWidget):
    selection_changed=Signal()

    def __init__(self,kind,parent=None):
        super().__init__(parent);self.kind=kind;self.rows=[];self.page=0
        lay=QVBoxLayout(self);lay.setContentsMargins(0,0,0,0);lay.setSpacing(8)
        self.table=table(HEADERS[kind],[]);self.table.setMinimumHeight(200)
        self.table.horizontalHeader().setMinimumSectionSize(128)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        for c in range(self.table.columnCount()):self.table.setColumnWidth(c,180 if kind=='sales' else 170)
        lay.addWidget(self.table,1)
        self.caption=label('');self.previous=button('이전 100행',lambda:self.turn(-1));self.next=button('다음 100행',lambda:self.turn(1))
        lay.addWidget(flow(self.previous,self.caption,self.next))
        self.table.currentCellChanged.connect(lambda *_:self.selection_changed.emit())

    def selected(self):
        i=self.page*100+self.table.currentRow()
        return self.rows[i] if self.table.currentRow()>=0 and i<len(self.rows) else None

    def display(self,rows,*,preserve=False):
        old=self.selected() if preserve else None;self.rows=rows
        if old:
            index=next((i for i,r in enumerate(rows) if r['id']==old['id'] and r.get('line_key')==old.get('line_key')),None)
            self.page=index//100 if index is not None else min(self.page,max(0,(len(rows)-1)//100))
        else:self.page=0
        self.render(old)

    def render(self,selected=None):
        view=self.table;view.blockSignals(True);values=self.rows[self.page*100:(self.page+1)*100];view.setRowCount(len(values));target=None
        for i,r in enumerate(values):
            role='cancelled' if r.get('state')=='cancelled' or r.get('status')=='cancelled' else 'warning' if r.get('warning') or r.get('warnings') else ''
            for c,v in enumerate(cells(self.kind,r)):
                item=QTableWidgetItem(str(v));item.setToolTip(str(v))
                item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if c in ({'sales':(3,4,5),'freight':(2,),'aj':(2,3)}[self.kind]) else Qt.AlignmentFlag.AlignLeft))
                if role:item.setData(STATUS_ROLE,role)
                elif r.get('complete'):
                    # Borrow the existing all-work-complete result. A sales
                    # confirmation or dispatch receipt alone never sets it.
                    item.setBackground(QColor('#EEEEEE'));item.setForeground(QColor('#555555'))
                view.setItem(i,c,item)
            if selected and r['id']==selected['id'] and r.get('line_key')==selected.get('line_key'):target=i
        view.resizeRowsToContents();view.clearSelection();view.setCurrentCell(-1,-1)
        if target is not None:view.selectRow(target)
        self.previous.setEnabled(self.page>0);self.next.setEnabled((self.page+1)*100<len(self.rows))
        unit='품목 행' if self.kind=='sales' else '출고' if self.kind=='freight' else '전표'
        self.caption.setText(f'전체 {len(self.rows)}{unit} · 출처 {len({r["id"] for r in self.rows})}건 · {self.page+1}페이지')
        view.blockSignals(False);self.selection_changed.emit()

    def turn(self,delta):
        target=self.page+delta
        if 0<=target<max(1,(len(self.rows)+99)//100):self.page=target;self.render()


class ScopeDialog(QDialog):
    def __init__(self,snapshot,kind,parent=None):
        super().__init__(parent);self.sections=();self.setWindowTitle('출력 대상·범위 확인')
        lay=QVBoxLayout(self);lay.addWidget(label('출력 대상·범위 확인','section'))
        available=('sales',) if kind=='sales' else ('freight','aj')
        lay.addWidget(label(scope_caption(snapshot,available)))
        self.targets={}
        for key in available:
            cb=QCheckBox(TITLES[key]+f' · 전체 {len(snapshot[key])}행 / 날짜 미확인 별도 {len(snapshot["unknown"][key])}행')
            cb.setChecked(True);cb.setMinimumHeight(48);lay.addWidget(cb);self.targets[key]=cb
            cb.toggled.connect(self.gate)
        lay.addWidget(label('선택 행·현재 페이지가 아닌 조회 전체와 별도 날짜 미확인 목록입니다. 실제 인쇄·전송·마감 완료는 하지 않습니다.','warning'))
        self.go=button('사내 검토용 미리보기',self.take,primary=True);lay.addWidget(flow(button('취소',self.reject),self.go))
        style_dialog(self);self.resize(880,self.sizeHint().height());fit_dialog(self,880,self.sizeHint().height())

    def gate(self):self.go.setEnabled(any(w.isChecked() for w in self.targets.values()))

    def take(self):
        self.sections=tuple(k for k,w in self.targets.items() if w.isChecked())
        if self.sections:self.accept()


class HtmlDialog(QDialog):
    def __init__(self,title,html,parent=None):
        super().__init__(parent);self.setWindowTitle(title);lay=QVBoxLayout(self)
        lay.addWidget(label(title,'section'));self.browser=QTextBrowser();self.browser.setOpenExternalLinks(False);self.browser.setOpenLinks(False);self.browser.setHtml(html)
        lay.addWidget(self.browser,1);self.print_button=button('실제 인쇄 · 양식 검토 중',enabled=False)
        lay.addWidget(flow(button('닫기',self.reject),self.print_button));style_dialog(self);fit_dialog(self,1560,900)


class MonthlyClosingDialog(QDialog):
    loaded=Signal()

    def __init__(self,store,parent=None,*,day=None):
        super().__init__(parent);self.path=store.path;self.snapshot=None;self.thread=None;self.worker=None;self.stop=None;self.closing=False;self.failed=False
        self.child_dialog=None;self.mode='sales';self.setWindowTitle('월간 마감 자료 · 사내 검토용')
        self.setMinimumSize(600,420);outer=QVBoxLayout(self)
        content=QWidget();lay=QVBoxLayout(content);lay.setContentsMargins(0,0,0,0);lay.setSpacing(16)
        lay.addWidget(label('월간 마감 자료','title'));lay.addWidget(label('사내 검토용 · 회사 양식 미확정 · 판매·운임·실제 수량의 의미를 구분합니다.','muted'))
        self.sales_tab=module_button('판매 월간',lambda:self.switch('sales'),checked=True)
        self.ops_tab=module_button('운송비 · AJ 파레트',lambda:self.switch('operations'))
        lay.addWidget(flow(self.sales_tab,self.ops_tab))
        d=day or QDate.currentDate();self.start=date_edit(QDate(d.year(),d.month(),1));self.end=date_edit(QDate(d.year(),d.month(),d.daysInMonth()))
        self.company=choice({'all':'전체 회사',**store.company_choices()});self.query=button('조회',self.reload,primary=True,icon_name='search')
        lay.addWidget(flow(label('기간'),self.start,label('~'),self.end,label('우리 업체'),self.company,self.query))
        self.applied=label('아직 조회하지 않았습니다.','info');lay.addWidget(self.applied)
        self.stack=QStackedWidget();lay.addWidget(self.stack,1)
        sales=QWidget();sl=QVBoxLayout(sales);sl.setContentsMargins(0,0,0,0);sl.setSpacing(16)
        self.customer=choice({'all':'전체 거래처'});sl.addWidget(flow(label('판매일 기준 / 판매 거래처'),self.customer))
        sl.addWidget(label('당시 확정 단가·수기 최종금액 보존 / 사본·취소 합계 제외 / 업체·거래처·세금별 소계','muted'))
        self.sales_table=ReportTable('sales');sl.addWidget(self.sales_table,1);self.sales_total=multiline_edit(read_only=True);self.sales_total.setFixedHeight(88);sl.addWidget(self.sales_total)
        self.sale_evidence=button('선택 판매의 저장 근거',lambda:self.show_evidence('sales'));self.sale_unknown=button('판매일 미확인 기록',lambda:self.show_unknown('sales'))
        sl.addWidget(flow(self.sale_evidence,self.sale_unknown));self.stack.addWidget(sales)
        self.operations=QWidget();self.columns=QBoxLayout(QBoxLayout.Direction.LeftToRight,self.operations);self.columns.setContentsMargins(0,0,0,0);self.columns.setSpacing(24)
        fp,fl=panel('저장된 확정 운임');ap,al=panel('AJ 전표 · 실제 이동');self.columns.addWidget(fp,1);self.columns.addWidget(ap,1)
        for layout in (fl,al):layout.setContentsMargins(16,16,16,16);layout.setSpacing(8)
        self.carrier=choice(CARRIERS);self.fb=choice(FREIGHT_BASES);self.ab=choice(AJ_BASES)
        fl.addWidget(flow(label('운송업체'),self.carrier,label('날짜 기준'),self.fb));al.addWidget(flow(label('날짜 기준'),self.ab))
        fl.addWidget(label('확정 운임은 청구·지급·정산액과 구분합니다.','warning'))
        al.addWidget(label('기재·검수·실제 수량 구분 / OCR 후보 합산 제외','warning'))
        self.freight_table=ReportTable('freight');self.aj_table=ReportTable('aj');fl.addWidget(self.freight_table,1);al.addWidget(self.aj_table,1)
        self.freight_total=multiline_edit(read_only=True);self.aj_total=multiline_edit(read_only=True)
        for field,l in ((self.freight_total,fl),(self.aj_total,al)):field.setFixedHeight(88);l.addWidget(field)
        self.fare_evidence=button('선택 운임의 저장 근거',lambda:self.show_evidence('freight'));self.aj_evidence=button('선택 전표의 확인 근거',lambda:self.show_evidence('aj'))
        self.fare_unknown=button('운송 날짜 미확인 기록',lambda:self.show_unknown('freight'));self.aj_unknown=button('AJ 날짜 미확인 기록',lambda:self.show_unknown('aj'))
        fl.addWidget(flow(self.fare_evidence,self.fare_unknown));al.addWidget(flow(self.aj_evidence,self.aj_unknown));self.stack.addWidget(self.operations)
        self.scroll=scroll(content);outer.addWidget(self.scroll,1)
        self.status=label('원문·기존 값·완료 이력은 변경하지 않습니다.','muted');outer.addWidget(self.status)
        self.scope_button=button('출력 범위 확인',self.open_scope);self.close_button=button('닫기',self.reject)
        outer.addWidget(flow(self.scope_button,self.close_button))
        for w in (self.start,self.end):w.dateChanged.connect(self.pending)
        for w in (self.company,self.customer,self.carrier,self.fb,self.ab):w.currentIndexChanged.connect(self.pending)
        for t in (self.sales_table,self.freight_table,self.aj_table):t.selection_changed.connect(self.buttons)
        style_dialog(self);fit_dialog(self,1920,1080);self.buttons()

    @property
    def busy(self):return self.thread is not None

    def spec(self):return Spec(self.start.date().toString('yyyy-MM-dd'),self.end.date().toString('yyyy-MM-dd'),self.company.currentData(),self.customer.currentData(),self.carrier.currentData(),self.fb.currentData(),self.ab.currentData())

    def pending(self,*_):
        if self.snapshot and self.snapshot['spec']!=self.spec():self.status.setText('조회 조건 변경 · 조회를 눌러 표시 자료와 출력 범위에 반영해 주세요.')
        self.buttons()

    def buttons(self):
        busy=self.busy;valid=bool(self.snapshot and not self.failed and self.snapshot['spec']==self.spec())
        for w in (self.start,self.end,self.company,self.customer,self.carrier,self.fb,self.ab,self.query,self.sales_tab,self.ops_tab):w.setEnabled(not busy)
        self.scope_button.setEnabled(not busy and valid)
        for key,t,b,u in (('sales',self.sales_table,self.sale_evidence,self.sale_unknown),('freight',self.freight_table,self.fare_evidence,self.fare_unknown),('aj',self.aj_table,self.aj_evidence,self.aj_unknown)):
            t.setEnabled(not busy);b.setEnabled(not busy and valid and t.selected() is not None);u.setEnabled(not busy and valid and bool(self.snapshot['unknown'][key]))
        self.close_button.setText('조회 중지 후 닫기' if busy else '닫기')

    def switch(self,mode):
        self.mode=mode;self.stack.setCurrentIndex(0 if mode=='sales' else 1)
        self.sales_tab.setChecked(mode=='sales');self.ops_tab.setChecked(mode!='sales')

    def reload(self):self.begin('query')

    def begin(self,operation,*,sections=(),selected=None):
        if self.busy or self.closing:return
        try:self.spec().validate()
        except ShippingError as exc:self.failed=True;self.status.setText(str(exc));self.buttons();return
        self.stop=Event();self.thread=QThread(self);self.worker=ReadJob(self.path,self.spec(),self.stop,operation,snapshot=self.snapshot,sections=sections,selected=selected)
        self.worker.moveToThread(self.thread);self.thread.started.connect(self.worker.run);self.worker.result.connect(self.receive)
        self.worker.finished.connect(self.thread.quit);self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.finished_job);self.thread.finished.connect(self.thread.deleteLater)
        self.status.setText('저장된 자료를 읽는 중… 원문·판매값·완료 상태는 변경하지 않습니다.');self.buttons();self.thread.start()

    @Slot(object)
    def receive(self,value):
        if self.closing:return
        if not value['ok']:
            self.failed=True;self.status.setText('조회를 중지했습니다. 기존 화면과 자료는 유지합니다.' if value.get('cancelled') else value['message']);return
        self.failed=False
        if value['operation']=='query':
            old=self.snapshot;self.snapshot=value['snapshot'];preserve=bool(old and old['spec']==self.snapshot['spec'])
            self.update_choices(self.company,{'all':'전체 회사',**self.snapshot['companies']},self.snapshot['spec'].company)
            self.update_choices(self.customer,{'all':'전체 거래처',**self.snapshot['customers']},self.snapshot['spec'].customer)
            for key,t,summary in (('sales',self.sales_table,self.sales_total),('freight',self.freight_table,self.freight_total),('aj',self.aj_table,self.aj_total)):
                t.display(self.snapshot[key],preserve=preserve);summary.setPlainText(totals(self.snapshot,key))
            s=self.snapshot['spec']
            self.applied.setText('적용 '+s.start+' ~ '+s.end+' / '+self.snapshot['companies'].get(s.company,'전체 회사')+
                ' / 판매일 / 운송비 '+FREIGHT_BASES[s.freight_basis]+'·'+CARRIERS[s.carrier]+' / AJ '+AJ_BASES[s.aj_basis]+'\n조회 시각 '+self.snapshot['created_at'])
        else:
            title='사내 검토용 출력 미리보기' if value['operation']=='preview' else '선택 기록의 저장 근거'
            self.child_dialog=HtmlDialog(title,value['html'],self);self.child_dialog.finished.connect(self.child_finished);self.child_dialog.open()
        self.status.setText('조회 완료 · 기존 저장값은 변경하지 않았습니다.');self.loaded.emit()

    def child_finished(self,*_):
        if self.child_dialog:self.child_dialog.deleteLater();self.child_dialog=None

    @staticmethod
    def update_choices(combo,values,current):
        combo.blockSignals(True);combo.clear()
        for key,title in values.items():combo.addItem(title,key)
        combo.setCurrentIndex(max(0,combo.findData(current)));combo.blockSignals(False)

    @Slot()
    def finished_job(self):
        self.thread=None;self.worker=None
        if self.closing:super().reject()
        else:self.buttons()

    def open_scope(self):
        if not self.scope_button.isEnabled():return
        d=ScopeDialog(self.snapshot,self.mode,self)
        if d.exec()==QDialog.DialogCode.Accepted:self.begin('preview',sections=d.sections)
        d.deleteLater()

    def show_evidence(self,kind):
        t={'sales':self.sales_table,'freight':self.freight_table,'aj':self.aj_table}[kind]
        selected=t.selected()
        if selected:self.begin('evidence',selected=(kind,selected))

    def show_unknown(self,kind):
        if self.busy or not self.snapshot:return
        d=QDialog(self);d.setWindowTitle(TITLES[kind]+' · 날짜 기준 미확인');l=QVBoxLayout(d)
        l.addWidget(label(d.windowTitle(),'section'));l.addWidget(label('선택 기준 날짜가 없어 기간 포함 여부를 단정하지 않습니다. 날짜를 자동 입력하거나 소계에 포함하지 않습니다.','warning'))
        view=ReportTable(kind);view.display(self.snapshot['unknown'][kind]);l.addWidget(view,1);l.addWidget(button('닫기',d.reject))
        style_dialog(d);fit_dialog(d,1200,760);d.exec();d.deleteLater()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'columns'):self.columns.setDirection(QBoxLayout.Direction.TopToBottom if self.width()<1150 else QBoxLayout.Direction.LeftToRight)

    def reject(self):
        if self.child_dialog:self.child_dialog.reject()
        if self.busy:self.closing=True;self.stop.set();self.status.setText('읽기를 중지한 뒤 닫습니다. 기존 자료는 유지합니다.');return
        super().reject()
