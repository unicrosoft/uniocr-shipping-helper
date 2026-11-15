"""Isolated native Qt proposal. No product imports, settings, database or clipboard writes."""
import argparse
import sys
from PySide6.QtCore import Qt, QDate, QSize, QRect
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QSplitter, QScrollArea, QStackedWidget,
    QListWidget, QListWidgetItem, QComboBox, QDateEdit, QCheckBox, QMessageBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QSizePolicy,
    QStyledItemDelegate, QStyle)
from model import DAY, TASKS, samples, matching, reasons


def isolated(event, args):
    if event in {'sqlite3.connect', 'socket.connect', 'socket.bind'}:
        raise PermissionError('UI prototype: databases and network are not connected.')


sys.addaudithook(isolated)
COLORS = {
    'dark': dict(bg='#171B23', bar='#222733', surface='#303846', text='#F1F3F8', muted='#A9B3C5',
                 border='#3D4759', blue='#699BF7', selected='#253750', yellow='#514323', yellowtext='#FFF3C4', grey='#363B43'),
    'light': dict(bg='#F4F6FA', bar='#E9EDF4', surface='#FFFFFF', text='#202735', muted='#5D687C',
                  border='#D6DDE8', blue='#376AC1', selected='#E8F0FF', yellow='#FFF3C4', yellowtext='#624B12', grey='#E7E9ED'),
}
SCOPES = {'schedule':'선택일 일정', 'dispatch':'배차 준비', 'delivery':'배송 확인',
          'proof':'증빙 미해결', 'unknown':'일정 확인 · 전체', 'closing':'전표 마감', 'all':'전체 출고 · 전체 기간'}


def label(text, name='', wrap=True):
    w=QLabel(text); w.setObjectName(name); w.setWordWrap(wrap); w.setMinimumWidth(0)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return w


def button(text, callback=None, name=''):
    w=QPushButton(text); w.setObjectName(name); w.setMinimumHeight(32)
    if callback: w.clicked.connect(callback)
    return w


def panel():
    w=QFrame(); w.setObjectName('surface'); layout=QVBoxLayout(w)
    layout.setContentsMargins(18,16,18,16); layout.setSpacing(12)
    return w,layout


def scroll(content):
    w=QScrollArea(); w.setFrameShape(QFrame.Shape.NoFrame); w.setWidgetResizable(True)
    w.setWidget(content); return w


class CardDelegate(QStyledItemDelegate):
    def __init__(self,owner):super().__init__(owner.list);self.owner=owner

    def sizeHint(self,option,index):return QSize(0,112)

    def paint(self,p,option,index):
        c=COLORS[self.owner.theme];r=option.rect.adjusted(0,0,-2,-2)
        row=index.data(Qt.ItemDataRole.UserRole+1);selected=bool(option.state & QStyle.StateFlag.State_Selected)
        bg=c['yellow'] if row['proof'] else c['grey'] if row['complete'] else c['selected'] if selected else c['surface']
        fg=c['yellowtext'] if row['proof'] else c['muted'] if row['complete'] else c['text']
        p.save();p.setBrush(QColor(bg));p.setPen(QColor(c['blue'] if selected else bg));p.drawRoundedRect(r.adjusted(1,1,-1,-1),6,6)
        text=r.adjusted(13,12,-13,-7);p.setClipRect(text)
        for i,line in enumerate(index.data().splitlines()):
            f=QFont('Malgun Gothic');f.setPixelSize(16 if i==0 else 12);f.setBold(i==0);p.setFont(f)
            p.setPen(QColor(fg if i<3 else c['muted']))
            p.drawText(text.x(),text.y()+18+i*22,p.fontMetrics().elidedText(line,Qt.TextElideMode.ElideRight,text.width()))
        p.restore()


