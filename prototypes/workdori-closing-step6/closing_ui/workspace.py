"""N11 common-design view. Filters affect display; no query or write policies."""
from pathlib import Path
from PySide6.QtCore import Qt,QDate,Signal,QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QRadioButton,QButtonGroup
from uni_ui.design import apply_design,label,button,row,date_edit
from .panels import ClosingPanel,literal_total
from .ports import PrintSnapshot,RecordSelection
from .print_scope import PrintScope

RADIO_STYLE='''QRadioButton {spacing:8px;padding:4px 8px;}
QRadioButton::indicator {width:20px;height:20px;border:2px solid #718096;border-radius:12px;background:white;}
QRadioButton::indicator:checked {width:12px;height:12px;border:6px solid #155EEF;border-radius:12px;background:white;}'''


class ClosingWorkspace(QWidget):
    record_requested=Signal(object)

    def __init__(self,ports,parent=None):
        super().__init__(parent);self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        data=ports.snapshot();self.applied_period=tuple(data.period);self.current_carrier='전체';self.dialog=None
        layout=QVBoxLayout(self);layout.setContentsMargins(32,32,32,24);layout.setSpacing(24)
        layout.addWidget(label('마감·정산','title'))
        layout.addWidget(label('마감·정산 UI 단독 검토 · 합성 자료 · 실제 인쇄·정산·마감 처리는 하지 않습니다.','muted'))
        layout.addWidget(label('운송비 마감 · AJ 파레트 마감','section'))
        self.start=date_edit(QDate.fromString(self.applied_period[0],'yyyy.MM.dd'))
        self.end=date_edit(QDate.fromString(self.applied_period[1],'yyyy.MM.dd'))
        self.query=button('조회',enabled=False)
        self.print_button=button('증빙 인쇄',self.open_print_scope)
        self.print_button.setIcon(QIcon(str(Path(__file__).resolve().parent/'assets/printer.svg')));self.print_button.setIconSize(QSize(24,24))
        layout.addWidget(row(label('공통 기간','muted'),self.start,label('~'),self.end,label('기준: 실제 출고일','muted'),self.query,self.print_button,stretch=True))
        self.applied=label('','muted');layout.addWidget(self.applied)
        columns=QWidget();split=QHBoxLayout(columns);split.setContentsMargins(0,0,0,0);split.setSpacing(24)
        self.freight=ClosingPanel('freight',data.freight_rows);self.aj=ClosingPanel('aj',data.aj_rows,data.adjusted_aj)
        split.addWidget(self.freight,1);split.addWidget(self.aj,1);layout.addWidget(columns,1)
        self.carrier_group=QButtonGroup(self);self.carriers={};self.carrier_row=row(label('운송업체','muted'),stretch=True)
        for i,name in enumerate(('전체','제이엘','고쏙')):
            control=QRadioButton(name);control.setFixedSize(112,48);control.setStyleSheet(RADIO_STYLE)
            self.carrier_group.addButton(control,i);self.carriers[name]=control;self.carrier_row.layout().insertWidget(i+1,control)
            control.toggled.connect(lambda checked,n=name:self.filter_freight(n) if checked else None)
        self.freight.content.insertWidget(1,self.carrier_row)
        self.freight.record_clicked.connect(lambda r:self.request_record('freight',r))
        self.aj.record_clicked.connect(lambda r:self.request_record('aj',r))
        self.start.dateChanged.connect(self.update_print_gate);self.end.dateChanged.connect(self.update_print_gate)
        apply_design(self);self.carriers['전체'].setChecked(True)
        quantity=literal_total(self.aj.visible_rows(),1,'판')
        self.aj.total.setText('전표 수량 합계 '+(f'{quantity:,}판' if quantity is not None else '확인 필요')+'\n확인·마감 상태 별도')
        self.aj.empty.setVisible(self.aj.table.rowCount()==0)

    def filter_freight(self,name):
        if name not in self.carriers:raise ValueError('Unknown display carrier')
        view=self.freight.table
        for r in range(view.rowCount()):view.setRowHidden(r,name!='전체' and view.item(r,0).text().split(' ')[0]!=name)
        visible=[r for r in range(view.rowCount()) if not view.isRowHidden(r)]
        if visible and view.currentRow() not in visible:view.setCurrentCell(visible[0],0);view.selectRow(visible[0])
        if not visible:view.clearSelection();view.setCurrentCell(-1,-1)
        self.current_carrier=name;values=self.freight.visible_rows();amount=literal_total(values,2,'원')
        self.freight.total.setText(f'{name} · {len(values)}건\n현재 조회 확정 운임 '+(f'{amount:,}원' if amount is not None else '확인 필요'))
        self.freight.empty.setVisible(not visible);self.update_print_gate()

    def pending_period(self):return (self.start.date().toString('yyyy.MM.dd'),self.end.date().toString('yyyy.MM.dd'))!=self.applied_period

    def update_print_gate(self,*_):
        pending=self.pending_period();self.print_button.setEnabled(not pending)
        self.applied.setText('현재 표시: '+' ~ '.join(self.applied_period)+' · 운송비 '+self.current_carrier+' / AJ 전체'+(' · 변경한 기간은 아직 조회되지 않았습니다.' if pending else ' · 합성 자료'))
        self.print_button.setToolTip('변경한 기간 조회는 이 시제품에 연결되지 않았습니다. 현재 표시 기간으로 되돌려 주세요.' if pending else '현재 화면의 출력 대상·범위 확인 시연입니다. 실제 인쇄는 연결하지 않았습니다.')

    def print_snapshot(self):
        freight=self.freight.visible_rows();aj=self.aj.visible_rows()
        return PrintSnapshot(self.applied_period,self.current_carrier,freight,aj,literal_total(freight,2,'원'),literal_total(aj,1,'판'))

    def open_print_scope(self):
        if self.dialog is not None or self.pending_period():return
        dialog=PrintScope(self,self.print_snapshot());self.dialog=dialog
        def finished(*_):self.dialog=None;dialog.deleteLater()
        dialog.finished.connect(finished);dialog.open()

    def request_record(self,section,index):
        if section not in ('freight','aj'):raise ValueError('Unknown closing UI section')
        if self.dialog is not None:return
        table=self.freight.table if section=='freight' else self.aj.table
        if not 0<=index<table.rowCount() or table.isRowHidden(index):return
        values=tuple(table.item(index,c).text() for c in range(table.columnCount()))
        self.record_requested.emit(RecordSelection(section,index,values))
