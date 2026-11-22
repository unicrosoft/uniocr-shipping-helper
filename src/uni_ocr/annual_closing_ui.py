"""Owned annual view, existing read rules and explicit independent user actions."""
from threading import Event
from math import ceil
from PySide6.QtCore import Qt,QDate,QObject,QThread,Signal,Slot
from PySide6.QtWidgets import QDialog,QWidget,QVBoxLayout,QBoxLayout,QSpinBox,QTableWidgetItem,QHeaderView
import _uni_ui_library
from uni_ui.design import label,button,module_button,table,scroll,STATUS_ROLE
from shipping_design import style_dialog
from catalog_ui import fit_dialog
from shipping_store import ShippingError
from closing_data import Cancelled,check_stop,opened
from monthly_closing_data import ReportReader
from monthly_closing_ui import flow,choice,ReportTable,HtmlDialog
from monthly_closing_preview import evidence_document
from annual_closing_data import Spec,KINDS,BASES,read,fresh,evidence
from annual_closing_preview import display,caption,document


class ReadJob(QObject):
    result=Signal(object)
    finished=Signal()

    def __init__(self,path,spec,stop,operation,snapshot=None,selected=None):
        super().__init__();self.path=path;self.spec=spec;self.stop=stop;self.operation=operation;self.snapshot=snapshot;self.selected=selected

    @Slot()
    def run(self):
        try:
            if self.operation=='query':value=dict(snapshot=read(self.path,self.spec,self.stop))
            else:
                with opened(self.path,self.stop,reader_type=ReportReader) as r:
                    if self.operation=='evidence':value=dict(html=evidence_document(self.spec.kind,evidence(r,self.snapshot,self.selected,self.stop)))
                    else:
                        fresh(r,self.snapshot,self.stop)
                        if self.operation=='preview':value=dict(html=document(self.snapshot,self.stop))
                        elif self.selected is None:value=dict(rows=self.snapshot['unknown'],title='날짜 미확인 · 연도 포함 여부 확인 필요')
                        else:
                            group,month=self.selected
                            g=next(g for g in self.snapshot['groups'] if g['key']==group)
                            if type(month)is not int or not 1<=month<=12:raise ShippingError('조회할 월을 다시 선택해 주세요.')
                            value=dict(rows=g['months'][month-1]['rows'],title=str(month)+'월 · 당시 값·저장 원기록')
            check_stop(self.stop);self.result.emit(dict(ok=True,operation=self.operation,**value))
        except Cancelled:self.result.emit(dict(ok=False,cancelled=True,operation=self.operation))
        except Exception as exc:self.result.emit(dict(ok=False,operation=self.operation,message=str(exc) if isinstance(exc,ShippingError) else '연간 자료를 읽지 못했습니다. 기존 자료와 입력은 유지합니다. 다시 조회해 주세요.'))
        finally:self.finished.emit()


