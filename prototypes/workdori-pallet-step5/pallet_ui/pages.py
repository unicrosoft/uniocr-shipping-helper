"""AJ list/detail and KPP summary/tables. No derived balances or date policy."""
from datetime import date
from PySide6.QtCore import Signal,Qt,QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QTableWidgetItem,QComboBox,QTabWidget,QHeaderView
from uni_ui.design import label,button,line_edit,multiline_edit,panel,row,table,date_edit,RowDelegate,COLORS

EMPTY='조회된 내용이 없습니다.'
AJ_HEADERS=('전표번호','발송일','발송처 → 도착처','유형 · 수량','검수 상태')


class AJRowDelegate(RowDelegate):
    def colors(self,index,selected=False,hover=False):
        background,foreground,kind=super().colors(index,selected,hover)
        if index.data(Qt.ItemDataRole.UserRole)=='aj-adjusted':
            # Keep the original 40% brush on the item; composite once over the
            # approved white surface so selection/repainting cannot accumulate alpha.
            ink=index.data(Qt.ItemDataRole.BackgroundRole).color();base=QColor(COLORS['surface']);alpha=ink.alpha()
            channels=[(a*alpha+b*(255-alpha)+127)//255 for a,b in zip(ink.getRgb()[:3],base.getRgb()[:3])]
            background=QColor(*channels).name()
        return background,foreground,kind


def populate(view,rows,numeric=()):
    view.setRowCount(len(rows))
    for r,values in enumerate(rows):
        for c,value in enumerate(values):
            item=QTableWidgetItem(value);item.setToolTip(value)
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c in numeric else Qt.AlignmentFlag.AlignLeft))
            view.setItem(r,c,item)


class AJList(QWidget):
    edit_requested=Signal(bool)
    review_requested=Signal()
    demo_requested=Signal(str,str)

    def __init__(self,ports,parent=None):
        super().__init__(parent);self.ports=ports;self.selected=None;self.source=();self.indices=[]
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(24)
        layout.addWidget(label('AJ 파레트 전표','section'))
        self.query=line_edit(placeholder='전표번호 · 발송처 · 도착처 검색');self.query.setAccessibleName('AJ 전표 검색')
        self.start=date_edit(date(2026,11,1));self.end=date_edit(date(2026,11,19))
        for control in (self.start,self.end):control.setToolTip('기존 시제품의 날짜 선택 UI입니다. 기간 조회 정책은 연결하지 않았습니다.')
        self.register=button('전표 등록',lambda:self.edit_requested.emit(True),primary=True,icon_name='plus')
        layout.addWidget(row(self.query,self.start,label('~'),self.end,self.register))
        layout.addWidget(label('전표 기재 → 수량 검수 → 실제 출고 확인 → 전표 마감은 서로 다른 절차입니다.','muted'))
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        self.list_region,left=panel('전표 목록');self.detail_region,right=panel('선택 전표 상세')
        self.table=table(AJ_HEADERS,[],numeric_columns=(3,));self.table.verticalHeader().setDefaultSectionSize(96)
        previous=self.table.itemDelegate();self.table.setItemDelegate(AJRowDelegate(self.table));previous.deleteLater()
        header=self.table.horizontalHeader()
        for col,width in ((0,176),(1,144),(3,208),(4,184)):
            header.setSectionResizeMode(col,QHeaderView.ResizeMode.Interactive);self.table.setColumnWidth(col,width)
        header.setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        self.empty=label(EMPTY,'muted');self.empty.hide();left.addWidget(self.table,1);left.addWidget(self.empty)
        self.detail=multiline_edit(read_only=True);self.detail.setMinimumSize(0,0);right.addWidget(self.detail,1)
        self.edit=button('전표 수정',lambda:self.edit_requested.emit(False),icon_name='pencil')
        self.review=button('검수 시연',self.review_requested.emit,icon_name='clipboard-check')
        self.history=button('변경 이력',lambda:self.demo_requested.emit('전표 변경 이력','합성 수량 수정: 10판 → 12판\n실제 출고 수량·마감은 자동 변경하지 않습니다.'),icon_name='history')
        right.addWidget(row(self.edit,self.review));right.addWidget(self.history)
        columns.addWidget(self.list_region,13);columns.addWidget(self.detail_region,7);layout.addWidget(body,1)
        self.table.currentCellChanged.connect(self.select)
        self.query.textChanged.connect(self.filter);self.reload()

    def reload(self,preferred=None):
        self.source=self.ports.aj_rows();self.filter(preferred=preferred)

    def filter(self,*_,preferred=None):
        if preferred is None:preferred=self.selected
        query=self.query.text().strip();self.indices=[i for i,r in enumerate(self.source) if query in ' '.join(r)]
        display=[(a[0],a[1],a[2]+'\n→ '+a[3],a[4]+' · '+a[5]+'판',a[6]) for a in (self.source[i] for i in self.indices)]
        adjusted=self.ports.adjusted_rows()
        with QSignalBlocker(self.table):
            self.table.setCurrentCell(-1,-1);populate(self.table,display,(3,))
            for rowindex,sourceindex in enumerate(self.indices):
                if sourceindex in adjusted:
                    for c in range(self.table.columnCount()):
                        item=self.table.item(rowindex,c);item.setBackground(QColor(244,151,67,102));item.setData(Qt.ItemDataRole.UserRole,'aj-adjusted')
        self.selected=None;self.empty.setVisible(not display)
        if display:
            rowindex=self.indices.index(preferred) if preferred in self.indices else 0
            self.table.setCurrentCell(rowindex,0);self.table.selectRow(rowindex)
        else:self.render_detail()

    def select(self,rowindex,*_):
        self.selected=self.indices[rowindex] if 0<=rowindex<len(self.indices) else None;self.render_detail()

    def render_detail(self):
        valid=self.selected is not None
        for control in (self.edit,self.review,self.history):control.setEnabled(valid)
        self.detail.setPlainText(self.ports.detail_text(self.selected) if valid else EMPTY)


