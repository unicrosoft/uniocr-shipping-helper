"""Shipping presentation composition. Reuse existing signals, never write business data."""
import re
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QFrame,QVBoxLayout,QHBoxLayout,QScrollArea,
    QSplitter,QStackedWidget,QPushButton,QLabel,QBoxLayout,QLayout)


def freight_caption(record):
    """Only literal named categories; reuse existing conservative box arithmetic."""
    from jl_dispatch import seed
    groups=set();unknown=not record.items
    for item in record.items:
        text=re.sub(r'\s+','',item.name)
        if '종이컵' in text:groups.add('종이컵류')
        elif '상조용품' in text:groups.add('상조용품')
        else:unknown=True
    kind=('화물 종류 확인 필요' if unknown else '혼합 · 종이컵류 / 상조용품' if len(groups)>1 else next(iter(groups)))
    boxes=seed(record).boxes
    return kind+'  |  '+(boxes+' 박스' if boxes else '박스 수 확인 필요')


def detach(widget):
    owner=widget.parentWidget()
    if owner is not None and owner.layout() is not None:owner.layout().removeWidget(widget)


class DetailWorkbench(QWidget):
    def __init__(self,detail):
        super().__init__();self.detail=detail;self.owner=None;self.compact=False
        self.work_scroll=QScrollArea();self.work_scroll.setWidgetResizable(True)
        self.work_scroll.setObjectName('shippingWorkScroll');self.work_scroll.setMinimumWidth(280)
        self.work_card=QFrame();self.work_card.setObjectName('shippingWorkPanel')
        self.work_layout=QVBoxLayout(self.work_card);self.work_layout.setContentsMargins(16,12,16,12);self.work_layout.setSpacing(6)
        self.work_scroll.setWidget(self.work_card)
        self.tabs=QWidget();row=QHBoxLayout(self.tabs);row.setContentsMargins(0,0,0,0)
        self.detail_tab=QPushButton('출고 상세');self.work_tab=QPushButton('업무 처리')
        for index,button in enumerate((self.detail_tab,self.work_tab)):
            button.setCheckable(True);button.setMinimumHeight(32);row.addWidget(button)
            button.clicked.connect(lambda checked=False,i=index:self.choose(i))
        self.splitter=QSplitter(Qt.Orientation.Horizontal);self.splitter.addWidget(detail);self.splitter.addWidget(self.work_scroll)
        self.splitter.setCollapsible(0,False);self.splitter.setCollapsible(1,False)
        self.splitter.setSizes([1060,450]);self.splitter.setStretchFactor(0,7);self.splitter.setStretchFactor(1,3)
        self.stack=QStackedWidget();self.stack.hide();self.tabs.hide()
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(6)
        layout.addWidget(self.tabs);layout.addWidget(self.splitter,1);layout.addWidget(self.stack,1)
        self.setMinimumWidth(280)

    def begin_load(self):
        self.saved_work_scroll=self.work_scroll.verticalScrollBar().value()
        self.delivery_row=None;self.delivery_heading=None
        while self.work_layout.count():
            item=self.work_layout.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()

    def choose(self,index):
        if self.compact:self.stack.setCurrentIndex(index)
        self.detail_tab.setChecked(index==0);self.work_tab.setChecked(index==1)

    def reveal(self,widget):
        if widget is self.work_card or self.work_card.isAncestorOf(widget):
            self.choose(1);return self.work_scroll
        self.choose(0);return self.detail

    def reflow(self):
        large=bool(self.property('highVisibility'))
        if large:self.work_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        width=self.owner.width() if self.owner is not None else self.width()+300
        compact=width<1220
        if compact!=self.compact:
            if compact:
                self.stack.addWidget(self.detail);self.stack.addWidget(self.work_scroll)
            else:
                self.splitter.addWidget(self.detail);self.splitter.addWidget(self.work_scroll)
                self.detail.show();self.work_scroll.show();self.splitter.setSizes([1060,450])
            self.compact=compact
        self.tabs.setVisible(compact);self.stack.setVisible(compact);self.splitter.setVisible(not compact)
        if compact:self.choose(max(0,self.stack.currentIndex()))
        self.work_layout.setContentsMargins(12 if compact else 16,10 if compact else 12,12 if compact else 16,10 if compact else 12)
        self.work_layout.setSpacing(8 if large else 2 if compact else 6)
        d=self.detail
        if d.record is not None and getattr(d,'checklist_bar',None) is not None:
            d.checklist_bar.setVisible(not compact)
            self.work_tab.setText('업무 처리 · '+d.task_progress.text() if compact and getattr(d,'task_progress',None) is not None else '업무 처리')
        for button in getattr(d,'proof_buttons',{}).values():
            button.setFixedHeight(48 if large else 30 if compact else 32)
            button.setStyleSheet('QToolButton {font-size:18px;padding:8px;min-height:30px;}' if large else 'QToolButton { font-size:13px; padding:3px 7px; min-height:0; }')
        for row in getattr(d,'task_rows',{}).values():
            row.layout().setSizeConstraint(QLayout.SizeConstraint.SetDefaultConstraint)
            row.setMinimumHeight(56 if large else 34 if compact else 40)
        for button in (*getattr(d,'task_menu_buttons',{}).values(),):button.setFixedSize(48 if large else 28 if compact else 36,48 if large else 28 if compact else 36)
        if large:
            for toggle in getattr(d,'task_toggles',{}).values():toggle.setFixedSize(32,32)
            for state in self.work_card.findChildren(QLabel,'shippingTaskState'):state.setMaximumWidth(88)
        for button in (getattr(d,'delivery_button',None),getattr(d,'jl_button',None),getattr(d,'confirmation_button',None)):
            if button is not None:button.setMinimumHeight(48 if large else 32 if compact else 38)
        if getattr(self,'delivery_heading',None) is not None:self.delivery_heading.setVisible(not compact)
        if getattr(self,'delivery_row',None) is not None:
            layout=self.delivery_row.layout()
            available=max(1,self.work_scroll.viewport().width()-self.work_layout.contentsMargins().left()-self.work_layout.contentsMargins().right())
            required=self.delivery_state.sizeHint().width()+d.delivery_button.sizeHint().width()+layout.spacing()
            horizontal=compact and (not large or available>=required)
            layout.setDirection(QBoxLayout.Direction.LeftToRight if horizontal else QBoxLayout.Direction.TopToBottom)
            height=(56 if horizontal else 104) if large else (36 if compact else 70)
            if large and not horizontal:
                height=max(height,self.delivery_state.heightForWidth(available)+max(48,d.delivery_button.sizeHint().height())+layout.spacing())
            self.delivery_row.setFixedHeight(height)
        if large and getattr(d,'task_layout',None) is not None:
            d.task_layout.invalidate();d.task_layout.activate()
            self.work_layout.invalidate();self.work_layout.activate()

    def compose(self,record,context,same,opened):
        from shipping_widgets import FoldSection,label
        d=self.detail
        if record is None:
            self.work_tab.setText('업무 처리')
            self.work_layout.addWidget(label('출고를 선택하면 업무를 확인할 수 있습니다.','muted'));self.work_layout.addStretch();return
        # Keep the original widgets/signals/guards and move them, rather than recreating tasks.
        for widget in (d.checklist_bar,d.task_page,d.proof_attention,d.proof_actions,d.jl_actions,d.priority_label):
            if widget is not None:detach(widget)
        for i in range(d.checklist_bar.layout().count()):
            w=d.checklist_bar.layout().itemAt(i).widget()
            if isinstance(w,QLabel) and w.text()=='업무 체크리스트':w.setText('업무 처리')
        self.work_layout.addWidget(d.checklist_bar);self.work_layout.addWidget(d.task_page)
        self.delivery_heading=label('배송·수령 확인','sectionTitle');self.work_layout.addWidget(self.delivery_heading)
        detach(d.delivery_button);d.delivery_button.setObjectName('shippingDeliveryAction')
        state=context.get('delivery',{}).get('completed_at','')
        self.delivery_state=label('확인 완료 · '+state.replace('T',' ')[:16] if state else '아직 완료 확인하지 않았습니다.','shippingDeliveryState')
        self.delivery_row=QWidget();delivery=QHBoxLayout(self.delivery_row);delivery.setContentsMargins(0,0,0,0)
        delivery.addWidget(self.delivery_state);delivery.addWidget(d.delivery_button);self.work_layout.addWidget(self.delivery_row)
        self.work_layout.addWidget(d.proof_attention);self.work_layout.addWidget(d.proof_actions)
        d.jl_button.setText('제이엘 요청문 검토');self.work_layout.addWidget(d.jl_actions)
        if d.priority_label is not None:self.work_layout.addWidget(d.priority_label)
        self.work_layout.addStretch()
        self.work_layout.addWidget(label('요청문 복사·배차 접수·배송 확인은 별도입니다.','muted'))
        # Present special instructions first, verbatim; no extraction or summary replacement.
        index=d.layout.indexOf(d.special_text)
        heading=d.layout.itemAt(index-1).widget()
        if isinstance(heading,QLabel) and heading.text()=='특이사항':detach(heading);heading.setText('특이사항 · 운송 조건')
        else:heading=label('특이사항 · 운송 조건','sectionTitle')
        detach(d.special_text);d.special_text.setObjectName('shippingInstructions')
        d.layout.insertWidget(1,heading);d.layout.insertWidget(2,d.special_text)
        d.cargo_label=label(freight_caption(record),'shippingCargo')
        item_index=d.layout.indexOf(d.item_table) if d.item_table is not None else -1
        if item_index>=0:
            title=d.layout.itemAt(item_index-1).widget()
            if isinstance(title,QLabel) and title.text()=='품목 및 수량':d.layout.removeWidget(title);title.hide();title.deleteLater();item_index-=1
            detach(d.item_table)
            d.items_section=FoldSection('세부 품목·규격 · '+str(len(record.items))+'개',d.item_table)
            d.layout.insertWidget(item_index,d.cargo_label);d.layout.insertWidget(item_index+1,d.items_section)
            d.sections['items']=d.items_section
            if same and 'items' in opened:d.items_section.open()
        else:
            d.items_section=None;d.layout.insertWidget(max(3,d.layout.indexOf(d.special_text)+2),d.cargo_label)
        pallet=context.get('proof',{}).get('pallet','unknown')
        pallet_text={'no':'없음 · 사용자 확인값','yes':'있음 · 실제 수량 확인 필요','unknown':'출고 여부·수량 확인 필요'}.get(pallet,'확인 필요')
        d.pallet_label=label('파레트: '+pallet_text,'muted');d.layout.insertWidget(d.layout.indexOf(d.cargo_label)+1,d.pallet_label)
        # Literal state labels supplement checkmarks; no additional persisted status.
        from shipping_store import TASK_STATES
        for task in record.tasks:
            if task.excluded:continue
            row=d.task_rows[task.id];block=row.layout()
            state_label=label(TASK_STATES[task.state],'shippingTaskState')
            state_label.setWordWrap(False);state_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            state_label.setMaximumWidth(58);block.insertWidget(block.count()-1,state_label)
            name=block.itemAt(1).widget();name.setObjectName('shippingTaskName')
            name.setStyleSheet('')
            if task.state=='done':
                font=name.font();font.setStrikeOut(True);name.setFont(font)
            # Completion times remain in the existing tooltip/menu, not the row body.
        self.reflow()
        self.work_scroll.verticalScrollBar().setValue(self.saved_work_scroll if same else 0)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.reflow()
