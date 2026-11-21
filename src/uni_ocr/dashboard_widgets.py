"""Compact responsive task navigation; buttons do not complete work."""
from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import QWidget,QPushButton,QLabel,QVBoxLayout,QGridLayout,QSizePolicy,QFrame
from shipping_dashboard import CARDS


class WorkCard(QPushButton):
    def __init__(self,key):
        super().__init__();self.key=key;self.setCheckable(True);self.setObjectName('workCard')
        self.setMinimumWidth(0);self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        layout=QVBoxLayout(self);layout.setContentsMargins(9,4,9,4);layout.setSpacing(0)
        self.caption=QLabel(CARDS[key][0]);self.value=QLabel('0건');self.hint=QLabel(CARDS[key][1])
        for label in (self.caption,self.value,self.hint):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            label.setMinimumWidth(0)
        layout.addWidget(self.caption)
        if key=='delivery':
            from PySide6.QtWidgets import QHBoxLayout
            layout.setContentsMargins(9,2,9,2)
            line=QHBoxLayout();line.setContentsMargins(0,0,0,0);line.setSpacing(4)
            line.addWidget(self.value);line.addStretch();line.addWidget(self.hint)
            self.hint.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
            self.hint.setStyleSheet('font-size:11px;background:transparent;')
            layout.addLayout(line)
        else:
            layout.addWidget(self.value);layout.addWidget(self.hint)
        self.caption.setObjectName('workCardCaption');self.value.setObjectName('workCardValue')
        self.hint.setVisible(key=='delivery')
        self.set_count(0)

    def set_count(self,count):
        self.value.setText(str(count)+'건');self.setAccessibleName(CARDS[self.key][0]+f' {count}건')


class Dashboard(QWidget):
    selected=Signal(str)
    def __init__(self):
        super().__init__();self.setObjectName('workDashboard');self.columns=0
        self.grid=QGridLayout(self);self.grid.setContentsMargins(0,0,0,0);self.grid.setSpacing(5)
        self.cards={key:WorkCard(key) for key in CARDS}
        for key,card in self.cards.items():card.clicked.connect(lambda checked=False,k=key:self.selected.emit(k))
        self.reflow();self.choose('all')

    def reflow(self):
        columns=6 if self.width()>=900 else 3 if self.width()>=420 else 2
        if columns==self.columns:return
        self.columns=columns
        for index,card in enumerate(self.cards.values()):
            card.setFixedHeight(88 if self.property('highVisibility') else 56 if columns==6 else 48)
            self.grid.removeWidget(card);self.grid.addWidget(card,index//columns,index%columns)
        for index in range(6):self.grid.setColumnStretch(index,1 if index<columns else 0)

    def resizeEvent(self,event):super().resizeEvent(event);self.reflow()

    def choose(self,key):
        for name,card in self.cards.items():card.setChecked(name==key)

    def update_groups(self,groups,day):
        for key,card in self.cards.items():
            card.set_count(len(groups[key]))
            from shipping_day_scope import caption
            text=caption(key,day)
            if key=='delivery':
                past=sum((r['visit_date'] if r['shipment_type']=='visit' else r['unloading_date'])<day for r in groups[key])
                current=len(groups[key])-past
                card.hint.setText(f'지난 {past}\n선택일 {current}')
                text+=f' · 지난 {past}건 / 선택일 {current}건 · 실제 배송 지연을 확정하지 않습니다.'
                card.setAccessibleName(f'배송 확인 {len(groups[key])}건 · 지난 {past}건 · 선택일 {current}건')
            card.setToolTip(text+'\n같은 출고는 이 카드에서 한 번만 집계합니다. 카드끼리 겹칠 수 있어 건수를 합산하지 않습니다.')


class ActionList(QFrame):
    requested=Signal(object)
    def __init__(self,actions,*,expanded=False):
        super().__init__();self.setObjectName('priorityPanel');self.actions=actions;self.buttons=[]
        layout=QVBoxLayout(self);layout.setContentsMargins(8,5,8,5);layout.setSpacing(2)
        title=QLabel('우선 확인 · 업무 바로가기');title.setObjectName('priorityTitle');layout.addWidget(title)
        self.more=QWidget();extra=QVBoxLayout(self.more);extra.setContentsMargins(0,0,0,0);extra.setSpacing(2)
        for index,action in enumerate(actions):
            control=QPushButton(action.label+'  →');control.setObjectName('workAction')
            control.setMinimumWidth(0);control.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
            control.setToolTip(action.label+' · 해당 작업으로 이동합니다. 이동만으로 완료 처리하지 않습니다.')
            control.setAccessibleName(action.label+' 작업으로 이동')
            control.clicked.connect(lambda checked=False,a=action:self.requested.emit(a))
            (layout if index<2 else extra).addWidget(control);self.buttons.append(control)
        layout.addWidget(self.more);self.more.setVisible(expanded and len(actions)>2)
        self.toggle=QPushButton(f'체크리스트·다른 업무 {max(0,len(actions)-2)}개 더 보기')
        self.toggle.setToolTip('펼친 목록에서 업무를 누르면 해당 입력칸이나 체크리스트 위치로 이동합니다. 이동만으로 완료 처리하지 않습니다.')
        self.toggle.setObjectName('quietAction');self.toggle.setCheckable(True);self.toggle.setChecked(expanded)
        self.toggle.setVisible(len(actions)>2)
        self.toggle.toggled.connect(self.more.setVisible)
        self.toggle.toggled.connect(lambda value:self.toggle.setText('체크리스트·다른 업무 접기' if value else f'체크리스트·다른 업무 {len(actions)-2}개 더 보기'))
        layout.addWidget(self.toggle)

    def text(self):return ' · '.join(a.label for a in self.actions[:2])