class KPPPage(QWidget):
    demo_requested=Signal(str,str)

    def __init__(self,ports,parent=None):
        super().__init__(parent)
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(24)
        layout.addWidget(label('KPP · 어디에 몇 장 있는지 확인','section'))
        self.customer=QComboBox();self.customer.addItem('합성 거래처 A · 전체 장소');self.customer.setMinimumHeight(48)
        self.day=date_edit(date(2026,11,19));self.day.setToolTip('기존 시제품 날짜 선택입니다. 실제 잔량 계산과 DB 저장은 하지 않습니다.')
        self.record=button('기록 입력 시연',lambda:self.demo_requested.emit('KPP 기록 입력','출고·회수·수량 조정의 입력 위치입니다. 실제 잔량 계산·DB 저장은 하지 않습니다.'))
        layout.addWidget(row(label('거래처','muted'),self.customer,self.day,self.record,stretch=True))
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        self.summary_region=QWidget();left=QVBoxLayout(self.summary_region);left.setContentsMargins(0,0,0,0);left.setSpacing(16)
        self.summary_region.setFixedWidth(360);left.addWidget(label('합계 · 장소별 잔량','section'));self.summary_values=[]
        for heading,value,note in ports.kpp_summary():
            card,content=panel(heading);number=label(value,'title');self.summary_values.append(number)
            content.addWidget(number);content.addWidget(label(note,'muted'));left.addWidget(card)
        left.addStretch()
        self.detail_region=QWidget();right=QVBoxLayout(self.detail_region);right.setContentsMargins(0,0,0,0);right.setSpacing(16)
        right.addWidget(label('상세 목록','section'));self.tabs=QTabWidget();self.tables=[]
        for heading,headers,values in ports.kpp_tables():
            view=table(headers,values,numeric_columns=(2,));self.tables.append(view);self.tabs.addTab(view,heading)
        right.addWidget(self.tabs,1);columns.addWidget(self.summary_region);columns.addWidget(self.detail_region,1);layout.addWidget(body,1)
        layout.addWidget(label('표시용 고정 예시입니다. 출고·회수·조정은 서로 구분하며 자동 잔량 계산은 연결하지 않았습니다.','muted'))
