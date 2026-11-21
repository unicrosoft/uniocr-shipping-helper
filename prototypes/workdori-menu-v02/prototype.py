"""Menu v0.2 UI prototype: pure Qt and synthetic in-memory display state only."""
import argparse
import calendar
from datetime import date
from pathlib import Path
import sys
# Shared presentation package; no product modules are imported.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt,QDate,QTimer,QPoint
from PySide6.QtGui import QColor,QFont,QFontDatabase,QPainter,QPen
from PySide6.QtWidgets import (QApplication,QWidget,QMainWindow,QFrame,QLabel,QPushButton,QVBoxLayout,
    QHBoxLayout,QGridLayout,QStackedWidget,QTabWidget,QTableWidget,QTableWidgetItem,QHeaderView,
    QAbstractItemView,QLineEdit,QPlainTextEdit,QComboBox,QCheckBox,QRadioButton,QDateEdit,
    QScrollArea,QDialog,QDialogButtonBox,QSizePolicy,QStyledItemDelegate,QStyle)
from model import TODAY,NAVIGATION,DETAIL_TABS,SHIPMENTS,EXAMPLE_SHIPMENT,EVENTS,TASKS
from theme import stylesheet,PALETTES













from workdori_ui.primitives import label,button,module_button,row,box,column,scroll,fields
from workdori_ui.primitives import table as _parts_table,date_edit as _parts_date

def table(headers,values,*,height=62):
    # Legacy fixture colors remain owned by this older review screen.
    return _parts_table(headers,values,height=height,delegate_factory=WarningDelegate)

def date_edit(value=TODAY):
    # The screen supplies its own default date; common parts never invent one.
    return _parts_date(value)


class WarningDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        warning=index.data(Qt.ItemDataRole.UserRole)=='aj-adjusted'
        brush=index.data(Qt.ItemDataRole.BackgroundRole)
        if brush is None:
            super().paint(painter,option,index);return
        owner=option.widget
        while owner is not None and not isinstance(owner,DesignSurface):owner=owner.parentWidget()
        p=PALETTES[owner.theme if owner is not None else 'dark']
        painter.save();painter.fillRect(option.rect,QColor(p['surface']));painter.fillRect(option.rect,brush)
        painter.setFont(option.font);painter.setPen(QColor(p['text']))
        painter.drawText(option.rect.adjusted(10,4,-8,-4),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft|Qt.TextFlag.TextWordWrap,str(index.data() or ''))
        if option.state & QStyle.StateFlag.State_Selected:
            painter.setPen(QPen(QColor(p['blue']),2));painter.drawRect(option.rect.adjusted(1,1,-1,-1))
        painter.restore()








class UnsavedDialog(QDialog):
    def __init__(self,parent,*,fail_save=False):
        super().__init__(parent);self.setWindowTitle('변경 사항 확인');self.choice=None;self.resize(720,290)
        v=QVBoxLayout(self);v.setContentsMargins(28,28,28,28);v.setSpacing(22)
        v.addWidget(label('저장하지 않은 변경 사항이 있습니다.','section'))
        v.addWidget(label('변경 내용을 저장하고 이동할까요? 저장하지 않고 이동해도 기존 저장 기록은 삭제되지 않습니다.'))
        self.error=label('');v.addWidget(self.error)
        actions=row(button('계속 편집',lambda:self.pick('continue')),
                    button('저장하지 않고 이동',lambda:self.pick('discard')),
                    button('저장하고 이동',lambda:self.pick('save'),primary=True))
        v.addStretch();v.addWidget(actions)
    def pick(self,value):self.choice=value;self.accept()