class RecordsDialog(QDialog):
    source_requested=Signal(object)

    def __init__(self,rows,kind,title,parent=None):
        super().__init__(parent);self.setWindowTitle(title);l=QVBoxLayout(self)
        l.addWidget(label(title,'section'));l.addWidget(label('당시 값·기재/검수/실제 수량과 제외 사유를 확인합니다. 날짜가 없으면 연도 포함 여부를 추정하지 않습니다.','warning'))
        self.records=ReportTable(kind);l.addWidget(self.records,1)
        self.evidence=button('선택 원기록의 저장 근거',self.ask_source);self.close_button=button('닫기',self.reject)
        l.addWidget(flow(self.evidence,self.close_button));self.records.selection_changed.connect(self.gate);style_dialog(self);fit_dialog(self,1500,900)
        self.records.display(rows);self.fit_rows();self.gate()
        self.records.previous.clicked.connect(self.fit_rows);self.records.next.clicked.connect(self.fit_rows)

    def fit_rows(self):
        # The shared painter reserves 8px above/below. Measure after the common
        # font is applied; Qt's generic size hint does not reserve that area.
        view=self.records.table;view.resizeRowsToContents();height=ceil(view.fontMetrics().height())
        for i in range(view.rowCount()):
            lines=max(view.item(i,c).text().count('\n')+1 for c in range(view.columnCount()))
            minimum=max(view.rowHeight(i)+16,height*lines+16)
            view.setRowHeight(i,((minimum+3)//4)*4)

    def gate(self):self.evidence.setEnabled(self.records.selected() is not None)

    def ask_source(self):
        r=self.records.selected()
        if r:self.source_requested.emit(r)


class AnnualClosingDialog(QDialog):
    loaded=Signal()

    def __init__(self,store,parent=None,*,day=None):
        super().__init__(parent);self.path=store.path;self.snapshot=None;self.thread=None;self.worker=None;self.stop=None;self.closing=False;self.failed=False;self.kind='sales'
        self.child_dialog=None;self.evidence_dialog=None;self.evidence_owner=None;self.setWindowTitle('연간 마감 · 사내 검토용');self.setMinimumSize(600,420)
        outer=QVBoxLayout(self);content=QWidget();l=QVBoxLayout(content);l.setContentsMargins(0,0,0,0);l.setSpacing(16)
        l.addWidget(label('연간 마감','title'));l.addWidget(label('선택 연도 1~12월 · 판매/확정 운임/AJ 개별 집계 · 사내 검토용 · 회사 양식 미확정','muted'))
        self.tabs={k:module_button(v,lambda checked=False,key=k:self.switch(key),checked=k==self.kind) for k,v in KINDS.items()};l.addWidget(flow(*self.tabs.values()))
        self.year=QSpinBox();self.year.setRange(1,9999);self.year.setValue((day or QDate.currentDate()).year());self.year.setMinimumHeight(48);self.year.setMinimumWidth(140)
        self.company=choice({'all':'전체 회사',**store.company_choices()});self.company.setMinimumWidth(224)
        self.basis=choice(BASES['sales']);self.basis.setMinimumWidth(224);self.query=button('조회',self.reload,primary=True,icon_name='search')
        l.addWidget(flow(label('조회 연도'),self.year,label('우리 업체'),self.company,label('날짜 기준'),self.basis,self.query))
        self.applied=label('아직 조회하지 않았습니다.','info');l.addWidget(self.applied)
        split=QWidget();self.columns=QBoxLayout(QBoxLayout.Direction.LeftToRight,split);self.columns.setContentsMargins(0,0,0,0);self.columns.setSpacing(24)
        left=QWidget();ll=QVBoxLayout(left);ll.setContentsMargins(0,0,0,0);ll.setSpacing(16)
        ll.addWidget(label('집계 그룹 · 서로 합치지 않습니다','section'))
        self.groups=table(['우리 업체','거래처·세금 / 운송업체 / 유형·방향','연간 소계'],[],numeric_columns=(2,));self.groups.setMinimumHeight(220)
        self.groups.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive);self.groups.horizontalHeader().setStretchLastSection(True)
        for i,w in enumerate((144,280,176)):self.groups.setColumnWidth(i,w)
        ll.addWidget(self.groups,1);self.rule=label('','warning');ll.addWidget(self.rule)
        right=QWidget();rl=QVBoxLayout(right);rl.setContentsMargins(0,0,0,0);rl.setSpacing(16)
        self.group_caption=label('집계 그룹을 선택해 주세요.','section');rl.addWidget(self.group_caption)
        self.months=table(['월','출처 건수','품목·자료 행','집계값','합계 제외 행'],[],numeric_columns=(1,2,3,4));self.months.setMinimumHeight(350);self.months.verticalHeader().setDefaultSectionSize(44)
        self.months.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive);self.months.horizontalHeader().setStretchLastSection(True)
        for i,w in enumerate((80,140,160,240,160)):self.months.setColumnWidth(i,w)
        rl.addWidget(self.months,1);self.total=label('','section');rl.addWidget(self.total)
        self.columns.addWidget(left,1);self.columns.addWidget(right,2);l.addWidget(split,1)
        self.note=label('','muted');l.addWidget(self.note)
        self.scroll=scroll(content);outer.addWidget(self.scroll,1)
        self.status=label('원문·당시 값·완료 이력은 변경하지 않습니다.','muted');outer.addWidget(self.status)
        self.detail=button('선택 월의 원기록 보기',self.open_detail);self.unknown=button('날짜 미확인 기록 보기',self.open_unknown)
        self.preview=button('조회 전체 미리보기',lambda:self.begin('preview'));self.close_button=button('닫기',self.reject)
        outer.addWidget(flow(self.detail,self.unknown,self.preview,self.close_button))
        self.year.valueChanged.connect(self.pending);self.company.currentIndexChanged.connect(self.pending);self.basis.currentIndexChanged.connect(self.pending)
        self.groups.currentCellChanged.connect(self.select_group);self.months.currentCellChanged.connect(self.buttons)
        style_dialog(self);fit_dialog(self,1920,1080);self.buttons()

    @property
    def busy(self):return self.thread is not None

    def spec(self):return Spec(self.year.value(),self.company.currentData(),self.kind,self.basis.currentData())

    def pending(self,*_):
        if self.snapshot and self.snapshot['spec']!=self.spec():self.status.setText('조회 조건 변경 · 조회를 눌러 월별 집계와 원기록·미리보기에 반영해 주세요.')
        self.buttons()

    def switch(self,kind):
        self.kind=kind
        for k,b in self.tabs.items():b.setChecked(k==kind)
        self.basis.blockSignals(True);self.basis.clear()
        for k,v in BASES[kind].items():self.basis.addItem(v,k)
        self.basis.blockSignals(False);self.pending()

    def buttons(self,*_):
        valid=bool(self.snapshot and not self.failed and self.snapshot['spec']==self.spec() and not self.busy)
        for w in (self.year,self.company,self.basis,self.query,self.groups,self.months,*self.tabs.values()):w.setEnabled(not self.busy)
        self.detail.setEnabled(valid and self.groups.currentRow()>=0 and self.months.currentRow()>=0)
        self.preview.setEnabled(valid);self.unknown.setEnabled(valid and bool(self.snapshot['unknown']))
        self.close_button.setText('조회 중지 후 닫기' if self.busy else '닫기')
        if isinstance(self.child_dialog,RecordsDialog):self.child_dialog.evidence.setEnabled(valid and self.child_dialog.records.selected() is not None)

    def reload(self):self.begin('query')

    def begin(self,operation,selected=None):
        if self.busy or self.closing:return
        if operation!='query' and (not self.snapshot or self.failed or self.snapshot['spec']!=self.spec()):return
        try:self.spec().validate()
        except ShippingError as exc:self.failed=True;self.status.setText(str(exc));self.buttons();return
        self.evidence_owner=self.child_dialog if operation=='evidence' else None
        self.stop=Event();self.thread=QThread(self);self.worker=ReadJob(self.path,self.spec(),self.stop,operation,self.snapshot,selected)
        self.worker.moveToThread(self.thread);self.thread.started.connect(self.worker.run);self.worker.result.connect(self.receive)
        self.worker.finished.connect(self.thread.quit);self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.finished_job);self.thread.finished.connect(self.thread.deleteLater)
        self.status.setText('연간 자료를 읽는 중… 기존 값·원문·완료 이력은 유지합니다.');self.buttons();self.thread.start()

    @Slot(object)
    def receive(self,v):
        if self.closing:return
        if v['operation']=='evidence' and self.evidence_owner is not self.child_dialog:
            self.status.setText('원기록 창을 닫았습니다. 기존 연간 자료는 유지합니다.');return
        if not v['ok']:self.failed=True;self.status.setText('조회를 중지했습니다. 기존 자료는 유지합니다.' if v.get('cancelled') else v['message']);return
        self.failed=False
        if v['operation']=='query':
            old=self.snapshot;oldkey=self.group_key();oldmonth=self.months.currentRow();self.snapshot=v['snapshot'];same=old and old['spec']==self.snapshot['spec']
            self.company.blockSignals(True);self.company.clear()
            for k,t in {'all':'전체 회사',**self.snapshot['companies']}.items():self.company.addItem(t,k)
            self.company.setCurrentIndex(max(0,self.company.findData(self.snapshot['spec'].company)));self.company.blockSignals(False)
            view=self.groups;view.blockSignals(True);view.setRowCount(len(self.snapshot['groups']))
            for i,g in enumerate(self.snapshot['groups']):
                for c,t in enumerate((' / '.join(g['companies']),' / '.join(g['labels']),display(g['amount'],self.kind))):
                    item=QTableWidgetItem(t);item.setToolTip(t);item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c==2 else Qt.AlignmentFlag.AlignLeft));view.setItem(i,c,item)
            view.resizeRowsToContents();view.clearSelection();view.setCurrentCell(-1,-1);view.blockSignals(False);self.months.setRowCount(0)
            self.group_caption.setText('집계 그룹을 선택해 주세요.');self.total.setText('')
            target=next((i for i,g in enumerate(self.snapshot['groups']) if same and g['key']==oldkey),0 if self.snapshot['groups'] else -1)
            if target>=0:view.selectRow(target)
            if same and oldmonth>=0:self.months.selectRow(oldmonth)
            self.applied.setText('적용 '+caption(self.snapshot)+'\n조회 시각 '+self.snapshot['created_at'])
            self.note.setText(f'날짜 미확인 별도 {len(self.snapshot["unknown"])}행 · 연도 포함 여부 미확정 / 자료 없음과 명시적0은 구분 / 집계는 정산 확정이 아닙니다.')
            self.rule.setText({'sales':'확정 판매의 당시 최종금액·수기값 보존. 업체/거래처/세금별 분리. 사본·취소 제외.','freight':'저장 확정 운임만 집계. 원출고 취소와 운임 취소를 구분. 청구·지급·정산액이 아닙니다.','aj':'유효한 실제 확인량만 유형·방향별 집계. 기재/검수/OCR후보를 대체값으로 쓰지 않으며 잔량 계산이 아닙니다.'}[self.kind])
        elif v['operation']=='records':
            d=RecordsDialog(v['rows'],self.snapshot['spec'].kind,v['title'],self);self.child_dialog=d
            d.records.selection_changed.connect(self.buttons)
            d.source_requested.connect(lambda row:self.begin('evidence',row));d.finished.connect(lambda *_:self.child_finished(d));d.open()
        else:
            parent=self.child_dialog or self;d=HtmlDialog('연간 사내 검토 미리보기' if v['operation']=='preview' else '선택 원기록의 저장 근거',v['html'],parent)
            if v['operation']=='preview':self.child_dialog=d;d.finished.connect(lambda *_:self.child_finished(d))
            else:self.evidence_dialog=d;d.finished.connect(lambda *_:self.evidence_finished(d))
            d.open()
        self.status.setText('조회 완료 · 기존 저장값은 변경하지 않았습니다.');self.loaded.emit()

    def group_key(self):
        i=self.groups.currentRow()
        return self.snapshot['groups'][i]['key'] if self.snapshot and 0<=i<len(self.snapshot['groups']) else None

    def select_group(self,*_):
        i=self.groups.currentRow()
        if not self.snapshot or i<0:return
        g=self.snapshot['groups'][i];self.group_caption.setText(' / '.join(g['companies'])+' / '+' / '.join(g['labels']))
        self.months.blockSignals(True);self.months.setRowCount(12)
        for i,m in enumerate(g['months']):
            for c,t in enumerate((str(m['month'])+'월',m['sources'],m['lines'],display(m['amount'],self.snapshot['spec'].kind),m['excluded'])):
                item=QTableWidgetItem(str(t));item.setToolTip(str(t));item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c else Qt.AlignmentFlag.AlignLeft))
                if m['excluded']:item.setData(STATUS_ROLE,'warning')
                self.months.setItem(i,c,item)
        self.months.clearSelection();self.months.setCurrentCell(-1,-1);self.months.blockSignals(False)
        self.total.setText('이 그룹의 연간 소계  '+display(g['amount'],self.snapshot['spec'].kind));self.buttons()

    def open_detail(self):
        if self.detail.isEnabled():self.begin('records',(self.group_key(),self.months.currentRow()+1))

    def open_unknown(self):
        if self.unknown.isEnabled():self.begin('records')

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
