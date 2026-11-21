"""Read-only closing inquiry and internal preview, using existing offline records."""
import _uni_ui_library
from threading import Event
from PySide6.QtCore import QObject,QThread,Signal,Slot,Qt,QDate
from PySide6.QtGui import QColor,QPalette,QTextOption,QPen
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QWidget,QComboBox,QDateEdit,
    QPushButton,QSplitter,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,
    QTextBrowser,QStackedWidget,QScrollArea,QStyledItemDelegate,QStyle,QStyleOptionViewItem)
from uni_ui.widgets import plain_label,button,combo,inherit_workspace_palette
from ui_layout import FlowLayout
from jl_dispatch import COMPANIES
from shipping_store import ShippingError
from closing_data import ReportSpec,REPORTS,BASES,opened,collect,details,check_stop,Cancelled,total
from closing_preview import cells,detail_body,document


class ReadJob(QObject):
    result=Signal(object)
    finished=Signal()

    def __init__(self,path,operation,spec,stop,*,row=None):
        super().__init__();self.path=path;self.operation=operation;self.spec=spec;self.stop=stop;self.row=row

    @Slot()
    def run(self):
        try:
            with opened(self.path,self.stop) as reader:
                if self.operation=='detail':
                    data=details(reader,self.row,self.spec,self.stop)
                    value={'row':self.row,'detail':data,'html':detail_body(self.row,data,self.spec)}
                else:
                    snapshot=collect(reader,self.spec,self.stop)
                    value={'snapshot':snapshot}
                    if self.operation=='preview':
                        evidence={}
                        if self.spec.kind=='pallet':
                            for row in snapshot['rows']:
                                check_stop(self.stop);evidence[row['id']]=details(reader,row,self.spec,self.stop)
                        value['html']=document(snapshot,evidence)
                check_stop(self.stop)
            self.result.emit({'ok':True,'operation':self.operation,**value})
        except Cancelled:self.result.emit({'ok':False,'cancelled':True,'operation':self.operation})
        except Exception as exc:
            self.result.emit({'ok':False,'operation':self.operation,'message':str(exc) if isinstance(exc,ShippingError) else '출력 자료를 확인하지 못했습니다. 기존 자료와 화면은 유지합니다. 다시 조회해 주세요.'})
        finally:self.finished.emit()


class StatusDelegate(QStyledItemDelegate):
    """Keep proof yellow/completion gray visible under a blue selection edge."""
    def paint(self,painter,option,index):
        colored=index.data(Qt.ItemDataRole.BackgroundRole)
        selected=bool(option.state & QStyle.StateFlag.State_Selected)
        if selected and colored:
            option=QStyleOptionViewItem(option)
            option.palette.setBrush(QPalette.ColorRole.Highlight,colored)
            foreground=index.data(Qt.ItemDataRole.ForegroundRole)
            if foreground:option.palette.setBrush(QPalette.ColorRole.HighlightedText,foreground)
        super().paint(painter,option,index)
        if selected:
            painter.save();painter.setPen(QPen(QColor('#699BF7'),2))
            painter.drawLine(option.rect.topLeft(),option.rect.topRight())
            painter.drawLine(option.rect.bottomLeft(),option.rect.bottomRight());painter.restore()


