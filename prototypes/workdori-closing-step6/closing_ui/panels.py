"""Read-only tables and the existing literal-value display totals."""
import re
from PySide6.QtCore import Qt,Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget,QVBoxLayout
from uni_ui.design import label,panel,row,table,button,RowDelegate,COLORS

FREIGHT_HEADERS=('운송사','배송 건','확정 운임')
AJ_HEADERS=('연결 출고','수량','확인 상태')


def literal_total(rows,column,unit):
    """Same display calculation as the approved prototype; unknown stays unknown."""
    values=[row[column] for row in rows]
    if not all(re.fullmatch(r'[0-9,]+'+re.escape(unit),value) for value in values):return None
    try:return sum(int(value[:-len(unit)].replace(',','')) for value in values)
    except ValueError:return None


class AJDelegate(RowDelegate):
    def colors(self,index,selected=False,hover=False):
        background,foreground,kind=super().colors(index,selected,hover)
        if index.data(Qt.ItemDataRole.UserRole)=='aj-adjusted':
            color=index.data(Qt.ItemDataRole.BackgroundRole).color();base=QColor(COLORS['surface']);a=color.alpha()
            # Preserve the source brush, and avoid accumulating 40% opacity on redraw.
            background=QColor(*[(x*a+y*(255-a)+127)//255 for x,y in zip(color.getRgb()[:3],base.getRgb()[:3])]).name()
        return background,foreground,kind


class ClosingPanel(QWidget):
    record_clicked=Signal(int)

    def __init__(self,section,values,adjusted=frozenset(),parent=None):
        super().__init__(parent);self.section=section
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        self.frame,content=panel('운송비 마감' if section=='freight' else 'AJ 파레트 마감');layout.addWidget(self.frame)
        self.table=table(FREIGHT_HEADERS if section=='freight' else AJ_HEADERS,values,numeric_columns=(2,) if section=='freight' else (1,))
        self.table.verticalHeader().setDefaultSectionSize(80);self.empty=label('조회된 내용이 없습니다.','muted');self.empty.hide()
        self.content=content;self.buttons=[]
        content.addWidget(self.table,1);content.addWidget(self.empty)
        if section=='aj':
            old=self.table.itemDelegate();self.table.setItemDelegate(AJDelegate(self.table));old.deleteLater()
            for r in adjusted:
                if 0<=r<self.table.rowCount():
                    for c in range(self.table.columnCount()):
                        item=self.table.item(r,c);item.setBackground(QColor(244,151,67,102));item.setData(Qt.ItemDataRole.UserRole,'aj-adjusted')
            self.buttons=[button(name,enabled=False) for name in ('마감 확인 완료','마감','마감 해제')]
            content.addWidget(row(*self.buttons))
        self.total_panel,total=panel('확정 운임 합계 · 지급/정산 완료와 별도' if section=='freight' else '문서 기재 수량 합계 · 실제 이동과 별도')
        self.total=label('','section');total.addWidget(self.total);content.addWidget(self.total_panel)
        self.table.cellClicked.connect(lambda r,c:self.record_clicked.emit(r))

    def visible_rows(self):
        return tuple(tuple(self.table.item(r,c).text() for c in range(self.table.columnCount()))
            for r in range(self.table.rowCount()) if not self.table.isRowHidden(r))