class Preview(QWidget):
    def __init__(self, theme='dark', scene='normal'):
        super().__init__(); self.setObjectName('reviewRoot'); self.theme=theme; self.scene=scene; self.rows=samples(); self.scope='schedule'
        self.current_id='d' if scene=='proof' else 'c' if scene=='visit' else 'g' if scene=='unknown' else 'a'
        if scene=='long': next(r for r in self.rows if r['id']=='a')['special'] += '\n'+'상하차 추가 요청 원문 · 전달 조건을 임의로 줄이지 않습니다.\n'*35
        if scene=='legacy': next(r for r in self.rows if r['id']=='a')['tasks'] += ['pending']*4
        self.setWindowTitle('업무돌이 · 출고 업무 흐름 UI 검토 — 합성 자료 전용'); self.setMinimumSize(640,480)
        self.outer=QVBoxLayout(self); self.outer.setContentsMargins(12,0,12,8); self.outer.setSpacing(8)
        top=QHBoxLayout(); top.addWidget(label('W🌱 업무돌이', 'brand', False)); top.addSpacing(24)
        top.addWidget(label('홈     출고도우미     UniOCR     업무일지', 'muted', False),1)
        self.theme_choice=QComboBox(); self.theme_choice.addItems(['다크','라이트'])
        self.theme_choice.setCurrentIndex(theme=='light'); self.theme_choice.currentIndexChanged.connect(self.change_theme)
        top.addWidget(self.theme_choice); self.outer.addLayout(top)
        self.title=label('출고도우미  /  일력 업무', 'heading'); self.outer.addWidget(self.title)
        nav=QHBoxLayout()
        nav.addWidget(button('‹',lambda:self.day.setDate(self.day.date().addDays(-1))))
        self.day=QDateEdit(QDate.fromString(DAY,'yyyy-MM-dd')); self.day.setCalendarPopup(True); self.day.setDisplayFormat('yyyy.MM.dd (ddd)')
        self.day.setMinimumHeight(32); nav.addWidget(self.day)
        nav.addWidget(button('›',lambda:self.day.setDate(self.day.date().addDays(1))))
        nav.addWidget(button('기준일',lambda:self.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd')))); nav.addStretch()
        nav.addWidget(button('전체 조회',lambda:self.set_scope('all'))); nav.addWidget(button('+ 출고 등록',lambda:self.hint('제품의 기존 등록창으로 연결 예정입니다. 시제품은 저장하지 않습니다.'),'primary'))
        self.outer.addLayout(nav); self.day.dateChanged.connect(self.refresh_list)
        self.cards=QWidget(); self.card_grid=QGridLayout(self.cards); self.card_grid.setContentsMargins(0,0,0,0)
        self.card_buttons={}
        for key in ('dispatch','delivery','proof','unknown','closing','all'):
            b=button('',lambda checked=False,k=key:self.set_scope(k)); b.setCheckable(True);self.card_buttons[key]=b
            self.card_grid.addWidget(b,0,len(self.card_buttons)-1)
        self.outer.addWidget(self.cards)
        toolbar=QHBoxLayout(); self.schedule_button=button('선택일 일정',lambda:self.set_scope('schedule'));self.schedule_button.setCheckable(True)
        toolbar.addWidget(self.schedule_button); self.scope_label=label('', 'muted'); toolbar.addWidget(self.scope_label,1)
        self.outer.addLayout(toolbar)
        self.split=QSplitter(Qt.Orientation.Horizontal); self.outer.addWidget(self.split,1)
        self.left,self.left_layout=panel(); self.left.setMinimumWidth(220)
        self.left_layout.addWidget(label('출고 목록', 'section'))
        self.list=QListWidget(); self.list.setSpacing(5); self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setItemDelegate(CardDelegate(self))
        self.left_layout.addWidget(self.list,1); self.list.currentRowChanged.connect(self.select_row)
        self.left_layout.addWidget(label('선택일과 연결된 이유를 각 행에 표시\n같은 날짜에는 출고당 1건 집계', 'muted'))
        self.split.addWidget(self.left)
        self.detail,self.detail_layout=panel(); self.center_scroll=scroll(self.detail); self.center_scroll.setMinimumWidth(280)
        self.work,self.work_layout=panel(); self.work_scroll=scroll(self.work); self.work_scroll.setMinimumWidth(280)
        self.tab_bar=QWidget(); tab=QHBoxLayout(self.tab_bar); tab.setContentsMargins(0,0,0,0)
        self.detail_tab=button('출고 상세',lambda:self.choose_pane(0)); self.work_tab=button('업무 처리',lambda:self.choose_pane(1))
        self.detail_tab.setCheckable(True);self.work_tab.setCheckable(True)
        tab.addWidget(self.detail_tab); tab.addWidget(self.work_tab)
        self.content_split=QSplitter(Qt.Orientation.Horizontal); self.content_split.addWidget(self.center_scroll); self.content_split.addWidget(self.work_scroll)
        self.compact_stack=QStackedWidget()
        self.right=QWidget(); right_layout=QVBoxLayout(self.right); right_layout.setContentsMargins(0,0,0,0)
        right_layout.addWidget(self.tab_bar); right_layout.addWidget(self.content_split,1); right_layout.addWidget(self.compact_stack,1)
        self.split.addWidget(self.right); self.split.setSizes([380,1480]); self.content_split.setSizes([1000,400])
        self.compact_picker=QComboBox(); self.compact_picker.currentIndexChanged.connect(self.list.setCurrentRow)
        self.outer.insertWidget(self.outer.count()-1,self.compact_picker); self.compact_picker.hide()
        self.notice=label('합성 자료 시안 · 실제 저장 없음 · 자동 완료 없음','muted')
        self.outer.addWidget(self.notice); self.compact=False; self.tiny=False
        if scene=='unknown':self.scope='unknown'
        self.apply_theme(); self.refresh_list(); self.responsive()

    def apply_theme(self):
        c=COLORS[self.theme]
        self.setStyleSheet(f'''
            QWidget {{font-family:"Malgun Gothic";font-size:14px;color:{c['text']};background:transparent;}}
            QWidget#reviewRoot {{background:{c['bg']};}}
            QDialog {{background:{c['bg']};}}
            QPlainTextEdit {{background:{c['surface']};border:1px solid {c['border']};padding:10px;}}
            QFrame#surface {{background:{c['surface']};border-radius:9px;}}
            QLabel#brand {{font-size:17px;font-weight:700;padding:12px 0;}}
            QLabel#heading {{font-size:20px;font-weight:700;}}
            QLabel#customer {{font-size:56px;font-weight:700;}}
            QLabel#section {{font-size:16px;font-weight:700;}}
            QLabel#muted {{color:{c['muted']};font-size:12px;}}
            QLabel#warning {{background:{c['yellow']};color:{c['yellowtext']};padding:10px;border-radius:6px;}}
            QLabel#instructions {{background:{c['bar']};color:{c['text']};padding:12px;border-left:3px solid {c['blue']};border-radius:5px;}}
            QPushButton,QComboBox,QDateEdit {{background:{c['bar']};border:1px solid {c['border']};border-radius:5px;padding:5px 10px;}}
            QPushButton:hover {{border-color:{c['blue']};}} QPushButton#primary {{background:{c['blue']};color:{'#101B2C' if self.theme=='dark' else '#FFFFFF'};font-weight:700;}}
            QPushButton:checked {{border:2px solid {c['blue']};}}
            QPushButton:disabled {{color:{c['muted']};}}
            QListWidget {{border:0;background:{c['surface']};outline:0;}}
            QListWidget::item {{padding:12px;border-radius:6px;}}
            QListWidget::item:selected {{border:2px solid {c['blue']};}}
            QCheckBox {{min-height:32px;spacing:9px;}}
            QCheckBox::indicator {{width:20px;height:20px;border:1px solid {c['muted']};border-radius:10px;background:{c['bar']};}}
            QCheckBox::indicator:checked {{background:{c['blue']};border-color:{c['blue']};}}
            QTableWidget {{background:{c['surface']};border:0;gridline-color:{c['border']};}}
            QHeaderView::section {{background:{c['bar']};padding:6px;border:0;}}
            QScrollArea {{border:0;}} QSplitter::handle {{background:{c['bg']};width:8px;}}
        ''')

    def change_theme(self,index):
        self.theme='light' if index else 'dark'; self.apply_theme(); self.refresh_list()

    def day_text(self):return self.day.date().toString('yyyy-MM-dd')

    def set_scope(self,scope):
        self.scope=scope; self.refresh_list()

    def refresh_list(self):
        day=self.day_text(); self.visible=matching(self.rows,day,self.scope)
        self.list.blockSignals(True); self.compact_picker.blockSignals(True); self.list.clear();self.compact_picker.clear()
        c=COLORS[self.theme]
        for r in self.visible:
            why=' · '.join(reasons(r,day)) or ('배차 준비일' if r['prep']==day else '일정 미확정' if self.scope=='unknown' else '전체 조회')
            when=('방문 '+r['visit'][5:]+' '+r['visit_clock']) if r['visit'] else '상차 '+(r['loading'][5:] or '미정')+' '+r['load_clock']+' / 하차 '+(r['unloading'][5:] or '미정')
            item=QListWidgetItem(('★ ' if r['urgent'] else '')+r['customer']+'\n'+when+'\n'+r['signals']+'\n표시 이유: '+why)
            item.setToolTip(item.text()+'\n'+r['special']); item.setData(Qt.ItemDataRole.UserRole,r['id'])
            item.setData(Qt.ItemDataRole.UserRole+1,r)
            font=item.font();font.setBold(True);item.setFont(font)
            from PySide6.QtGui import QColor
            if r['proof']:item.setBackground(QColor(c['yellow']));item.setForeground(QColor(c['yellowtext']))
            elif r['complete']:item.setBackground(QColor(c['grey']));item.setForeground(QColor(c['muted']))
            self.list.addItem(item); self.compact_picker.addItem(r['customer'])
        self.list.blockSignals(False);self.compact_picker.blockSignals(False)
        ix=next((i for i,r in enumerate(self.visible) if r['id']==self.current_id),0)
        self.list.setCurrentRow(ix if self.visible else -1); self.compact_picker.setCurrentIndex(ix)
        if not self.visible:self.render(None)
        self.scope_label.setText(SCOPES[self.scope]+' · '+str(len(self.visible))+'건')
        self.schedule_button.setChecked(self.scope=='schedule')
        for key,b in self.card_buttons.items():
            count=len(matching(self.rows,day,key)); b.setText(SCOPES[key].split(' · ')[0]+'  '+str(count)+'건')
            b.setChecked(key==self.scope)
            b.setToolTip('합성 UI의 범위 제안: '+SCOPES[key]+' · 집계 범위는 설계 문서에서 별도 승인')

    def select_row(self,index):
        if 0<=index<len(self.visible):
            r=self.visible[index];self.current_id=r['id'];self.render(r)

    @staticmethod
    def clear(layout):
        while layout.count():
            item=layout.takeAt(0)
            if item.widget():item.widget().deleteLater()

    def render(self,r):
        self.clear(self.detail_layout);self.clear(self.work_layout);self.task_buttons=[]
        if r is None:
            self.detail_layout.addWidget(label('선택일에 예정된 출고가 없습니다.','section'))
            self.detail_layout.addWidget(label('배차 준비 · 일정 미확정 · 전체 조회에서 다른 출고를 확인할 수 있습니다.'))
            self.detail_layout.addStretch();self.work_layout.addWidget(label('출고를 선택해 주세요.'));self.work_layout.addStretch();return
        head=QWidget();head_layout=QHBoxLayout(head);head_layout.setContentsMargins(0,0,0,0)
        head_layout.addWidget(label(('★ ' if r['urgent'] else '')+r['customer'],'customer'),1)
        head_layout.addWidget(button('수정',lambda:self.hint('기존 출고 수정창으로 연결 예정입니다. 입력·저장 규칙은 유지합니다.')))
        self.detail_layout.addWidget(head)
        self.detail_layout.addWidget(label(('방문출고' if r['visit'] else '일반 출고')+'  ·  '+r['signals'],'muted'))
        self.detail_layout.addWidget(label('특이사항 · 운송 조건','section'))
        self.special=label(r['special'],'instructions');self.detail_layout.addWidget(self.special)
        self.detail_layout.addWidget(label('위 내용은 저장된 특이사항 원문 예시입니다. 강조만 하며 문장·수량을 바꾸지 않습니다.','muted'))
        grid_widget=QWidget();grid=QGridLayout(grid_widget);grid.setContentsMargins(0,0,0,0);grid.setHorizontalSpacing(24)
        values=[('방문 예정',r['visit']+' '+r['visit_clock']),('방문 장소',r['place'])] if r['visit'] else [
            ('상차 예정',(r['loading'] or '미정')+' '+(r['load_clock'] or '시간 미정')),
            ('하차 예정',(r['unloading'] or '미정')+' '+(r['unload_clock'] or '예정 시각 미정')),
            ('상차지',r['place'] or '선택 필요'),('하차지',r['destination']),
            ('도착 요청',r['arrival'] or '미정'),('차량·운송',r['vehicle'])]
        for i,(key,value) in enumerate(values):
            block=QWidget();box=QVBoxLayout(block);box.setContentsMargins(0,3,0,3);box.setSpacing(3)
            box.addWidget(label(key,'muted'));box.addWidget(label(value));grid.addWidget(block,i//2,i%2)
        grid.setColumnStretch(0,1);grid.setColumnStretch(1,1);self.detail_layout.addWidget(grid_widget)
        self.detail_layout.addWidget(label('화물 요약','section'))
        self.detail_layout.addWidget(label(r['cargo']+'   |   '+r['boxes'],'section'))
        self.detail_layout.addWidget(label('파레트: '+r['pallet']+'\n중량: '+r['weight']))
        self.detail_layout.addWidget(label('분류는 근거가 확인된 예시만 표시 · 합산 불가 수량은 원래 품목에서 확인','muted'))
        self.items_toggle=button('세부 품목·규격  '+str(len(r['items']))+'개  ▾');self.items_toggle.setCheckable(True)
        self.detail_layout.addWidget(self.items_toggle)
        self.items=QTableWidget(len(r['items']),5);self.items.setHorizontalHeaderLabels(['품목','규격','수량','단위','비고'])
        self.items.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.items.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.items.setMaximumHeight(190)
        for i,entry in enumerate(r['items']):
            for j,value in enumerate(entry):self.items.setItem(i,j,QTableWidgetItem(value))
        self.items.hide();self.items_toggle.toggled.connect(self.items.setVisible);self.detail_layout.addWidget(self.items)
        self.detail_layout.addWidget(button('원본·메모·변경 이력  ▸',lambda:self.hint('제품의 기존 보조 영역으로 연결 예정입니다. 시제품은 원본 파일을 열지 않습니다.')))
        self.detail_layout.addStretch()
        self.work_layout.setContentsMargins(12,10,12,10);self.work_layout.setSpacing(4)
        self.work_layout.addWidget(label('업무 처리','section'))
        self.work_intro=label('가운데 상세와 별도로 고정 · 기존 저장 규칙 유지','muted');self.work_intro.setVisible(not self.compact)
        self.work_layout.addWidget(self.work_intro)
        titles=TASKS+['차량 및 기사 확인','상차시간 조율','특이사항 전달 및 확인','기존 사용자 업무'] if len(r['tasks'])>5 else TASKS
        for i,state in enumerate(r['tasks']):
            row=QWidget();row.setFixedHeight(34);box=QHBoxLayout(row);box.setContentsMargins(0,0,0,0);box.setSpacing(4)
            check=QCheckBox(titles[i]);check.setChecked(state=='done');check.setEnabled(state!='na')
            if state=='na':check.setText(titles[i]+' · 해당 없음')
            check.clicked.connect(lambda _=False,b=check,s=state:self.simulate_task(b,s));box.addWidget(check,1)
            menu=button('⋯',lambda:self.hint('기존 해당 없음·이력 메뉴로 연결 예정입니다. 저장 상태는 바꾸지 않습니다.'));menu.setFixedWidth(32);box.addWidget(menu)
            self.work_layout.addWidget(row);self.task_buttons.append(check)
        self.work_layout.addWidget(label('배송·수령 확인','section'))
        self.delivery_label=label(('확인 완료  '+r['delivery_at']) if r['delivered'] else '아직 완료 확인하지 않았습니다.','muted')
        self.delivery=button(('수령' if r['visit'] else '배송')+(' 완료 해제…' if r['delivered'] else ' 완료 확인…'),lambda:self.confirm_delivery(r),'primary')
        delivery_row=QWidget();delivery_layout=QHBoxLayout(delivery_row);delivery_layout.setContentsMargins(0,0,0,0)
        delivery_layout.addWidget(self.delivery_label,1);delivery_layout.addWidget(self.delivery,1)
        self.work_layout.addWidget(delivery_row)
        self.delivery_explainer=label('기존 배송 상태를 사용합니다. 체크리스트 진행률과 별개입니다.','muted')
        self.delivery_explainer.setVisible(not self.compact);self.work_layout.addWidget(self.delivery_explainer)
        self.proof_hint=label('증빙 확인 필요\n인수증·거래명세서 미첨부\n파레트 전표 OCR 재확인' if r['proof'] else '후속 업무\n배송 완료 후 필요한 증빙을 확인합니다.','warning' if r['proof'] else 'muted')
        self.work_layout.addWidget(self.proof_hint)
        self.work_layout.addWidget(button('증빙 확인 열기',lambda:self.hint('기존 증빙 관리·연속 검수로 연결 예정입니다. 확인·업무 완료는 별도 조작입니다.')))
        self.work_layout.addWidget(button('제이엘 요청문 검토',self.show_request));self.work_layout.addStretch()
        self.work_layout.addWidget(label('요청문 복사 ≠ 전송 ≠ 배차 접수 ≠ 배송 완료','muted'))

    def simulate_task(self,box,state):
        box.setChecked(state=='done');self.hint('시안: 행 클릭으로 기존 완료 처리를 호출할 위치입니다. 완료 해제 확인·증빙 필수 조건·즉시 저장은 제품의 기존 동작을 유지합니다. 여기서는 저장하지 않습니다.')

    def confirm_delivery(self,r):
        self.confirmation_count=getattr(self,'confirmation_count',0)+1
        self.hint(('배송·수령 완료를 해제할까요? 이전 처리 이력은 보존합니다.' if r['delivered'] else '실제로 배송·수령이 완료된 것을 확인했나요?\n배차·증빙·체크리스트는 자동 변경하지 않습니다.')+'\n\n시안에서는 확인 후에도 실제 저장하지 않습니다.')

    def hint(self,text):self.notice.setText(text)

    def show_request(self):
        from PySide6.QtWidgets import QDialog, QPlainTextEdit
        d=QDialog(self);d.setWindowTitle('파레트 전표 지시 · 요청문 검토 시안')
        area=self.screen().availableGeometry();d.resize(min(820,area.width()-40),min(610,area.height()-50))
        layout=QVBoxLayout(d);layout.addWidget(label('원문과 전달 후보를 구분합니다. 파레트 출고 수량은 별도 확인값입니다.','section'))
        body=QWidget();body_layout=QVBoxLayout(body);body_layout.setContentsMargins(0,0,0,0)
        for source,candidate in [('파레트 전표 전달 필요','파레트 전표 전달 필요'),('파레트 전표','파레트 전표 관련 지시 확인 필요'),('파레트 전표 ?장 (OCR 불확실)','정확한 원문 확인 필요 · 숫자·행동 자동 확정 없음')]:
            body_layout.addWidget(label('원문: '+source+'\n검토 표시: '+candidate,'warning'))
        body_layout.addWidget(label('기존 생성 초안 / 수기 수정본 분리 유지 · 후보는 직접 검토 후 반영 · 수기 수정본 자동 덮어쓰기 없음'))
        text=QPlainTextEdit('특이사항 : 파레트 전표 전달 필요\n\n[합성 초안 예시 — 실제 저장/복사 연결 없음]');text.setReadOnly(True);text.setMinimumHeight(90);body_layout.addWidget(text,1)
        layout.addWidget(scroll(body),1)
        b=button('선택한 요청문 복사 · 시안');b.setEnabled(False);layout.addWidget(b)
        layout.addWidget(button('닫기',d.reject));d.exec()

    def choose_pane(self,index):
        self.compact_stack.setCurrentIndex(index);self.detail_tab.setChecked(index==0);self.work_tab.setChecked(index==1)

    def responsive(self):
        compact=self.width()<1220;tiny=self.width()<820
        if compact!=self.compact or self.compact_stack.count()==0:
            if compact:
                self.compact_stack.addWidget(self.center_scroll);self.compact_stack.addWidget(self.work_scroll)
            else:
                self.content_split.addWidget(self.center_scroll);self.content_split.addWidget(self.work_scroll)
                self.center_scroll.show();self.work_scroll.show()
                self.content_split.setSizes([950,400])
            self.compact=compact
        self.tab_bar.setVisible(compact);self.compact_stack.setVisible(compact);self.content_split.setVisible(not compact)
        if compact:self.choose_pane(self.compact_stack.currentIndex())
        if hasattr(self,'work_intro'):
            self.work_intro.setVisible(not compact);self.delivery_explainer.setVisible(not compact)
        self.left.setVisible(not tiny);self.compact_picker.setVisible(tiny);self.tiny=tiny
        cols=3 if tiny else 6
        for i,b in enumerate(self.card_buttons.values()):self.card_grid.addWidget(b,i//cols,i%cols)
        self.title.setVisible(self.height()>=650)

    def resizeEvent(self,event):super().resizeEvent(event);self.responsive()


def main():
    p=argparse.ArgumentParser();p.add_argument('--theme',choices=COLORS,default='dark');p.add_argument('--scene',default='normal',choices=('normal','proof','visit','unknown','long','legacy'))
    args=p.parse_args();app=QApplication(sys.argv);app.setStyle('Fusion');w=Preview(args.theme,args.scene)
    w.resize(1600,900);w.show();sys.exit(app.exec())


if __name__=='__main__':main()