class ClosingDialog(QDialog):
    loaded=Signal()

    def __init__(self,store,parent=None,*,day=None):
        super().__init__(parent)
        inherit_workspace_palette(self,parent)
        self.setWindowTitle('마감 자료 조회·출력 미리보기 · 사내 검토용')
        self.setMinimumSize(600,420)
        area=self.screen().availableGeometry();self.resize(min(1280,area.width()-32),min(900,area.height()-48))
        self.company_labels=store.company_choices();self.path=store.path;self.snapshot=None;self.thread=None;self.worker=None;self.stop=None
        self.closing=False;self.page=0;self.page_size=100;self.selected=None;self.pending_detail=False;self._rendering=False;self.failed=False
        outer=QVBoxLayout(self)
        body=QWidget();body.setObjectName('ownedDialogForm');layout=QVBoxLayout(body)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(plain_label('마감 자료 출력',font=self.font()))
        layout.addWidget(plain_label('사내 검토용 · 회사 제출 양식·용지 크기·결재란은 아직 정하지 않았습니다.'))
        tabs=FlowLayout();self.report_buttons={}
        for kind,title in REPORTS.items():
            b=button(title,lambda checked=False,k=kind:self.choose(k));b.setCheckable(True);self.report_buttons[kind]=b;tabs.addWidget(b)
        layout.addLayout(tabs);self.kind='pallet';self.report_buttons['pallet'].setChecked(True)
        controls=FlowLayout();self.basis=combo({'loading':BASES['loading'],'unloading':BASES['unloading']},'loading')
        self.company=combo({'all':'전체 회사',**self.company_labels},'all')
        self.start=QDateEdit();self.end=QDateEdit()
        selected=day if day is not None else QDate.currentDate()
        self.start.setDate(QDate(selected.year(),selected.month(),1));self.end.setDate(QDate(selected.year(),selected.month(),selected.daysInMonth()))
        for widget,name in ((self.start,'조회 시작일'),(self.end,'조회 종료일')):
            widget.setCalendarPopup(True);widget.setDisplayFormat('yyyy.MM.dd');widget.setAccessibleName(name)
            widget.setMinimumWidth(125)
        self.basis.setAccessibleName('출력 기간 기준');self.company.setAccessibleName('출력 출고 회사')
        for label,w in (('기간 기준',self.basis),('시작',self.start),('종료',self.end),('출고 회사',self.company)):
            controls.addWidget(plain_label(label));controls.addWidget(w)
        self.query=button('조회',self.reload);controls.addWidget(self.query);layout.addLayout(controls)
        self.scope=plain_label();layout.addWidget(self.scope)
        self.pages=QStackedWidget();layout.addWidget(self.pages,1)
        listing=QWidget();listing_layout=QVBoxLayout(listing);listing_layout.setContentsMargins(0,0,0,0)
        pager=FlowLayout();self.caption=plain_label();self.previous=button('이전 100건',lambda:self.turn(-1));self.next=button('다음 100건',lambda:self.turn(1))
        for w in (self.caption,self.previous,self.next):pager.addWidget(w)
        listing_layout.addLayout(pager)
        self.split=QSplitter();self.split.setChildrenCollapsible(False)
        self.table=QTableWidget(0,5);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setItemDelegate(StatusDelegate(self.table))
        self.table.setWordWrap(True);self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(80)
        self.table.setAccessibleName('마감 자료 조회 목록 · 출고별 한 행')
        self.detail=QTextBrowser();self.detail.setAccessibleName('선택 출고의 저장값·OCR 후보·확인 근거')
        self.detail.setOpenExternalLinks(False);self.detail.setOpenLinks(False)
        self.split.addWidget(self.table);self.split.addWidget(self.detail);self.split.setSizes([820,400]);listing_layout.addWidget(self.split,1)
        self.pages.addWidget(listing)
        self.preview=QTextBrowser();self.preview.setAccessibleName('조회 전체 출력 미리보기 · 실제 인쇄·저장 없음')
        self.preview.setOpenLinks(False);self.preview.setOpenExternalLinks(False);self.pages.addWidget(self.preview)
        for browser in (self.detail,self.preview):browser.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.sum_label=plain_label();layout.addWidget(self.sum_label)
        self.note=plain_label('저장값 / OCR 후보 / 확인 필요를 구분합니다. 수량·운임·실제 정산 상태를 추측하지 않습니다.');layout.addWidget(self.note)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(body);outer.addWidget(scroll,1)
        self.status=plain_label();self.status.setAccessibleName('마감 자료 작업 결과');outer.addWidget(self.status)
        self.footer=QWidget();footer=FlowLayout(self.footer)
        self.back=button('목록으로 돌아가기',self.show_list)
        self.preview_button=button('조회 전체 출력 미리보기',self.show_preview)
        self.print_button=QPushButton('인쇄 · 이번 단계 미연결');self.print_button.setEnabled(False)
        self.save_button=QPushButton('파일 저장 · 이번 단계 미연결');self.save_button.setEnabled(False)
        self.close_button=button('닫기',self.reject)
        for w in (self.back,self.preview_button,self.print_button,self.save_button,self.close_button):footer.addWidget(w)
        outer.addWidget(self.footer)
        self.basis.currentIndexChanged.connect(self.conditions_changed);self.company.currentIndexChanged.connect(self.conditions_changed)
        self.start.dateChanged.connect(self.conditions_changed);self.end.dateChanged.connect(self.conditions_changed)
        self.table.itemSelectionChanged.connect(self.select_row)
        from auxiliary_design import common_owner,closing
        if common_owner(parent)is not None:closing(self)
        self.reflow();self.buttons()

    @property
    def busy(self):return self.thread is not None

    def specification(self):
        return ReportSpec(self.kind,self.basis.currentData(),self.start.date().toString('yyyy-MM-dd'),self.end.date().toString('yyyy-MM-dd'),self.company.currentData())

    def conditions_changed(self,*_):
        if self._rendering:return
        self.status.setText('조회 조건이 바뀌었습니다. 조회를 눌러 적용해 주세요. 기존 자료는 변경하지 않습니다.')
        self.buttons()

    def choose(self,kind):
        if self.busy:return
        self.kind=kind
        for k,b in self.report_buttons.items():b.setChecked(k==kind)
        self.basis.blockSignals(True);basis=self.basis.currentData();self.basis.clear()
        for k,v in BASES.items():
            if kind!='pallet' or k!='confirmed':self.basis.addItem(v,k)
        self.basis.setCurrentIndex(max(0,self.basis.findData(basis)));self.basis.blockSignals(False)
        self.reload()

    def reload(self):self.begin('query')
    def show_preview(self):self.begin('preview')
    def show_list(self):self.pages.setCurrentIndex(0);self.buttons()

    def begin(self,operation,*,row=None):
        if self.busy or self.closing:return
        spec=self.snapshot['spec'] if operation=='detail' else self.specification()
        try:spec.inquiry(self.company_labels)
        except ShippingError as exc:self.failed=True;self.status.setText(str(exc));self.buttons();return
        self.stop=Event();self.thread=QThread(self)
        self.worker=ReadJob(self.path,operation,spec,self.stop,row=row)
        self.worker.moveToThread(self.thread);self.thread.started.connect(self.worker.run)
        self.worker.result.connect(self.receive_result)
        self.worker.finished.connect(self.thread.quit);self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.job_finished);self.thread.finished.connect(self.thread.deleteLater)
        self.status.setText('저장된 자료를 읽는 중… 원문·완료 상태는 변경하지 않습니다.')
        self.buttons();self.thread.start()

    @Slot(object)
    def receive_result(self,value):
        if self.closing:return
        if not value['ok']:
            self.failed=True
            self.status.setText('조회를 중지했습니다. 기존 화면은 유지합니다.' if value.get('cancelled') else value['message'])
            if value.get('operation')=='detail':self.detail.setPlainText(self.status.text())
            return
        self.failed=False
        operation=value['operation']
        if operation=='detail':
            self.detail.setHtml(value['html'])
        else:
            prior=self.selected;self.snapshot=value['snapshot'];self.selected=prior
            self.page=0;self.render()
            if operation=='preview':
                self.preview.setHtml(value['html']);self.pages.setCurrentIndex(1);self.pending_detail=False
            else:self.pages.setCurrentIndex(0);self.pending_detail=True
        self.status.setText('조회 완료 · 저장값은 변경하지 않았습니다. 미리보기는 조회 시점의 전체 대상입니다.')
        self.loaded.emit()

    @Slot()
    def job_finished(self):
        self.thread=None;self.worker=None
        if self.closing:super().reject();return
        self.buttons()
        if self.pending_detail:
            self.pending_detail=False;self.select_row()

    def buttons(self):
        busy=self.busy
        for w in (self.basis,self.company,self.start,self.end,self.query,self.table,*self.report_buttons.values()):w.setEnabled(not busy)
        valid=bool(not self.failed and self.snapshot and self.snapshot['spec']==self.specification())
        self.preview_button.setEnabled(not busy and valid and bool(self.snapshot['rows']))
        self.back.setVisible(self.pages.currentIndex()==1)
        count=len(self.snapshot['rows']) if self.snapshot else 0
        self.previous.setEnabled(not busy and self.page>0);self.next.setEnabled(not busy and (self.page+1)*self.page_size<count)
        self.close_button.setText('조회 중지 후 닫기' if busy else '닫기')

    def render(self):
        self._rendering=True;self.table.blockSignals(True)
        spec=self.snapshot['spec'];rows=self.snapshot['rows']
        labels=['출고·회사·상태','상하차 예정일','출고 구분','첨부·내용 확인','전표 마감'] if spec.kind=='pallet' else ['출고·회사·상태','상하차 예정일','확정 운임','결제 조건','배차 접수']
        self.table.setHorizontalHeaderLabels(labels)
        first=self.page*self.page_size;page=rows[first:first+self.page_size];self.table.setRowCount(len(page))
        selected_index=0
        dark=self.palette().color(QPalette.ColorRole.Window).lightness()<128
        for index,row in enumerate(page):
            if row['id']==self.selected:selected_index=index
            for column,value in enumerate(cells(row,spec)):
                cell=QTableWidgetItem(value);cell.setData(Qt.ItemDataRole.UserRole,row['id'])
                warnings=row['proof_status'].get('reasons',[]) if spec.kind=='pallet' else row['warnings']
                if warnings:cell.setToolTip('\n'.join(warnings))
                if spec.kind=='pallet' and row['proof_status'].get('warning'):
                    cell.setBackground(QColor('#61451b' if dark else '#FFF3C4'));cell.setForeground(QColor('#fff4ce' if dark else '#503b13'))
                elif row['complete']:
                    cell.setBackground(QColor('#343b46' if dark else '#eeeeee'));cell.setForeground(QColor('#d9dfe8' if dark else '#555555'))
                if spec.kind!='pallet' and column==2:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
                    if row['warnings']:cell.setText(value+'\n확인 필요')
                self.table.setItem(index,column,cell)
        self.table.resizeRowsToContents()
        if page:self.table.selectRow(selected_index);self.selected=page[selected_index]['id']
        else:self.selected=None;self.detail.setPlainText('이 조건의 출고가 없습니다. 날짜 미확인 건은 임의 날짜로 포함하지 않습니다.')
        self.caption.setText(f'{first+1 if rows else 0}~{min(first+self.page_size,len(rows))} / {len(rows)}건')
        self.sum_label.setText(total(self.snapshot))
        self.scope.setText('적용된 조회: '+REPORTS[spec.kind]+'\n'+BASES[spec.basis]+' '+spec.start+' ~ '+spec.end+' · '+self.company_labels.get(spec.company,'전체 회사')+' · 조회 '+self.snapshot['created_at']+'\n기존 전체 출고와 같이 휴지통 제외·완료/취소 표시. 날짜 미확인은 추측하지 않습니다.')
        self.table.blockSignals(False);self._rendering=False;self.buttons()

    def turn(self,delta):
        if self.busy or not self.snapshot:return
        self.page=max(0,min(self.page+delta,max(0,(len(self.snapshot['rows'])-1)//self.page_size)))
        self.selected=None;self.render();self.select_row()

    def select_row(self):
        if self.busy or self._rendering or not self.snapshot:return
        index=self.table.currentRow()
        if index<0:return
        rows=self.snapshot['rows'];position=self.page*self.page_size+index
        if position>=len(rows):return
        row=rows[position];self.selected=row['id']
        self.detail.setPlainText('선택한 출고의 근거를 읽는 중…')
        self.begin('detail',row=row)

    def reflow(self):
        self.split.setOrientation(Qt.Orientation.Vertical if self.width()<950 else Qt.Orientation.Horizontal)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.reflow();self.table.resizeRowsToContents()

    def reject(self):
        if self.busy:
            self.closing=True;self.stop.set();self.status.setText('조회 작업을 중지한 뒤 닫습니다. 기존 자료는 유지합니다.');return
        super().reject()
