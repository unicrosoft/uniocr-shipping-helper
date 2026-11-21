"""Existing activity/comment and manual preview layouts, using common parts."""
from PySide6.QtCore import Qt,QSize,QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QHeaderView,QTableWidgetItem,QPlainTextEdit
from uni_ui.design import label,button,panel,row,date_edit,table,multiline_edit


class ScrollingText(QPlainTextEdit):
    def minimumSizeHint(self):
        # The body scrolls independently. Qt's default several-line minimum
        # must not push fixed actions or a save-error notice off the monitor.
        return QSize(0,self.fontMetrics().lineSpacing()+2*self.frameWidth())


class ActivityView(QWidget):
    def __init__(self,day):
        super().__init__();layout=QVBoxLayout(self);layout.setContentsMargins(0,16,0,0);layout.setSpacing(16)
        layout.addWidget(label('업무 기록과 나의 코멘트','section'))
        self.date=date_edit(day);self.date.setAccessibleName('업무 기록 날짜')
        self.count=label('','muted');self.count.setWordWrap(False)
        layout.addWidget(row(self.date,self.count,stretch=True))
        self.cards=QWidget();self.card_layout=QHBoxLayout(self.cards);self.card_layout.setContentsMargins(0,0,0,0);self.card_layout.setSpacing(16)
        self.values=[];layout.addWidget(self.cards)
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        history,hv=panel('시간순 업무 기록');self.listing=table(('시각','작업','기록'),[])
        header=self.listing.horizontalHeader();header.setSectionResizeMode(0,QHeaderView.ResizeMode.Fixed);self.listing.setColumnWidth(0,120)
        header.setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed);self.listing.setColumnWidth(1,208)
        header.setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        self.listing.setAccessibleName('가상 시간순 업무 기록');self.listing.setMinimumSize(0,0);hv.addWidget(self.listing,1)
        detail,dv=panel('나의 코멘트');self.comment=ScrollingText();self.comment.setMinimumSize(0,0)
        self.comment.setPlaceholderText('자동 기록을 보완할 코멘트를 적으세요.');self.comment.setAccessibleName('나의 코멘트')
        dv.addWidget(self.comment,1);self.state=label('코멘트 변경 없음','muted');dv.addWidget(self.state)
        self.save=button('코멘트 저장',primary=True,icon_name='save');dv.addWidget(self.save)
        self.expand=button('선택 기록 상세 펼치기');self.expand.setCheckable(True);dv.addWidget(self.expand)
        self.detail=ScrollingText();self.detail.setReadOnly(True);self.detail.setAccessibleName('선택한 가상 업무 기록의 상세');self.detail.setMinimumSize(0,0);self.detail.hide();dv.addWidget(self.detail,1)
        self.expand.toggled.connect(self.toggle_detail)
        columns.addWidget(history,13);columns.addWidget(detail,7);layout.addWidget(body,1)
        layout.addWidget(label('단순 조회·탭 이동은 기록하지 않습니다. 복사 ≠ 전송·배차 확정. 자동 수집·요약·저장 방식은 검토 대상입니다.','muted'))
        self.listing.currentCellChanged.connect(self.select_log)
        self.rows=()

    def fill(self,snapshot):
        self.rows=snapshot.rows
        if len(self.values)!=len(snapshot.counts):
            while self.card_layout.count():
                item=self.card_layout.takeAt(0);item.widget().hide();item.widget().deleteLater()
            self.values=[]
            for caption,value in snapshot.counts:
                card,cv=panel(caption);number=label(value,'section');cv.addWidget(number)
                self.values.append((card,number));self.card_layout.addWidget(card,1)
        else:
            for (card,number),(caption,value) in zip(self.values,snapshot.counts):
                card.layout().itemAt(0).widget().setText(caption);number.setText(value)
        with QSignalBlocker(self.listing):
            self.listing.clearSelection();self.listing.setCurrentCell(-1,-1);self.listing.setRowCount(len(self.rows))
            for r,event in enumerate(self.rows):
                for c,text in enumerate((event.time,event.action,event.summary)):
                    item=QTableWidgetItem(text);item.setToolTip(text);item.setData(Qt.ItemDataRole.UserRole,event.key)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter);self.listing.setItem(r,c,item)
        self.listing.verticalScrollBar().setValue(0)
        self.count.setText(f'가상 이벤트 {len(self.rows)}건 · 실시간 자동 수집 미연결')
        self.detail.setPlainText('선택한 날짜의 가상 업무 기록입니다.' if self.rows else '이 날짜의 가상 업무 기록이 없습니다.')

    def select_log(self,r,*_):
        if not 0<=r<len(self.rows):return
        event=self.rows[r];self.detail.setPlainText(event.action+'\n\n'+event.summary+'\n\n'+event.detail)

    def toggle_detail(self,opened):
        self.detail.setVisible(opened);self.expand.setText('선택 기록 상세 접기' if opened else '선택 기록 상세 펼치기')


class ManualView(QWidget):
    """Preserve the existing unconnected preview; do not invent save semantics."""
    def __init__(self,snapshot):
        super().__init__();layout=QVBoxLayout(self);layout.setContentsMargins(0,16,0,0);layout.setSpacing(16)
        from PySide6.QtCore import QDate
        self.date=date_edit(QDate.fromString(snapshot.day,'yyyy-MM-dd'));self.date.setAccessibleName('직접 작성 기록 시안 날짜')
        self.new=button('새 기록',enabled=False,icon_name='plus');layout.addWidget(row(self.date,self.new,stretch=True))
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        left,lv=panel('해당 날짜 기록');self.listing=table(('기록',),[(title,) for title in snapshot.titles]);self.listing.setMinimumSize(0,0);lv.addWidget(self.listing,1)
        right,rv=panel('선택한 기록');self.body=multiline_edit(snapshot.body);self.body.setMinimumSize(0,0);rv.addWidget(self.body,1)
        self.body.setAccessibleName('직접 작성 기록 시안 본문')
        self.delete=button('삭제',enabled=False,role='danger',icon_name='trash-2');self.save=button('저장',enabled=False,icon_name='save')
        rv.addWidget(row(self.delete,self.save));columns.addWidget(left,7);columns.addWidget(right,13);layout.addWidget(body,1)