class DesignSurface(QWidget):
    """A fixed 1920x1080 reference canvas, independent of the product."""
    def __init__(self,theme='dark'):
        super().__init__();self.setObjectName('surface');self.setFixedSize(1920,1080)
        self.theme=theme;self.current_nav='홈';self.pages={};self.editor_dirty=False;self.fail_save=False;self.empty_scene=False
        self.saved_previews={};self.active_editor=None;self.leave_dialog=None;self.pending_action=None
        self.month=(TODAY.year,TODAY.month);self.linked=False;self.selected_record=EXAMPLE_SHIPMENT;self.shipping_snapshot=None
        self.editor_return=None;self.closing_return=False
        outer=QHBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        sidebar=QFrame();sidebar.setObjectName('sidebar');sidebar.setFixedWidth(224)
        nav=QVBoxLayout(sidebar);nav.setContentsMargins(16,30,16,22);nav.setSpacing(10)
        brand=label('W  업무돌이','section');nav.addWidget(brand);nav.addSpacing(28);self.nav_buttons={}
        for title in NAVIGATION:
            b=module_button(title,lambda checked=False,t=title:self.navigate(t));self.nav_buttons[title]=b;nav.addWidget(b)
        nav.addStretch();settings=module_button('설정',lambda:self.navigate('설정'))
        self.nav_buttons['설정']=settings;nav.addWidget(settings);nav.addWidget(label('로컬 업무 공간','muted'));outer.addWidget(sidebar)
        main=QWidget();v=QVBoxLayout(main);v.setContentsMargins(30,20,30,12);v.setSpacing(14)
        self.page_title=label('홈','title');head=row(self.page_title,stretch=True)
        user=label('김업무 · 합성 사용자','muted');user.setFixedWidth(260);user.setWordWrap(False);user.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
        head.layout().addWidget(user);v.addWidget(head)
        self.stack=QStackedWidget();self.stack.setMinimumSize(0,0);v.addWidget(self.stack,1)
        v.addWidget(label('UI 시제품 v0.2  ·  합성 자료  ·  실제 저장·OCR·외부 연동 없음  ·  기준 화면 1920 × 1080','muted'))
        outer.addWidget(main,1);self.set_theme(theme);self.navigate('홈')

    def set_theme(self,theme):
        self.theme=theme;self.setStyleSheet(stylesheet(theme))
        if hasattr(self,'month_table'):self.refresh_lists()

    def navigate(self,key,*,force=False):
        if self.editor_dirty and not force:
            self.ask_leave(lambda:self.navigate(key,force=True));return
        if force and self.active_editor is not None:
            old=self.active_editor;self.stack.removeWidget(old);old.deleteLater();self.active_editor=None
        if key not in self.pages:
            factories={'홈':self.home,'출고':self.shipping,'문서 인식':self.documents,'파레트':self.pallets,
                       '마감·정산':self.closing,'일정·업무':self.work,'기준정보':self.masters,'설정':self.settings}
            self.pages[key]=factories[key]();self.stack.addWidget(self.pages[key])
        self.current_nav=key;self.page_title.setText(key);self.stack.setCurrentWidget(self.pages[key]);self.active_editor=None
        for title,b in self.nav_buttons.items():b.setChecked(title==key)

    def ask_leave(self,action):
        if self.leave_dialog is not None:return
        self.pending_action=action;d=UnsavedDialog(self);self.leave_dialog=d
        def done(*_):
            choice=d.choice;self.leave_dialog=None;d.deleteLater()
            if choice=='save' and not self.save_editor(move=False):return
            if choice in ('save','discard'):
                self.editor_dirty=False;pending=self.pending_action;self.pending_action=None;pending()
        d.finished.connect(done);d.open()

    def tabs(self,names,builders):
        tabs=QTabWidget();tabs.setDocumentMode(True);tabs.tabBar().setDrawBase(False)
        for name,build in zip(names,builders):tabs.addTab(build(),name)
        return tabs

    def home(self):
        today=label('오늘  2026.11.19  목요일','muted')
        today_panel,left=box('오늘 출고');left.addWidget(label('선택하면 해당 출고의 상세로 이동합니다.','muted'))
        rows=[(r['time'],('★ ' if r['urgent'] else '')+r['customer'],r['place'],r['state']) for r in SHIPMENTS if r['day']==TODAY]
        self.home_shipments=table(('시간','거래처','납품지','현재 상태'),rows,height=78)
        self.home_shipments.cellClicked.connect(lambda r,c:self.open_home_shipment(r));left.addWidget(self.home_shipments,1)
        proof,right_top=box('증빙 확인');right_top.addWidget(label('첨부와 내용 확인이 필요한 출고','muted'))
        proof_table=table(('출고','확인할 내용'),(('합성 거래처 C','인수증 미첨부'),('합성 거래처 B','OCR 내용 확인 필요')),height=90)
        proof_table.cellClicked.connect(lambda *_:self.open_shipping_tab(2));right_top.addWidget(proof_table,1)
        agenda,right_bottom=box('오늘 일정')
        for text in EVENTS[:3]:
            b=button(text,lambda:self.navigate('일정·업무'));b.setMinimumHeight(55);right_bottom.addWidget(b)
        right_bottom.addStretch()
        right,rv=column(proof,agenda);rv.setStretch(0,1);rv.setStretch(1,1)
        content=QWidget();h=QHBoxLayout(content);h.setContentsMargins(0,0,0,0);h.setSpacing(22);h.addWidget(today_panel,5);h.addWidget(right,3)
        page,v=column(today,content);v.setStretch(1,1);return page

    def open_home_shipment(self,index):
        choices=[i for i,r in enumerate(SHIPMENTS) if r['day']==TODAY]
        self.navigate('출고');self.show_shipment(choices[index])

    def shipping(self):
        self.shipping_tabs=self.tabs(('출고 조회','배차 현황','증빙 검수'),(self.shipment_lists,self.dispatch_view,self.proof_view))
        return self.shipping_tabs

    def open_shipping_tab(self,index):
        self.navigate('출고');self.shipping_tabs.setCurrentIndex(index)

    def shipment_lists(self):
        page,v=column();conditions=QWidget();g=QHBoxLayout(conditions);g.setContentsMargins(0,0,0,0);g.setSpacing(12)
        self.search=QLineEdit();self.search.setPlaceholderText('거래처·장소 검색');self.search.setAccessibleName('공통 검색어')
        self.customer_filter=QComboBox();self.customer_filter.addItems(('전체 거래처',*sorted({r['customer'] for r in SHIPMENTS})))
        self.state_filter=QComboBox();self.state_filter.addItems(('전체 진행 상태','배차 확인','상차 예정','방문출고','증빙 확인 필요','완료'))
        for caption,w in (('공통 조건',self.search),('거래처',self.customer_filter),('진행 상태',self.state_filter)):
            g.addWidget(label(caption,'muted'));g.addWidget(w,2 if w is self.search else 1)
        g.addWidget(button('기존 조회 조건',enabled=False));v.addWidget(conditions)
        self.sync=QCheckBox('연동해서 보기');self.sync.setChecked(False)
        self.sync_note=label('두 목록에 같은 조회 조건을 적용합니다.','muted')
        self.sync_note.setMinimumWidth(500)
        actions=row(button('＋ 출고 등록',lambda:self.open_editor('출고 등록'),primary=True),self.sync,self.sync_note,stretch=True);v.addWidget(actions)
        body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(22)
        month,ml=box('월별 전체 출고');self.month_title=label('2026년 11월','section')
        self.month_prev=button('‹ 이전 달',lambda:self.move_month(-1));self.month_next=button('다음 달 ›',lambda:self.move_month(1));self.month_today=button('이번 달',self.current_month)
        ml.addWidget(row(self.month_prev,self.month_title,self.month_next,self.month_today))
        self.month_range=label('','muted');ml.addWidget(self.month_range)
        self.month_table=table(('출고일','거래처·납품지','시간·상태'),[]);self.month_table.setAccessibleName('월별 전체 출고 목록')
        self.month_table.cellClicked.connect(lambda r,c:self.select_list_record(self.month_table,r));ml.addWidget(self.month_table,1)
        self.right_stack=QStackedWidget();day,dl=box('일별 출고')
        self.day_input=date_edit();self.day_input.setAccessibleName('일별 선택 날짜')
        self.day_input.dateChanged.connect(self.day_changed)
        dl.addWidget(row(self.day_input,button('‹ 이전 날',lambda:self.day_input.setDate(self.day_input.date().addDays(-1))),button('다음 날 ›',lambda:self.day_input.setDate(self.day_input.date().addDays(1))),button('오늘',lambda:self.day_input.setDate(QDate(2026,11,19)))))
        self.day_range=label('','muted');dl.addWidget(self.day_range)
        self.day_table=table(('시간','거래처·납품지','진행 상태'),[]);self.day_table.setAccessibleName('일별 출고 목록')
        self.day_table.cellClicked.connect(lambda r,c:self.select_list_record(self.day_table,r));dl.addWidget(self.day_table,1)
        self.right_stack.addWidget(day);self.right_stack.addWidget(self.detail_page());h.addWidget(month,5);h.addWidget(self.right_stack,4);v.addWidget(body,1)
        self.search.textChanged.connect(self.refresh_lists);self.customer_filter.currentIndexChanged.connect(self.refresh_lists);self.state_filter.currentIndexChanged.connect(self.refresh_lists)
        self.sync.toggled.connect(self.sync_changed);self.refresh_lists();return page

    def current_month(self):
        if self.linked:return
        self.month=(2026,11);self.refresh_lists()
    def move_month(self,offset):
        if self.linked:return  # Demo only: manual precedence remains undecided.
        y,m=self.month;index=y*12+m-1+offset;self.month=(index//12,index%12+1);self.refresh_lists()
    def day_changed(self,value):
        if self.linked:self.month=(value.year(),value.month())
        self.right_stack.setCurrentIndex(0);self.refresh_lists();self.day_table.verticalScrollBar().setValue(0)
    def sync_changed(self,value):
        self.linked=value
        self.month=(self.day_input.date().year(),self.day_input.date().month()) if value else (2026,11)
        for b in (self.month_prev,self.month_next,self.month_today):b.setEnabled(not value)
        self.sync_note.setText('연동 중 수동 월 이동: 우선순위 미확정으로 데모 조작 보류' if value else '두 목록에 같은 조회 조건을 적용합니다.')
        self.refresh_lists()

    def refresh_lists(self,*_):
        def match(r):
            return (not self.empty_scene and self.search.text().strip() in r['customer']+' '+r['place']
                and (self.customer_filter.currentIndex()==0 or self.customer_filter.currentText()==r['customer'])
                and (self.state_filter.currentIndex()==0 or self.state_filter.currentText()==r['state']))
        day=self.day_input.date().toPython();monthly=[i for i,r in enumerate(SHIPMENTS) if (r['day'].year,r['day'].month)==self.month and match(r)]
        daily=[i for i,r in enumerate(SHIPMENTS) if r['day']==day and match(r)]
        for t,indices,monthly_view in ((self.month_table,monthly,True),(self.day_table,daily,False)):
            t.setRowCount(len(indices))
            for row_index,i in enumerate(indices):
                r=SHIPMENTS[i];name=('★ ' if r['urgent'] else '')+r['customer']+'\n'+r['place']
                values=(r['day'].strftime('%m.%d'),name,r['time']+'\n'+r['state']) if monthly_view else (r['time'],name,r['state'])
                for j,text in enumerate(values):
                    item=QTableWidgetItem(text);item.setData(Qt.ItemDataRole.UserRole,i);item.setToolTip(text)
                    if r['state']=='증빙 확인 필요':item.setBackground(QColor(PALETTES[self.theme]['warning']))
                    elif r['state']=='완료':item.setBackground(QColor(PALETTES[self.theme]['complete']))
                    t.setItem(row_index,j,item)
            t.verticalHeader().setDefaultSectionSize(88)
        self.month_title.setText(f'{self.month[0]}년 {self.month[1]}월')
        self.month_range.setText(f'{self.month[0]}.{self.month[1]:02d} 전체 · {len(monthly)}건'+(' · 조회 결과 없음' if not monthly else ''))
        self.day_range.setText(day.strftime('%Y.%m.%d')+f' · {len(daily)}건'+(' · 조회 결과 없음' if not daily else ''))

    def select_list_record(self,t,r):
        item=t.item(r,0)
        if item:self.show_shipment(item.data(Qt.ItemDataRole.UserRole))
    def show_shipment(self,index):
        self.shipping_snapshot=(self.day_input.date(),self.month_table.verticalScrollBar().value(),self.day_table.verticalScrollBar().value())
        self.selected_record=index;r=SHIPMENTS[index];self.detail_customer.setText(('★ ' if r['urgent'] else '')+r['customer'])
        self.detail_place.setText(r['place']+'  ·  '+r['day'].strftime('%Y.%m.%d')+' '+r['time'])
        self.detail_quantity.setText(r['quantity']);self.detail_tabs.setCurrentIndex(0);self.right_stack.setCurrentIndex(1)
    def back_to_lists(self):
        self.right_stack.setCurrentIndex(0)
        if self.shipping_snapshot:
            _,a,b=self.shipping_snapshot;self.month_table.verticalScrollBar().setValue(a);self.day_table.verticalScrollBar().setValue(b)

    def detail_page(self):
        panel,v=box();v.addWidget(row(button('‹ 목록으로',self.back_to_lists),button('수정',lambda:self.open_editor('출고 수정')),stretch=True))
        self.detail_customer=label('합성 거래처 A','hero');self.detail_place=label('사천 물류센터 · 2026.11.19 09:00','muted')
        v.addWidget(self.detail_customer);v.addWidget(self.detail_place)
        self.detail_tabs=QTabWidget();self.detail_tabs.setDocumentMode(True);self.detail_tabs.tabBar().setDrawBase(False)
        overview,ov=column(label('개요','section'))
        ov.addWidget(label('특이사항','muted'));ov.addWidget(label('도착 전 담당자 연락\n파레트 전표 전달 필요\n지게차 상차 · 바코드 혼입 주의','warning'))
        info,_=fields((('상차','충북 음성군 합성로 1\n2026.11.19 09:00'),('하차','강원 가상시 사천로 20\n날짜·시간 확인 필요'),('담당자','합성 담당자'),('연락처','010-0000-0000')));ov.addWidget(info)
        self.detail_quantity=label('파레트 1개 + 25박스 (총 65박스)','section');ov.addWidget(self.detail_quantity)
        ov.addWidget(label('종이컵류 · 용차 · 5톤 카고','muted'));ov.addStretch();self.detail_tabs.addTab(scroll(overview),'개요')
        item_page,iv=column(label('품목별 수량과 금액','section'));iv.addWidget(table(('품목','규격','박스','박스당 단가','합계'),(('합성 종이컵','6.5온스','65','거래처 적용 단가','합성 금액 예시'))),1)
        iv.addWidget(label('표시 금액은 합성 예시입니다. 계산·단가 적용은 실제로 연결하지 않았습니다.','muted'));self.detail_tabs.addTab(item_page,'품목·금액')
        self.detail_tabs.addTab(self.dispatch_view(),'배차');self.detail_tabs.addTab(self.proof_view(compact=True),'증빙')
        work,wv=column(label('업무 처리','section'))
        for i,title in enumerate(('출고요청서 공유','물품 및 수량 확인','배차 접수','영수증 처리','전표 마감')):
            cb=QCheckBox(title+('   ·  완료' if i<2 else '   ·  미완료'));cb.setChecked(i<2);cb.setEnabled(False);wv.addWidget(cb)
        wv.addWidget(button('배송 완료 확인',enabled=False));wv.addWidget(label('배송·증빙·전표 업무는 각자 확인합니다. 화면 선택으로 완료되지 않습니다.','muted'));wv.addStretch();self.detail_tabs.addTab(scroll(work),'업무 처리')
        history,hv=column(label('변경 이력 · 조회 전용','section'));hv.addWidget(table(('시각','사용자','작업','변경 전 → 후'),(('11.19 08:40','합성 사용자','요청서 검수','하차지 미정 → 합성 납품지'),('11.19 08:20','합성 사용자','등록','새 합성 출고'))),1);self.detail_tabs.addTab(history,'변경 이력')
        v.addWidget(self.detail_tabs,1);return panel

    def dispatch_view(self):
        page,v=column(label('배차 현황','section'),label('같은 출고의 상세 배차 탭과 연결되는 위치입니다.','muted'))
        v.addWidget(table(('출고','상차','배차 접수','기사·차량','확정 운임'),(('합성 거래처 A','11.19 09:00','미접수','미정','미정'),('합성 거래처 E','11.19 11:30','접수','합성 기사 · 5톤','과거 기록과 별도'))),1)
        v.addWidget(label('제이엘 요청문','section'))
        drafts=QWidget();h=QHBoxLayout(drafts);h.setContentsMargins(0,0,0,0)
        for title,text in (('생성 초안','상차: 음성 합성 상차지\n하차: 사천 합성 납품지\n차량: 5톤 카고\n파레트 전표 전달 필요'),('수기 수정본','기사님, 도착 전 연락 부탁드립니다.\n\n생성 초안과 별도 보관하는 문구 예시입니다.')):
            group,g=box(title);edit=QPlainTextEdit(text);edit.setReadOnly(True);g.addWidget(edit,1);h.addWidget(group)
        v.addWidget(drafts,2);v.addWidget(row(button('과거 운임 비교',enabled=False),button('요청문 검수·복사',enabled=False),button('기사·확정 운임 입력',enabled=False),stretch=True));return page

    def proof_view(self,compact=False):
        page,v=column(label('증빙 검수','section'),label('내용 확인 저장 / 업무 완료 / 다음 출고는 별도 조작입니다.','muted'))
        v.addWidget(table(('출고','필요한 증빙','현재 상태'),(('합성 거래처 C','인수증 또는 명세서','미첨부'),('합성 거래처 B','파레트 전표','OCR 확인 필요'),('합성 거래처 A','거래명세서','내용 확인 대기'))),1)
        original,ov=box('선택 증빙 · 원문과 OCR 대조')
        ov.addWidget(label('증빙 원문 예시\n\n합성 거래명세서\n품목: 합성 종이컵\n수량: 65박스'))
        ov.addWidget(label('OCR 후보 / 출고 기록 / 사용자 확인은 구분하여 표시합니다.','muted'))
        if not compact:ov.addWidget(QPlainTextEdit('검수 메모 예시'))
        v.addWidget(original,2)
        v.addWidget(row(button('증빙 첨부·관리',enabled=False),button('최신 자료로 재검수',enabled=False),stretch=True))
        v.addWidget(row(button('내용 확인 저장',enabled=False),button('영수증 처리 완료',enabled=False),button('‹ 이전 출고',enabled=False),button('다음 출고 ›',enabled=False)));return page

    def open_editor(self,kind):
        self.editor_return=self.stack.currentWidget();self.editor_kind=kind;self.page_title.setText(kind)
        page,v=column(label('본문 전체를 사용하는 '+kind,'section'),label('합성 입력 화면입니다. 저장 예시는 이 실행의 메모리에서만 유지됩니다.','muted'))
        form,fl=column();self.editor_inputs={}
        if kind.startswith('출고'):
            values=(('거래처','합성 거래처 A'),('장소','사천 물류센터'),('출고일','2026.11.19'),('상차지','충북 음성군 합성로 1'),('담당자','합성 담당자'),('연락처','010-0000-0000'),('상차 예정일시','확인 필요'),('하차 예정일시','미정'))
        elif kind.startswith('AJ'):
            values=(('전표 번호','AJ-합성-001'),('발송일','2026.11.19'),('도착일','2026.11.20'),('이동 방향','출고 · 저장 전 확인'),('발송처 회사명','현대크린상사 · 합성 예시'),('발송처 담당자·연락처','합성 담당자 / 010-0000-0000'),('도착처 회사명','합성 거래처 A'),('도착처 담당자·연락처','합성 수령인 / 010-0000-0000'),('운송회사','합성 운송사'),('차량번호','합성 0000'),('운송 담당자','합성 기사'),('운송 연락처','010-0000-0000'),('파레트 유형','아주파레트'),('수량','12'),('품목','합성 종이컵'),('비고 · 선택',''))
        elif kind.startswith('제품'):
            values=(('제품명','합성 종이컵 A'),('규격','6.5온스'),('박스당 제품 수량','500'),('적재 기준','저장 전 확인'))
        else:
            values=(('거래처명','합성 거래처 A'),('사업자번호','000-00-00000'),('장소명','사천 물류센터'),('주소','강원 가상시 사천로 20'),('담당자','합성 담당자'),('연락처','010-0000-0000'))
        if kind.startswith('AJ'):
            fl.addWidget(row(button('스캔 이미지 선택',enabled=False),label('합성 인식 결과 입력 예시 · 비고 외 전 항목 필수','muted'),stretch=True))
        saved=self.saved_previews.get(kind,{})
        values=tuple((k,saved.get(k,value)) for k,value in values);grid,self.editor_inputs=fields(values,editable=True)
        fl.addWidget(grid)
        if kind.startswith('출고'):
            fl.addWidget(label('품목과 금액','section'));fl.addWidget(table(('품목','박스 수','박스당 단가','공급가액·부가세·합계'),(('합성 종이컵 A','65','거래처 적용 단가','합성 금액 예시'),)),1)
            extra_values=(('파레트 수','1'),('나머지 박스 수','25'),('박스당 적용 단가','확인 필요'),('출고 회사','지우 · 합성 예시'),('출고 유형','일반 출고 / 방문출고'),('자차·용차','용차'),('기사명','미정'),('차량 조건','5톤 카고'))
            transport,extra=fields(tuple((k,saved.get(k,value)) for k,value in extra_values),editable=True)
            self.editor_inputs.update(extra);fl.addWidget(transport)
            fl.addWidget(label('출고 총계  파레트 1개 + 25박스 (총 65박스)','section'))
            fl.addWidget(label('파레트 수 · 나머지 박스 수 · 적용 단가는 저장 전 수정하는 입력으로 설계합니다.','muted'))
            fl.addWidget(row(button('제품 라벨 계산',enabled=False),button('품목 추가',enabled=False),stretch=True))
            fl.addWidget(label('기존 일정·운송 조건·품목별 비고·원문 연결은 정식 연결 단계에서 보존해야 합니다.','muted'))
        fl.addStretch();v.addWidget(scroll(form),1);self.editor_error=label('','warning');self.editor_error.hide();v.addWidget(self.editor_error)
        v.addWidget(row(label('변경 없음','muted'),stretch=True));self.editor_dirty_label=v.itemAt(v.count()-1).widget().layout().itemAt(0).widget()
        if kind.startswith('AJ'):
            v.addWidget(label('해당 정보로 입력하시겠습니까?','section'))
            edit=button('돌아가 수정',lambda:next(iter(self.editor_inputs.values())).setFocus())
            actions=row(button('목록으로',self.cancel_editor),edit,button('확인 후 저장',self.save_editor,primary=True))
        else:actions=row(button('취소',self.cancel_editor),button('저장',self.save_editor,primary=True))
        actions.layout().insertStretch(0,1);v.addWidget(actions)
        self.editor_dirty=False
        for w in self.editor_inputs.values():w.textEdited.connect(self.mark_dirty)
        self.active_editor=page;self.stack.addWidget(page);self.stack.setCurrentWidget(page)

    def mark_dirty(self,*_):
        self.editor_dirty=True;self.editor_dirty_label.setText('미저장 변경 있음')
    def cancel_editor(self):
        if self.editor_dirty:self.ask_leave(self.return_editor)
        else:self.return_editor()
    def return_editor(self):
        old=self.active_editor;self.stack.setCurrentWidget(self.editor_return);self.page_title.setText(self.current_nav);self.active_editor=None
        if old:self.stack.removeWidget(old);old.deleteLater()
        self.editor_dirty=False
    def save_editor(self,checked=False,*,move=True):
        if self.fail_save:
            self.editor_error.setText('저장 실패 예시 · 입력을 유지했습니다. 이동하지 않았습니다.');self.editor_error.show();return False
        self.saved_previews[self.editor_kind]={k:w.text() for k,w in self.editor_inputs.items()};self.editor_dirty=False
        if move:self.return_editor()
        return True

    def documents(self):
        return self.tabs(('UniOCR','요청서 검수'),(lambda:self.document_pane(False),lambda:self.document_pane(True)))
    def document_pane(self,review):
        page,v=column(row(button('파일 열기',enabled=False),button('영역 재인식',enabled=False),button('원문 크게 보기',enabled=False),stretch=True))
        content=QWidget();h=QHBoxLayout(content);h.setContentsMargins(0,0,0,0);h.setSpacing(22)
        source,sv=box('원본 요청서 · 합성 이미지 예시');paper=QLabel('생산 / 출고요청서\n\n거래처  합성 거래처 A\n\n품목명             규격           수량\n합성 종이컵 A       6.5온스        65박스\n\n출고일  11/19\n\n주의사항\n도착 전 연락\n파레트 전표 전달 필요')
        paper.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft);paper.setStyleSheet('background: #FFFFFF; color: #202735; padding: 38px; font-size: 24px;');sv.addWidget(paper,1);h.addWidget(source,5)
        target,tv=box('추출 후보와 검수 입력' if review else 'OCR 원문 / 선택한 글자 미리보기')
        tv.addWidget(label('원문과 수정 입력을 분리합니다.','muted'))
        grid,_=fields((('거래처','합성 거래처 A'),('하차지','선택 원문을 직접 지정'),('상차일','확인 필요'),('하차일','미정'),('품목','합성 종이컵 A'),('수량','65 박스')),editable=review);tv.addWidget(grid)
        tv.addWidget(label('날짜 판단 근거','section'));tv.addWidget(label('연도·일정의 의미는 확인 필요\n출고일 범위로 상차·하차를 임의 확정하지 않음','warning'))
        tv.addWidget(button('원본에서 하차지 지정',enabled=False));tv.addStretch();h.addWidget(target,4);v.addWidget(content,1)
        v.addWidget(row(button('검수한 내용으로 출고 등록',enabled=False),button('원문 복사',enabled=False),stretch=True));return page

    def pallets(self):
        return self.tabs(('AJ 전표','KPP 잔량·이동'),(self.aj,self.kpp))
    def aj(self):
        page,v=column(row(label('AJ 전표','section'),button('＋ AJ 전표 등록',lambda:self.open_editor('AJ 전표 등록'),primary=True),stretch=True))
        v.addWidget(label('전표 기재·사용자 확인·실제 출고·마감은 구분하여 표시합니다.','muted'))
        t=table(('전표','연결 출고','유형·수량','수량 대조','마감 확인'),(('합성 AJ-001','합성 거래처 A','아주 · 12판','수정 수량 · 확인 필요','마감 확인 필요'),('합성 AJ-002','합성 거래처 E','아주 · 3판','수량 확인 완료','미마감')))
        self.orange_row(t,0);v.addWidget(t,1);v.addWidget(label('수량 수정 행 · 주황색 40% 표시 예시','muted'))
        v.addWidget(row(button('선택 전표 수정',lambda:self.open_editor('AJ 전표 수정')),button('수량 대조 확인 완료',enabled=False),button('변경 이력',enabled=False),stretch=True));return page
    def orange_row(self,t,r):
        t.setItemDelegate(WarningDelegate(t))
        for col in range(t.columnCount()):
            item=t.item(r,col);item.setBackground(QColor(244,151,67,102));item.setData(Qt.ItemDataRole.UserRole,'aj-adjusted')
    def kpp(self):
        customer=QComboBox();customer.addItems(('합성 거래처 A · 전체 장소','납품지 1','납품지 2'))
        page,v=column(row(label('거래처·장소', 'muted'),customer,label('조회 기준일','muted'),date_edit(),button('출고·회수 등록',enabled=False),stretch=True))
        summary,sv=box('합성 거래처 A · 전체 미회수 30장');sv.addWidget(label('납품지 1  12장     /     납품지 2  18장','section'));v.addWidget(summary)
        v.addWidget(label('장소별 잔량과 이동 내역','section'))
        v.addWidget(table(('날짜','장소','출고·회수','장수','사용자'),(('2026.11.01','납품지 1','기초 잔량','10장','합성 사용자'),('2026.11.12','납품지 1','출고','5장','합성 사용자'),('2026.11.19','납품지 1','회수','3장','합성 사용자'))),1)
        v.addWidget(row(button('기초 잔량 입력',enabled=False),button('선택 기록 수정',enabled=False),button('변경 이력',enabled=False),stretch=True));return page

    def closing(self):
        page,v=column(label('판매 · 운송비 · AJ 파레트 함께 조회','section'))
        v.addWidget(row(label('공통 기간','muted'),date_edit(date(2026,11,1)),label('~'),date_edit(date(2026,11,30)),label('기준: 실제 출고일','muted'),button('조회',enabled=False),stretch=True))
        columns=QWidget();h=QHBoxLayout(columns);h.setContentsMargins(0,0,0,0);h.setSpacing(20);self.closing_panels=[];self.closing_totals=[];self.closing_tables=[]
        for kind in ('판매','운송비','AJ 파레트'):
            panel,p=box(kind)
            if kind=='판매':headers=('거래처·품목','박스','합계');values=[('합성 거래처 A · 종이컵','65','금액 예시'),('합성 거래처 B · 상조','40','금액 예시')]
            elif kind=='운송비':headers=('운송사','배송 건','확정 운임');values=[('제이엘','합성 출고 A','160,000원'),('고쏙','합성 출고 B','180,000원')]
            else:headers=('연결 출고','수량','확인 상태');values=[('합성 출고 A','12판','마감 확인 필요'),('합성 출고 B','3판','수량 확인 완료')]
            values=[(items[0]+f' {i+1:02d}',*items[1:]) for i in range(13) for items in values]
            data=table(headers,values,height=74);self.closing_tables.append(data)
            if kind=='AJ 파레트':self.orange_row(data,0)
            data.cellClicked.connect(lambda *_:self.open_closing_detail());p.addWidget(data,1)
            if kind=='AJ 파레트':p.addWidget(row(button('마감 확인 완료',enabled=False),button('마감',enabled=False),button('마감 해제',enabled=False)))
            total,tv=box(kind+' 총계');tv.addWidget(label({'판매':'공급가액 · 부가세 · 판매 합계\n표시용 합성 금액','운송비':'제이엘 2,080,000원 / 고쏙 2,340,000원\n배송 금액 합계 4,420,000원','AJ 파레트':'전표 수량 합계 195판\n확인·마감 상태 별도'}[kind],'section'))
            p.addWidget(total);self.closing_totals.append(total);self.closing_panels.append(panel);h.addWidget(panel,1)
        v.addWidget(columns,1);return page
    def open_closing_detail(self):
        self.closing_return=True;self.navigate('출고');self.show_shipment(EXAMPLE_SHIPMENT)
        self.detail_place.setText(self.detail_place.text()+'\n마감 조회에서 열림 · 마감으로 복귀 가능')
        if not hasattr(self,'closing_back'):
            self.closing_back=button('‹ 마감 조회로 복귀',lambda:self.navigate('마감·정산'));self.right_stack.widget(1).layout().insertWidget(0,self.closing_back)

    def work(self):
        return self.tabs(('달력·할 일','업무일지'),(self.calendar_todo,self.journal))
    def calendar_todo(self):
        page=QWidget();h=QHBoxLayout(page);h.setContentsMargins(0,0,0,0);h.setSpacing(22)
        cal,v=box('달력');cal.setMinimumWidth(0)
        v.addWidget(row(date_edit(),button('오늘',enabled=False),button('일정 등록',enabled=False),stretch=True))
        self.calendar_views=self.tabs(('월','주','일'),(self.month_calendar,self.week_calendar,self.day_calendar));v.addWidget(self.calendar_views,1)
        todo,tv=box('할 일');todo.setMinimumWidth(0)
        tv.addWidget(row(QLineEdit(),button('추가',enabled=False)))
        for i,title in enumerate(TASKS):
            cb=QCheckBox(title);cb.setChecked(i==3);tv.addWidget(cb);tv.addWidget(row(button('수정',enabled=False),button('삭제',enabled=False),stretch=True))
        tv.addStretch();tv.addWidget(label('완료 여부와 일정 회차는 별도로 관리합니다.','muted'))
        h.addWidget(cal,2);h.addWidget(todo,1);self.calendar_region=cal;self.todo_region=todo;return page
    def month_calendar(self):
        page=QWidget();g=QGridLayout(page);g.setContentsMargins(0,15,0,0);g.setSpacing(9)
        for i,name in enumerate(('월','화','수','목','금','토','일')):g.addWidget(label(name,'muted'),0,i);g.setColumnStretch(i,1)
        weeks=calendar.Calendar(0).monthdatescalendar(2026,11)
        for r,week in enumerate(weeks,1):
            g.setRowStretch(r,1)
            for col,day in enumerate(week):
                cell,v=box();v.setContentsMargins(12,12,12,12);v.setSpacing(8)
                v.addWidget(label(str(day.day),'accent' if day==TODAY else 'muted'))
                if day.day in (15,19,20,30) and day.month==11:
                    event=label(EVENTS[(day.day//5)%len(EVENTS)]);event.setToolTip(event.text());event.setMinimumWidth(0);event.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);event.setStyleSheet('background: #8DBBF3; color: #172238; padding: 7px; font-size: 16px;');v.addWidget(event)
                    if day.day==19:v.addWidget(label('+2건','muted'))
                v.addStretch();g.addWidget(cell,r,col)
        return page
    def week_calendar(self):
        page=QWidget();h=QHBoxLayout(page);h.setContentsMargins(0,15,0,0);h.setSpacing(8);self.week_columns=[]
        for i,name in enumerate(('월 16','화 17','수 18','목 19','금 20','토 21','일 22')):
            col,v=column(label(name,'section'));col.setMinimumWidth(0);entries,ev=column()
            for j in range(8 if i==3 else 3):
                cb=QCheckBox();cb.setFixedWidth(27);cb.setChecked(j==2)
                event=label(EVENTS[j%len(EVENTS)]);event.setMinimumWidth(0);event.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
                item=row(cb,event);item.layout().setStretch(1,1);ev.addWidget(item)
                ev.addWidget(label('반복 일정' if j%2 else '일정','muted'))
            ev.addStretch();area=scroll(entries);v.addWidget(area,1);h.addWidget(col,1);self.week_columns.append(area)
        return page
    def day_calendar(self):
        page=QWidget();h=QHBoxLayout(page);h.setContentsMargins(0,15,0,0);h.setSpacing(18)
        left,lv=column(label('11월 19일 · 전체 일정','section'))
        for event in EVENTS[:4]:lv.addWidget(button(event,enabled=False))
        lv.addStretch();right,rv=column(label(EVENTS[0],'section'),label('2026.11.19 · 매월 지정 날짜','muted'))
        rv.addWidget(scroll(label(('합성 일정 본문입니다. 처리할 내용과 확인할 사항을 입력합니다.\n\n')*15)),1)
        rv.addWidget(row(button('수정',enabled=False),button('삭제',enabled=False)));h.addWidget(left,7);h.addWidget(right,13);return page
    def journal(self):
        page,v=column(row(date_edit(),button('새 기록',enabled=False),stretch=True))
        body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(22)
        listing,lv=box('해당 날짜 기록');lv.addWidget(table(('기록',),(('오늘 확인한 출고 업무',),('오후 연락 사항',))),1)
        editor,ev=box('선택한 기록');ev.addWidget(QPlainTextEdit('오늘 확인한 출고 업무\n\n업무일지는 넓은 본문에서 작성합니다.\n같은 날짜에 여러 기록을 남깁니다.'),1)
        ev.addWidget(row(button('삭제',enabled=False),button('저장',enabled=False)));h.addWidget(listing,7);h.addWidget(editor,13);v.addWidget(body,1);return page

    def masters(self):
        return self.tabs(('거래처','제품','거래처별 단가','우리 업체'),(self.customers,self.products,self.prices,self.companies))
    def customers(self):
        page,v=column(row(label('거래처와 장소','section'),button('거래처 등록',lambda:self.open_editor('거래처 등록')),stretch=True))
        v.addWidget(table(('거래처','사업자번호','등록 상태'),(('합성 거래처 A','000-00-00000','정식 저장'),('합성 거래처 B','미입력','임시저장 · 출고 선택 불가'))),1)
        v.addWidget(label('합성 거래처 A · 장소 관리','section'));v.addWidget(table(('장소','주소','담당자','연락처'),(('사천 물류센터','강원 가상시 사천로 20','합성 담당자','010-0000-0000'),)),1)
        v.addWidget(row(button('선택 거래처 수정',lambda:self.open_editor('거래처 수정')),button('장소 추가',lambda:self.open_editor('장소 등록')),button('변경 이력',enabled=False),stretch=True));return page
    def products(self):
        page,v=column(row(label('제품 상세 · 합성 종이컵 A','section'),button('제품 등록·수정',lambda:self.open_editor('제품 수정')),stretch=True))
        v.addWidget(label('박스당 제품 수량 500개 · 포장·적재 기준 · 라벨 종류별 정보','muted'))
        self.label_box=QRadioButton('박스 라벨');self.label_inner=QRadioButton('속라벨');self.label_inner.setChecked(True);v.addWidget(row(self.label_box,self.label_inner,stretch=True))
        grid,_=fields((('칸 수','10'),('한 줄당 제품 수량','25'),('특이사항','입력 내용 예시'),('폼텍9 등록 파일','제품별 등록 파일 예시')),editable=True);v.addWidget(grid)
        v.addWidget(label('계산할 박스 수','muted'));v.addWidget(QLineEdit('1'));v.addWidget(label('합성 결과 예시  속라벨 20개 / 용지 2장','section'))
        v.addWidget(label('한 줄당 수량이 없어도 등록은 가능하며, 해당 계산은 입력 후 진행하는 배치입니다.','muted'));v.addStretch()
        v.addWidget(row(button('라벨 정보 저장',enabled=False),button('등록 파일을 폼텍9으로 열기',enabled=False),stretch=True));return page
    def prices(self):
        page,v=column(label('거래처별 박스당 단가 · 부가세 별도','section'))
        v.addWidget(table(('거래처','품목','기본 단가','적용 구분'),(('합성 거래처 A','합성 종이컵 A','합성 단가 예시','거래처 기본값'),('합성 거래처 B','합성 종이컵 A','확인 필요','미입력'))),1)
        v.addWidget(label('이번 출고에서 수정한 단가와 거래처 기본값을 구분합니다.','muted'));v.addWidget(button('단가 등록·수정',enabled=False));return page
    def companies(self):
        page,v=column(label('우리 업체','section'))
        v.addWidget(table(('업체','회사명 표기','관련 정보'),(('지우','지우 · 합성 설정 예시','AJ 회사명 포함 판정 참고 위치'),('현대크린상사','현대크린상사 · 합성 설정 예시','기존 업체 정보와 구분'))),1)
        v.addWidget(button('업체 추가·수정',enabled=False));return page
    def settings(self):
        return self.tabs(('일반 설정','사용자 정보','백업·복원'),(self.general_settings,self.user_settings,self.backup_settings))
    def general_settings(self):
        page,v=column(label('일반 설정','section'),label('기존 자동 실행·전역 단축키·테마 설정을 연결할 위치입니다.','muted'))
        grid,_=fields((('Windows 자동 실행','업무돌이 · 저장 후 적용'),('화면 캡처 단축키','Ctrl+F2'),('현재 테마','차콜 다크 / 라이트'),('실행 방식','로컬 · 오프라인')));v.addWidget(grid);v.addStretch();v.addWidget(button('설정 저장',enabled=False));return page
    def user_settings(self):
        page,v=column(label('사용자 정보','section'));grid,_=fields((('ID','합성 사용자 ID'),('이름','김업무 · 합성 사용자')),editable=True);v.addWidget(grid)
        v.addWidget(label('각 PC 최초 등록과 변경 기록 연결의 화면 위치입니다. 실제 사용자 등록은 연결하지 않았습니다.','muted'));v.addStretch();v.addWidget(button('사용자 정보 저장',enabled=False));return page
    def backup_settings(self):
        page,v=column(label('공통 백업·복원','section'),label('출고도우미 / 업무일지 / 달력을 함께 보관하는 기존 기능의 진입점','muted'))
        v.addWidget(row(button('지금 통합 백업',enabled=False),button('백업 파일 선택',enabled=False),button('무결성 검사',enabled=False),stretch=True))
        v.addWidget(table(('생성 시각','포함 자료','상태'),(('합성 백업 예시','출고 · 업무일지 · 달력','검사 상태 예시'),)),1)
        v.addWidget(row(button('선택한 백업 복원',enabled=False),button('복원 전 상태로 돌아가기',enabled=False),stretch=True));return page


class PrototypeWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 메뉴·화면 구성안 v0.2 · UI 시제품')
        self.surface=DesignSurface();outer=QWidget();v=QVBoxLayout(outer);v.setContentsMargins(10,10,10,10)
        theme=QComboBox();theme.addItem('다크','dark');theme.addItem('라이트','light');theme.currentIndexChanged.connect(lambda:self.surface.set_theme(theme.currentData()))
        scene=QComboBox();scene.addItems(('일반 예시','조회 결과 없음','저장 실패 예시'))
        def changed(i):
            self.surface.empty_scene=i==1;self.surface.fail_save=i==2
            if hasattr(self.surface,'month_table'):self.surface.refresh_lists()
        scene.currentIndexChanged.connect(changed)
        v.addWidget(row(label('UI 시제품 · 실제 업무 처리 없음','muted'),theme,scene,stretch=True))
        viewport=QScrollArea();viewport.setWidget(self.surface);viewport.setWidgetResizable(False);v.addWidget(viewport,1)
        v.addWidget(label('1920×1080 고정 기준입니다. 화면이 작으면 미리보기 바깥 스크롤로 확인합니다. 별도의 작은 창 배치안은 추가하지 않았습니다.','muted'))
        self.setCentralWidget(outer);self.resize(1480,980)
    def closeEvent(self,event):
        if self.surface.editor_dirty:
            event.ignore();self.surface.ask_leave(self.close)
        else:event.accept()


def main():
    app=QApplication.instance() or QApplication([])
    font_id=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf')
    families=QFontDatabase.applicationFontFamilies(font_id)
    if families:app.setFont(QFont(families[0],11))
    window=PrototypeWindow();window.show();return app.exec()


if __name__=='__main__':raise SystemExit(main())
