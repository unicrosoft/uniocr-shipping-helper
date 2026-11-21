"""UI/UX round 1. Isolated, synthetic and memory-only; no product imports."""
from pathlib import Path
import sys
from datetime import date,timedelta
import calendar

BASE=Path(__file__).resolve().parents[1]/'workdori-menu-v02'
sys.path.insert(0,str(BASE))
from prototype import (DesignSurface as PreviousSurface,PrototypeWindow as PreviousWindow,
    label,button,row,box,column,scroll,table,fields,date_edit,SHIPMENTS,EXAMPLE_SHIPMENT,TODAY)
from theme import stylesheet,PALETTES
from PySide6.QtCore import Qt,QDate,QPoint
from PySide6.QtGui import QColor,QFont,QFontDatabase
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QVBoxLayout,QHBoxLayout,QGridLayout,QFrame,
    QDialog,QPushButton,QLineEdit,QPlainTextEdit,QComboBox,QCheckBox,QScrollArea,QStackedWidget,
    QTabWidget,QTableWidget,QTableWidgetItem,QHeaderView,QSizePolicy,QListWidget,QListWidgetItem,QMainWindow)
from fixtures import AJ,CUSTOMERS,PRODUCTS,DISPATCH,PROOFS,EVENTS,MANY_EVENTS,LOGS

EXTRA='''
QFrame#formGroup { background:#222A36; border:1px solid #414D60; border-radius:8px; }
QLabel[role="eyebrow"] {color:#B2BDCF; font-size:14px;}
QLabel#summaryValue {font-size:30px; color:#F1F3F8; font-weight:600;}
QLineEdit[invalid="true"] {border:2px solid #EE997E; background:#412F31;}
QPushButton#help {border-radius:14px; padding:0; min-height:26px; max-width:28px;}
QPushButton#closeDialog {background:transparent;border:none;font-size:23px;padding:0;}
QListWidget#agenda {background:#222A36;border:1px solid #414D60;border-radius:6px;}
QListWidget#agenda::item {padding:11px;border-bottom:1px solid #414D60;}
QListWidget#agenda::item:selected {background:#283F64;border-left:3px solid #699BF7;}
'''

def aligned(headers,values,number_columns=(),height=60):
    t=table(headers,values,height=height)
    for i in range(t.columnCount()):
        align=Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if i in number_columns else Qt.AlignmentFlag.AlignLeft)
        t.horizontalHeaderItem(i).setTextAlignment(align)
        for r in range(t.rowCount()):t.item(r,i).setTextAlignment(align)
    return t



from workdori_ui.dialogs import Prompt
from workdori_ui.forms import group,text_view,detail_box


class CalendarCell(QPushButton):
    def __init__(self,day,titles,callback):
        super().__init__();self.day=day;self.titles=titles;self.clicked.connect(lambda:callback(self.day))
        self.setToolTip('\n'.join(titles) or day.isoformat());self.setMinimumSize(0,0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.setStyleSheet('text-align:left;padding:8px;'+('background:#283F64;border:1px solid #699BF7;' if titles else ''))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.refresh_text()
    def refresh_text(self):
        lines=[str(self.day.day)]+[self.fontMetrics().elidedText(t,Qt.TextElideMode.ElideRight,max(20,self.width()-20)) for t in self.titles[:2]]
        if len(self.titles)>2:lines.append('+'+str(len(self.titles)-2)+'건')
        self.setText('\n'.join(lines))


class Surface(PreviousSurface):
    def __init__(self):
        self.dialog=None;self.dense_week=False;self.ui_aj=[list(r) for r in AJ];self.comment_cache={}
        self.comment_dirty=False;self.customer_rows=[list(r) for r in CUSTOMERS];self.product_rows=[list(r) for r in PRODUCTS]
        self.event_rows=[dict(e) for e in EVENTS];self.saved_items={};self._detail_build=False
        self.many_rows=[dict(e) for e in MANY_EVENTS]
        super().__init__('dark')

    def navigate(self,key,*,force=False):
        if self.comment_dirty and key!=self.current_nav and not force:
            self.prompt('미저장 코멘트','코멘트를 저장하고 이동할까요? × 또는 계속 편집을 누르면 입력을 유지합니다.',
                        (('계속 편집','continue'),('저장하고 이동','save')),
                        lambda choice:(self.save_comment(),self.navigate(key,force=True)) if choice=='save' else None)
            return
        super().navigate(key,force=force)

    def set_theme(self,theme):
        # Light layout review is deferred; the accepted OCR pages retain the exact prior palette.
        self.theme='dark';self.setStyleSheet(stylesheet('dark')+EXTRA)

    def prompt(self,title,body,actions=(('닫기','close'),),callback=None):
        if self.dialog is not None:return
        d=Prompt(self,title,body,actions);self.dialog=d
        def done(*_):
            choice=d.choice;self.dialog=None;d.deleteLater()
            if callback:callback(choice)
        d.finished.connect(done);d.open();return d

    def show_demo(self,title,body):
        return self.prompt(title,body+'\n\n이 시제품 안에서만 확인하는 예시입니다. 실제 업무 처리는 하지 않습니다.')

    def ask_leave(self,action):
        if self.dialog is not None:return
        def picked(choice):
            if choice=='save':self.request_save(on_success=action)
        self.prompt('저장하지 않은 변경 사항','변경 내용을 저장한 뒤 이동할까요?\n계속 편집하거나 ×로 닫으면 입력 내용이 그대로 유지됩니다.',
                    (('계속 편집','continue'),('저장하고 이동','save')),picked)

    def detail_page(self):
        self._detail_build=True
        try:return super().detail_page()
        finally:self._detail_build=False

    def home(self):
        page=super().home();t=self.home_shipments
        fixture=[(r['time'],('★ ' if r['urgent'] else '')+r['customer'],r['place'],'진행 중 · '+r['state']) for r in SHIPMENTS if r['day']==TODAY]
        fixture.extend([('17:00','합성 완료 출고','합성 납품지','완료'),('시간 미정','합성 취소 출고','합성 납품지','취소')])
        t.setRowCount(len(fixture));colors={'active':'#22364A','completed':'#343B47','cancelled':'#2B3039'}
        for r,values in enumerate(fixture):
            status='active' if r<5 else 'completed' if r==5 else 'cancelled'
            for col,value in enumerate(values):
                item=QTableWidgetItem(value);item.setToolTip(value);item.setBackground(QColor('#4D4329' if r<5 and '증빙 확인 필요' in fixture[r][3] else colors[status]));t.setItem(r,col,item)
        t.verticalHeader().setDefaultSectionSize(76)
        t.cellClicked.disconnect()
        def selected(r,c):
            if r<5:self.open_home_shipment(r)
            else:self.show_demo('출고 상태 표시 예시',fixture[r][1]+' · '+fixture[r][3]+'\n기존 상태값 completed / cancelled의 차분한 표시 예시입니다.')
        t.cellClicked.connect(selected)
        content=page.layout().itemAt(1).widget();left=content.layout().itemAt(0).widget()
        left.layout().insertWidget(2,label('진행 중 · 블루   증빙 확인 · 노랑   완료·취소 · 회색   |   ★는 긴급 표시','muted'))
        return page

    def shipment_lists(self):
        page=super().shipment_lists()
        self.sync.toggled.disconnect();self.sync.setText('같은 조건으로 보기');self.sync.setChecked(True)
        self.linked=False;self.sync_note.hide()
        self.sync.setToolTip('날짜는 월·일 독립 상태입니다. 기존 검색 조건은 양쪽 목록에 공통 적용됩니다.\n체크에 따른 실제 연동 동작은 검토 중이며 이 시제품에서는 바뀌지 않습니다.')
        self.help_button=button('?');self.help_button.setObjectName('help');self.help_button.setFixedSize(28,28)
        self.help_button.setToolTip(self.sync.toolTip())
        actions=page.layout().itemAt(1).widget();actions.layout().insertWidget(2,self.help_button)
        for t in (self.month_table,self.day_table):
            overlay=QLabel('조회된 내용이 없습니다.',t.viewport());overlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);overlay.hide();t.empty_overlay=overlay
        self.refresh_lists();return page

    def refresh_lists(self,*args):
        super().refresh_lists(*args)
        for t in (self.month_table,self.day_table):
            if hasattr(t,'empty_overlay'):
                t.empty_overlay.setGeometry(t.viewport().rect());t.empty_overlay.setVisible(t.rowCount()==0)
        self.month_range.setText(self.month_range.text().replace(' · 조회 결과 없음',''))
        self.day_range.setText(self.day_range.text().replace(' · 조회 결과 없음',''))

    def open_editor(self,kind):
        if self.editor_dirty:self.ask_leave(lambda:self.open_editor(kind));return
        self.editor_return=self.stack.currentWidget();self.editor_kind=kind;self.page_title.setText(kind)
        self.editor_inputs={};self.item_table=None;self.editor_dirty=False
        form,fl=column();page,v=column(label(kind,'section'),label('입력 시연 · 저장한 값은 이 시제품 실행 중에만 유지됩니다.','muted'))
        selected={}
        if kind.startswith('AJ') and '수정' in kind:
            a=self.ui_aj[getattr(self,'aj_selected',0)]
            selected=dict(zip(('전표 번호','발송일','발송처 회사명','도착처 회사명','파레트 유형','수량'),a[:6]))
        elif kind=='거래처 수정':
            a=self.customer_rows[getattr(self,'customer_selected',0)]
            selected=dict(zip(('거래처명','사업자번호','저장 구분','담당자','연락처','주소'),a))
        elif kind=='제품 수정':
            a=self.product_rows[getattr(self,'product_selected',0)]
            selected=dict(zip(('제품명','규격','박스당 제품 수량','라벨 종류','적재 기준'),a))
        self.editor_storage_key=kind+':'+str(self.selected_record if kind.startswith('출고') else getattr(self,'aj_selected',0) if kind.startswith('AJ') else getattr(self,'customer_selected',0) if kind.startswith('거래처') else getattr(self,'product_selected',0))
        saved={**selected,**self.saved_previews.get(self.editor_storage_key,{})}
        def section(title,pairs):
            fl.addWidget(group(title,[(k,saved.get(k,val)) for k,val in pairs],self.editor_inputs))
        if kind.startswith('출고'):
            basic=(('거래처','합성 거래처 A'),('출고 회사','지우 · 합성 예시'),('수신인','합성 담당자'),('요청일','2026.11.19'))
            schedule=(('상차지','충북 음성군 합성로 1'),('하차지','강원 가상시 사천로 20 · 물류동 후문'),('상차 예정일','미정'),('하차 예정일','미정'),('상차 예정시간','미정'),('도착 요청시간','미정'))
            top=row(group('기본 정보',[(k,saved.get(k,val)) for k,val in basic],self.editor_inputs),group('상차 · 하차',[(k,saved.get(k,val)) for k,val in schedule],self.editor_inputs))
            top.layout().setStretch(0,1);top.layout().setStretch(1,1);fl.addWidget(top)
            items,iv=box('품목 · 수량 · 금액');items.setObjectName('formGroup')
            self.item_count=QComboBox();self.item_count.addItems(('1개 품목','5개 품목','20개 품목'))
            iv.addWidget(row(label('합성 품목 수 시연','muted'),self.item_count,button('품목 추가',self.add_item),button('선택 품목 삭제',self.remove_item),stretch=True))
            self.item_table=aligned(('품목명','규격','수량','단위','박스당 단가','품목별 비고'),[],(2,4),height=54)
            self.item_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            self.item_table.setEditTriggers(QTableWidget.EditTrigger.DoubleClicked|QTableWidget.EditTrigger.EditKeyPressed)
            self.item_table.setMinimumHeight(236);self.item_table.setMaximumHeight(320)
            self.fill_items(1);iv.addWidget(self.item_table)
            if self.item_table.rowCount() in (1,5,20):self.item_count.setCurrentIndex((1,5,20).index(self.item_table.rowCount()))
            self.item_count.currentIndexChanged.connect(lambda i:self.fill_items((1,5,20)[i]));self.item_table.itemChanged.connect(self.mark_dirty)
            fl.addWidget(items)
            section('운송 조건',(('출고 유형','일반 출고 / 방문출고'),('자차·용차','용차'),('기사명','미정'),('차량 조건','5톤 카고'),('파레트 수','1'),('나머지 박스 수','25')))
            section('특이사항 · 메모',(('특이사항','파레트 전표 전달 필요 · 원문 보존'),('메모','사용자 입력 예시')))
        elif kind.startswith('AJ'):
            fl.addWidget(row(label('스캔 후보를 확인한 뒤 입력값을 수정할 수 있습니다. 비고 외 항목 필수.','muted'),button('스캔 예시 보기',lambda:self.show_demo('스캔 입력 예시','별도 합성 스캔 후보를 표시하는 위치입니다. 실제 OCR은 실행하지 않습니다.')),stretch=True))
            section('전표 기본 정보',(('전표 번호','AJ-예시-001'),('파레트 유형','아주파레트'),('발송일','2026.11.19'),('도착일','2026.11.20'),('수량','12'),('이동 방향','출고')))
            section('발송처 · 도착처',(('발송처 회사명','합성 발송처 A'),('도착처 회사명','합성 도착처 A'),('발송처 담당자·연락처','합성 담당자 / 010-0000-0000'),('도착처 담당자·연락처','합성 수령인 / 010-0000-0001')))
            section('운송 정보',(('운송회사','합성 운송사'),('차량번호','합성 0000'),('운송 담당자','합성 기사'),('운송 연락처','010-0000-0000')))
            section('품목 · 비고',(('품목','합성 종이컵'),('비고','')))
        elif kind.startswith('제품'):
            section('제품 기본 정보',(('제품명','합성 종이컵 A'),('규격','6.5온스'),('박스당 제품 수량','500'),('단위','박스')))
            section('라벨 정보',(('라벨 종류','속라벨'),('칸 수','10'),('한 줄당 제품 수량','25'),('폼텍9 파일','합성 등록 파일 예시')))
            section('적재 기준 · 비고',(('적재 기준','사용자 확인 필요'),('비고','품목별 원문·입력값 보존')))
        else:
            section('거래처 기본 정보',(('거래처명','합성 거래처 A'),('사업자번호','000-00-00000'),('저장 구분','정식 저장 / 임시저장'),('대표 연락처','010-0000-0000')))
            section('납품 장소',(('장소명','사천 물류센터'),('주소','강원 가상시 사천로 20 · 물류단지 제2동 후문'),('담당자','합성 담당자'),('연락처','010-0000-0001')))
            section('비고',(('메모','긴 주소와 이름은 입력창에서 전체 확인할 수 있습니다.'),('관련 기록','사용자 확인 예시')))
        for control in self.editor_inputs.values():control.textEdited.connect(self.mark_dirty)
        fl.addStretch();self.editor_scroll=scroll(form);v.addWidget(self.editor_scroll,1)
        self.editor_dirty_label=label('변경 없음','muted');self.editor_error=label('');self.editor_error.hide();v.addWidget(self.editor_dirty_label)
        self.editor_save=button('저장',lambda:self.request_save(),primary=True);self.editor_cancel=button('취소',self.cancel_editor)
        v.addWidget(row(label('시제품 내부 저장 · 실제 출고·마감 상태는 바뀌지 않습니다.','muted'),self.editor_cancel,self.editor_save));v.itemAt(v.count()-1).widget().layout().setStretch(0,1)
        self.active_editor=page;self.stack.addWidget(page);self.stack.setCurrentWidget(page)

    def fill_items(self,count):
        if self.item_table is None:return
        t=self.item_table
        if self.active_editor is not None and count<t.rowCount():
            self.prompt('합성 품목 수 변경','품목 수 시연을 바꾸면 뒤쪽 행이 표시에서 제외됩니다.\n시제품에서 '+str(count)+'개 품목으로 바꿀까요?',(('취소','cancel'),('변경','confirm')),lambda choice:self.resize_items(count) if choice=='confirm' else None)
            return
        self.resize_items(count)
    def resize_items(self,count):
        t=self.item_table;previous=[[t.item(r,c).text() if t.item(r,c) else '' for c in range(t.columnCount())] for r in range(t.rowCount())]
        cached=self.saved_items.get(getattr(self,'editor_storage_key',''),[])
        if not previous and cached:previous=cached;count=len(cached)
        t.blockSignals(True);t.setRowCount(count)
        for r in range(count):
            values=previous[r] if r<len(previous) else (f'합성 종이컵 {r+1:02d} · 긴 품목명과 설명을 넣어도 열은 고정됩니다','6.5온스',str(20+r),'박스','확인 필요','품목별 비고 예시')
            for col,value in enumerate(values):
                item=QTableWidgetItem(value);item.setToolTip(value);item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if col in (2,4) else Qt.AlignmentFlag.AlignLeft));t.setItem(r,col,item)
        for col in range(t.columnCount()):
            t.horizontalHeaderItem(col).setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if col in (2,4) else Qt.AlignmentFlag.AlignLeft))
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        for col,width in enumerate((530,180,130,100,200,430)):t.setColumnWidth(col,width)
        t.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);t.horizontalHeader().setSectionResizeMode(5,QHeaderView.ResizeMode.Stretch)
        t.blockSignals(False)
        if self.active_editor:self.mark_dirty()
    def add_item(self):
        t=self.item_table;t.insertRow(t.rowCount())
        for c in range(t.columnCount()):t.setItem(t.rowCount()-1,c,QTableWidgetItem(''))
        self.mark_dirty()
    def remove_item(self):
        t=self.item_table;r=t.currentRow()
        if r<0:self.show_demo('품목 선택','삭제할 품목 행을 먼저 선택해 주세요.');return
        self.prompt('품목 삭제','선택한 합성 품목 1개를 시제품에서 삭제할까요?',(('취소','cancel'),('삭제','confirm')),lambda choice:(t.removeRow(r),self.mark_dirty()) if choice=='confirm' else None)

    def validation_errors(self):
        required=[]
        if self.editor_kind.startswith('출고'):
            required=['거래처']+(['출고 회사'] if self.editor_kind=='출고 등록' else [])
        elif self.editor_kind.startswith('AJ'):required=[k for k in self.editor_inputs if k!='비고']
        # Customer/product requirements beyond existing evidence remain a design decision, not new rules.
        missing=[k for k in required if not self.editor_inputs[k].text().strip()]
        for k,w in self.editor_inputs.items():
            w.setProperty('invalid',k in missing);w.style().unpolish(w);w.style().polish(w)
        return missing
    def request_save(self,on_success=None):
        if self.active_editor is None:return
        missing=self.validation_errors()
        if missing:
            message=(('거래처가 입력되지 않아 저장할 수 없습니다.' if missing[0]=='거래처' else missing[0]+' 항목이 입력되지 않아 저장할 수 없습니다.') if len(missing)==1 else '필수 항목이 입력되지 않아 저장할 수 없습니다.\n누락 항목: '+', '.join(missing))
            self.prompt('저장할 수 없습니다',message+'\n입력 내용은 유지했습니다.',callback=lambda *_:self.editor_inputs[missing[0]].setFocus());return
        if self.fail_save:
            self.prompt('저장 실패','시연용 저장 오류가 발생했습니다. 오류 원인은 확인되지 않았습니다.\n입력 내용을 유지했으며 다른 화면으로 이동하지 않았습니다.');return
        if self.editor_kind.startswith('AJ'):
            self.prompt('AJ 파레트 전표 저장','입력한 정보로 AJ 파레트 전표를 저장하시겠습니까?\n전표 저장은 실제 출고 확정이 아닙니다.',(('취소','cancel'),('저장','save')),lambda choice:self.commit_preview(on_success) if choice=='save' else None)
        else:self.commit_preview(on_success)
    def commit_preview(self,on_success=None):
        data={k:w.text() for k,w in self.editor_inputs.items()};self.saved_previews[self.editor_storage_key]=data
        if self.item_table is not None:
            self.saved_items[self.editor_storage_key]=[[self.item_table.item(r,c).text() for c in range(self.item_table.columnCount())] for r in range(self.item_table.rowCount())]
        if self.editor_kind.startswith('AJ'):
            a=[data['전표 번호'],data['발송일'],data['발송처 회사명'],data['도착처 회사명'],data['파레트 유형'],data['수량'],'미검수']
            if self.editor_kind=='AJ 전표 등록':self.ui_aj.append(a)
            else:self.ui_aj[self.aj_selected]=a
            if hasattr(self,'aj_table'):self.refresh_aj()
        elif self.editor_kind.startswith('거래처'):
            a=[data['거래처명'],data['사업자번호'],data['저장 구분'],data['담당자'],data['연락처'],data['주소']]
            if self.editor_kind=='거래처 등록':self.customer_rows.append(a)
            else:self.customer_rows[getattr(self,'customer_selected',0)]=a
            if hasattr(self,'customer_table'):self.filter_customers()
        elif self.editor_kind.startswith('제품'):
            a=[data['제품명'],data['규격'],data['박스당 제품 수량'],data['라벨 종류'],data['적재 기준']]
            if self.editor_kind=='제품 등록':self.product_rows.append(a)
            else:self.product_rows[getattr(self,'product_selected',0)]=a
            if hasattr(self,'product_table'):self.refresh_products()
        self.editor_dirty=False
        if on_success:on_success()
        else:self.return_editor()
    def save_editor(self,checked=False,*,move=True):self.request_save();return not self.editor_dirty

    def aj(self):
        page,v=column(label('AJ 파레트 전표','section'))
        self.aj_query=QLineEdit();self.aj_query.setPlaceholderText('전표번호 · 발송처 · 도착처 검색')
        v.addWidget(row(self.aj_query,date_edit(date(2026,11,1)),label('~'),date_edit(),button('＋ 전표 등록',lambda:self.open_editor('AJ 전표 등록'),primary=True)))
        v.addWidget(label('전표 기재 → 수량 검수 → 실제 출고 확인 → 전표 마감은 서로 다른 절차입니다.','muted'))
        body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(18)
        listing,lv=box('전표 목록');self.aj_table=aligned(('전표번호','발송일','발송처 → 도착처','유형 · 수량','검수 상태'),[],height=80);lv.addWidget(self.aj_table,1)
        detail,dv=box('선택 전표 상세');self.aj_detail=text_view();dv.addWidget(self.aj_detail,1)
        dv.addWidget(row(button('전표 수정',lambda:self.open_editor('AJ 전표 수정')),button('검수 시연',self.aj_review)))
        dv.addWidget(button('변경 이력',lambda:self.show_demo('전표 변경 이력','합성 수량 수정: 10판 → 12판\n실제 출고 수량·마감은 자동 변경하지 않습니다.')))
        h.addWidget(listing,13);h.addWidget(detail,7);v.addWidget(body,1)
        self.aj_query.textChanged.connect(self.refresh_aj);self.aj_table.cellClicked.connect(lambda r,c:self.select_aj(r));self.refresh_aj();return page
    def refresh_aj(self):
        self.aj_indices=[i for i,r in enumerate(self.ui_aj) if self.aj_query.text().strip() in ' '.join(r)]
        t=self.aj_table;t.setRowCount(len(self.aj_indices))
        for r,i in enumerate(self.aj_indices):
            a=self.ui_aj[i]
            for c,val in enumerate((a[0],a[1],a[2]+'\n→ '+a[3],a[4]+' · '+a[5]+'판',a[6])):
                it=QTableWidgetItem(val);it.setToolTip(val);t.setItem(r,c,it)
            if i==0:self.orange_row(t,r)
        if self.aj_indices:self.select_aj(0)
        else:self.aj_detail.setPlainText('조회된 내용이 없습니다.')
    def select_aj(self,r):
        self.aj_selected=self.aj_indices[r];a=self.ui_aj[self.aj_selected]
        self.aj_table.selectRow(r);self.aj_detail.setPlainText(f'전표번호  {a[0]}\n발송일  {a[1]}\n\n발송처  {a[2]}\n도착처  {a[3]}\n\n문서 기재  {a[4]} {a[5]}판\n사용자 검수  {a[6]}\n실제 출고 수량  별도 확인 필요\n전표 마감  미완료\n\n원본·수량 변경 이력은 별도로 보존하는 배치입니다.')
    def aj_review(self):
        def confirm(choice):
            if choice=='confirm':self.ui_aj[self.aj_selected][6]='수량 확인 완료';self.refresh_aj()
        self.prompt('문서 수량 검수 시연','선택 전표의 기재 수량을 확인했나요?\n검수 상태만 시제품 안에서 바뀌며 실제 출고·마감 완료는 처리하지 않습니다.',(('취소','cancel'),('확인','confirm')),confirm)

    def kpp(self):
        page,v=column(label('KPP · 어디에 몇 장 있는지 확인','section'))
        customer=QComboBox();customer.addItem('합성 거래처 A · 전체 장소')
        v.addWidget(row(label('거래처','muted'),customer,date_edit(),button('기록 입력 시연',lambda:self.show_demo('KPP 기록 입력','출고·회수·수량 조정의 입력 위치입니다. 실제 잔량 계산·DB 저장은 하지 않습니다.')),stretch=True))
        summaries=row()
        for title,val,note in (('전체 파레트 잔량','30장','합성 거래처 A 전체'),('사천 물류센터','12장','기초 10 + 출고 5 − 회수 3'),('청주 납품지','18장','합성 보관 잔량')):
            p,pv=box(title);num=label(val);num.setObjectName('summaryValue');pv.addWidget(num);pv.addWidget(label(note,'muted'));summaries.layout().addWidget(p,1)
        v.addWidget(summaries)
        self.kpp_tabs=QTabWidget();self.kpp_tables=[]
        configs=(('장소별 잔량',('거래처','장소','현재 잔량','확인 기준'),(('합성 거래처 A','사천 물류센터','12장','기재·확인 예시'),('합성 거래처 A','청주 납품지','18장','기재·확인 예시'))),
                 ('출고 내역',('일자','출고 장소','수량','관련 출고'),(('11.12','사천 물류센터','5장','합성 출고 A'),)),
                 ('회수 내역',('일자','회수 장소','수량','메모'),(('11.19','사천 물류센터','3장','합성 회수 기록'),)),
                 ('수량 조정 이력',('일자','장소','변경','사유'),(('11.01','사천 물류센터','기초 잔량 10장','사용자 기초 입력 · 합성'),)))
        for title,headers,values in configs:
            t=aligned(headers,values,(2,));self.kpp_tables.append(t);self.kpp_tabs.addTab(t,title)
        v.addWidget(self.kpp_tabs,1);v.addWidget(label('표시용 고정 예시입니다. 출고·회수·조정은 서로 구분하며 자동 잔량 계산은 연결하지 않았습니다.','muted'));return page

    def closing(self):
        page=super().closing();columns=page.layout().itemAt(2).widget();layout=columns.layout()
        old=self.closing_panels.pop(0);layout.removeWidget(old);old.hide();old.deleteLater()
        self.closing_totals.pop(0);self.closing_tables.pop(0)
        page.layout().itemAt(0).widget().setText('운송비 마감 · AJ 파레트 마감')
        self.closing_panels[0].layout().itemAt(0).widget().setText('운송비 마감')
        self.closing_panels[1].layout().itemAt(0).widget().setText('AJ 파레트 마감')
        self.closing_totals[0].layout().itemAt(0).widget().setText('확정 운임 합계 · 지급/정산 완료와 별도')
        self.closing_totals[1].layout().itemAt(0).widget().setText('문서 기재 수량 합계 · 실제 이동과 별도')
        return page

    def calendar_todo(self):
        page=QWidget();h=QHBoxLayout(page);h.setContentsMargins(0,0,0,0);h.setSpacing(22)
        cal,v=box('일정');todo,tv=box('할 일');cal.setMinimumWidth(0);todo.setMinimumWidth(0)
        self.schedule_date=date_edit();self.schedule_date.dateChanged.connect(self.change_schedule_date)
        self.schedule_title=label('2026년 11월','section')
        v.addWidget(row(self.schedule_date,button('오늘',lambda:self.schedule_date.setDate(QDate(2026,11,19))),button('＋ 일정',self.new_event),stretch=True))
        self.calendar_views=self.tabs(('월력','주력','일력'),(self.month_calendar,self.week_calendar,self.day_calendar));v.addWidget(self.calendar_views,1)
        self.todo_input=QLineEdit();self.todo_input.setPlaceholderText('할 일을 입력하세요');self.todo_input.returnPressed.connect(self.add_todo)
        tv.addWidget(row(self.todo_input,button('추가',self.add_todo,primary=True)))
        self.todo_entries,self.todo_layout=column();self.todo_layout.addStretch();tv.addWidget(scroll(self.todo_entries),1)
        self.todo_notice=label('체크하면 시제품 안에서만 유지됩니다.','muted');tv.addWidget(self.todo_notice)
        for title in ('오늘 출고 요청서 확인','누락 증빙 요청','거래처 연락처 확인'):self.add_todo(title)
        h.addWidget(cal,2);h.addWidget(todo,1);self.calendar_region=cal;self.todo_region=todo;return page
    def add_todo(self,title=None):
        if isinstance(title,bool):title=None
        text=title if title is not None else self.todo_input.text().strip()
        if not text:
            self.todo_notice.setText('할 일을 입력한 뒤 추가해 주세요.');return
        p,v=box();p.setMaximumHeight(120);v.setContentsMargins(12,12,12,12);check=QCheckBox(text);check.setToolTip(text)
        check.toggled.connect(lambda done:self.todo_notice.setText('완료 표시를 바꿨습니다. 시제품 실행 중에만 유지됩니다.'))
        v.addWidget(check)
        def remove():
            self.prompt('할 일 삭제',text+'\n선택한 합성 할 일을 삭제할까요?',(('취소','cancel'),('삭제','confirm')),lambda choice:p.deleteLater() if choice=='confirm' else None)
        def edit():
            d=Prompt(self,'할 일 수정','업무명을 수정하세요.',(('취소','cancel'),('저장','save')));inp=QLineEdit(check.text());d.layout().insertWidget(2,inp)
            self.open_custom(d,lambda choice:check.setText(inp.text().strip()) if choice=='save' and inp.text().strip() else None)
        v.addWidget(row(button('수정',edit),button('삭제',remove),stretch=True));self.todo_layout.insertWidget(self.todo_layout.count()-1,p)
        self.todo_input.clear()
    def open_custom(self,d,callback):
        if self.dialog is not None:d.deleteLater();return
        self.dialog=d
        def done(*_):
            value=d.choice;self.dialog=None;callback(value);d.deleteLater()
        d.finished.connect(done);d.open()

    def month_calendar(self):
        page,v=column();v.addWidget(row(button('‹ 이전 달',lambda:self.shift_month(-1)),self.schedule_title,button('다음 달 ›',lambda:self.shift_month(1)),stretch=True))
        grid=QWidget();g=QGridLayout(grid);g.setContentsMargins(0,0,0,0);g.setSpacing(7);self.month_grid=g;self.month_buttons=[]
        for i,name in enumerate(('월','화','수','목','금','토','일')):g.addWidget(label(name,'muted'),0,i);g.setColumnStretch(i,1)
        for r,week in enumerate(calendar.Calendar(0).monthdatescalendar(2026,11),1):
            g.setRowStretch(r,1)
            for col,day in enumerate(week):
                titles=[e['title'] for e in self.event_rows if e['day']==day.day and day.month==11]
                b=CalendarCell(day,titles,self.select_calendar_day)
                g.addWidget(b,r,col);self.month_buttons.append(b)
        v.addWidget(grid,1);v.addWidget(label('날짜를 누르면 일력에서 해당 날짜의 전체 일정을 확인합니다.','muted'));return page
    def event_date(self,e):return e.get('date',f"2026-11-{e['day']:02d}")
    def refresh_month(self):
        chosen=self.schedule_date.date().toPython();weeks=calendar.Calendar(0).monthdatescalendar(chosen.year,chosen.month)
        for b in self.month_buttons:self.month_grid.removeWidget(b);b.deleteLater()
        self.month_buttons=[]
        for r in range(1,7):self.month_grid.setRowStretch(r,1 if r<=len(weeks) else 0)
        for r,week in enumerate(weeks,1):
            for col,day in enumerate(week):
                titles=[e['title'] for e in self.event_rows if self.event_date(e)==day.isoformat()]
                b=CalendarCell(day,titles,self.select_calendar_day);self.month_grid.addWidget(b,r,col);self.month_buttons.append(b)
    def shift_month(self,offset):self.schedule_date.setDate(self.schedule_date.date().addMonths(offset))
    def select_calendar_day(self,day):
        self.schedule_date.setDate(QDate(day.year,day.month,day.day));self.calendar_views.setCurrentIndex(2)
    def change_schedule_date(self,*_):
        if hasattr(self,'schedule_title'):self.schedule_title.setText(self.schedule_date.date().toString('yyyy년 M월'))
        if hasattr(self,'month_grid'):self.refresh_month()
        if hasattr(self,'day_events'):self.refresh_day()
        if hasattr(self,'week_table'):self.refresh_week()

    def week_calendar(self):
        page,v=column();self.week_mode=QComboBox();self.week_mode.addItems(('일정 적음','11/19 일정 20건'))
        self.week_range=label('11.16 월요일 — 11.22 일요일','section');self.week_range.setMinimumWidth(420);self.week_range.setWordWrap(False)
        v.addWidget(row(self.week_range,self.week_mode,stretch=True))
        self.week_table=aligned(('날짜','시간 · 일정 미리보기','전체 일정'),[],height=60)
        self.week_table.setStyleSheet('QTableWidget::item {padding:5px 9px;}')
        self.week_table.setFixedHeight(7*60+44)
        self.week_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Fixed);self.week_table.setColumnWidth(0,110)
        self.week_table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Fixed);self.week_table.setColumnWidth(2,85)
        v.addWidget(self.week_table,3)
        self.week_events=QListWidget();self.week_events.setObjectName('agenda');self.week_events.setMinimumSize(0,0);self.week_events.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.week_detail=text_view('날짜를 선택하면 아래 목록과 상세에서 전체 일정을 확인합니다.')
        self.week_actions=row(button('선택 일정 수정',lambda:self.edit_event('week')),button('삭제',lambda:self.delete_event('week')))
        detail,dv=column(self.week_detail,self.week_actions)
        bottom=QWidget();bh=QHBoxLayout(bottom);bh.setContentsMargins(0,0,0,0);bh.setSpacing(12);bh.addWidget(self.week_events,4);bh.addWidget(detail,6);v.addWidget(bottom,2)
        self.week_table.cellClicked.connect(lambda r,c:self.select_week_day(self.week_dates[r]));self.week_events.currentRowChanged.connect(self.select_week_event)
        self.week_mode.currentIndexChanged.connect(self.refresh_week);self.refresh_week();return page
    def schedule_rows(self):return self.many_rows if self.dense_week else self.event_rows
    def refresh_week(self,*_):
        self.dense_week=self.week_mode.currentIndex()==1;rows=self.schedule_rows();t=self.week_table;t.setRowCount(7)
        selected=self.schedule_date.date().toPython();start=selected-timedelta(days=selected.weekday());self.week_dates=[start+timedelta(days=i) for i in range(7)]
        self.week_range.setText(start.strftime('%m.%d')+' 월요일 — '+self.week_dates[-1].strftime('%m.%d')+' 일요일')
        for r,day in enumerate(self.week_dates):
            events=[e for e in rows if self.event_date(e)==day.isoformat()]
            preview='\n'.join(e['time']+'  '+e['title'][:28] for e in events[:2]) or '일정 없음'
            if len(events)>2:preview+='  외 '+str(len(events)-2)+'건'
            for col,text in enumerate((f'{day.month}/{day.day}  '+('월화수목금토일'[r]),preview,f'{len(events)}건')):
                it=QTableWidgetItem(text);it.setToolTip('\n'.join(e['time']+' '+e['title'] for e in events));t.setItem(r,col,it)
        self.select_week_day(selected)
    def select_week_day(self,day):
        self.week_table.selectRow(self.week_dates.index(day));self.week_selected_day=day
        self.week_day_rows=[e for e in self.schedule_rows() if self.event_date(e)==day.isoformat()];self.week_events.clear()
        for e in self.week_day_rows:
            item=QListWidgetItem(('완료 · ' if e['done'] else '미완료 · ')+e['time']+'  '+e['title']);item.setToolTip(e['title']);self.week_events.addItem(item)
        if self.week_day_rows:self.week_events.setCurrentRow(0)
        else:self.week_detail.setPlainText(f'{day.month}월 {day.day}일 · 일정이 없습니다.')
    def select_week_event(self,index):
        if 0<=index<len(getattr(self,'week_day_rows',[])):self.display_event(self.week_detail,self.week_day_rows[index])
    def display_event(self,view,e):
        view.setPlainText(e['title']+'\n\n'+self.event_date(e).replace('-','.')+f" · {e['time']}\n"+e['repeat']+(' · 완료' if e['done'] else ' · 미완료')+'\n\n'+e['body'])

    def day_calendar(self):
        page,v=column(label('선택 날짜의 일정 → 선택 일정 상세','muted'))
        body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(14)
        listing,lv=column(label('일정 목록','section'));self.day_events=QListWidget();self.day_events.setObjectName('agenda');self.day_events.setMinimumSize(0,0);self.day_events.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.day_events.setTextElideMode(Qt.TextElideMode.ElideRight);lv.addWidget(self.day_events,1)
        detail,dv=column(label('선택 일정 상세','section'));self.day_detail=text_view();dv.addWidget(self.day_detail,1)
        self.day_complete=button('완료 표시 변경',self.toggle_day_complete);dv.addWidget(row(self.day_complete,button('수정',lambda:self.edit_event('day')),button('삭제',lambda:self.delete_event('day'))))
        h.addWidget(listing,7);h.addWidget(detail,13);v.addWidget(body,1);self.day_events.currentRowChanged.connect(self.select_day_event);self.refresh_day();return page
    def refresh_day(self):
        d=self.schedule_date.date();self.day_rows=[e for e in self.event_rows if self.event_date(e)==d.toString('yyyy-MM-dd')]
        self.day_events.clear()
        for e in self.day_rows:
            it=QListWidgetItem(('완료 · ' if e['done'] else '미완료 · ')+e['time']+'\n'+e['title']);it.setToolTip(e['title']);self.day_events.addItem(it)
        if self.day_rows:self.day_events.setCurrentRow(0)
        else:self.day_detail.setPlainText('선택한 날짜에 일정이 없습니다.')
        self.day_complete.setEnabled(bool(self.day_rows))
    def select_day_event(self,index):
        if 0<=index<len(getattr(self,'day_rows',[])):self.display_event(self.day_detail,self.day_rows[index])
    def selected_event(self,source):
        rows=self.week_day_rows if source=='week' else self.day_rows
        index=self.week_events.currentRow() if source=='week' else self.day_events.currentRow()
        return rows[index] if 0<=index<len(rows) else None
    def toggle_day_complete(self):
        e=self.selected_event('day')
        if e:e['done']=not e['done'];self.refresh_day()
    def edit_event(self,source):
        e=self.selected_event(source)
        if not e:self.show_demo('일정 선택','수정할 일정을 먼저 선택해 주세요.');return
        self.event_form(e)
    def new_event(self):self.event_form(None)
    def event_form(self,e):
        d=Prompt(self,'일정 수정' if e else '일정 등록','제목과 본문을 수정하는 시제품 입력입니다. 반복 계산·저장 규칙은 연결하지 않았습니다.',(('취소','cancel'),('저장','save')))
        title=QLineEdit(e['title'] if e else '');title.setPlaceholderText('일정 제목');body=QPlainTextEdit(e['body'] if e else '');body.setMinimumHeight(160)
        d.buttons['save'].setEnabled(bool(title.text().strip()));title.textChanged.connect(lambda text:d.buttons['save'].setEnabled(bool(text.strip())))
        d.layout().insertWidget(2,title);d.layout().insertWidget(3,body);d.resize(760,480)
        def picked(choice):
            if choice!='save' or not title.text().strip():return
            if e:e.update(title=title.text().strip(),body=body.toPlainText())
            else:self.event_rows.append(dict(day=self.schedule_date.date().day(),date=self.schedule_date.date().toString('yyyy-MM-dd'),time='시간 미정',title=title.text().strip(),repeat='반복 없음 · 합성 시연',done=False,body=body.toPlainText()))
            self.refresh_day();self.refresh_week();self.refresh_month()
        self.open_custom(d,picked)
    def delete_event(self,source):
        e=self.selected_event(source)
        if not e:return
        def picked(choice):
            target=self.many_rows if e in self.many_rows else self.event_rows
            if choice=='confirm' and e in target:target.remove(e);self.refresh_day();self.refresh_week();self.refresh_month()
        self.prompt('일정 삭제 시연',e['title']+'\n이 합성 표시 항목만 삭제합니다. 반복 일정 수정 범위는 연결하지 않았습니다.',(('취소','cancel'),('삭제','confirm')),picked)

    def journal(self):
        return self.tabs(('업무 모아보기 · 제안','직접 작성 기록 · 기존'),(self.activity_journal,super().journal))
    def activity_journal(self):
        page,v=column(label('업무 기록과 나의 코멘트','section'))
        self.journal_date=date_edit();self.journal_loaded='2026-11-19'
        self.journal_date.dateChanged.connect(self.change_journal_date)
        self.log_count=label('가상 이벤트 '+str(len(LOGS))+'건 · 실시간 자동 수집 미연결','muted');self.log_count.setMinimumWidth(550)
        v.addWidget(row(self.journal_date,self.log_count,stretch=True))
        cards=row()
        self.journal_counts=[]
        for caption,val in (('출고 처리','1건'),('배차 관련','2건'),('증빙 처리','2건'),('파레트 기록','2건'),('마감 처리','1건'),('기준정보 수정','1건')):
            p,pv=box(caption);value=label(val,'section');pv.addWidget(value);self.journal_counts.append((value,val));cards.layout().addWidget(p,1)
        v.addWidget(cards)
        body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(18)
        history,hv=box('시간순 업무 기록');self.log_table=aligned(('시각','작업','기록'),[r[:3] for r in LOGS],height=64)
        self.log_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Fixed);self.log_table.setColumnWidth(0,100)
        self.log_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed);self.log_table.setColumnWidth(1,190);hv.addWidget(self.log_table,1)
        detail,dv=box('나의 코멘트');self.journal_comment=QPlainTextEdit();self.journal_comment.setPlaceholderText('자동 기록을 보완할 코멘트를 적으세요.');dv.addWidget(self.journal_comment,1)
        self.comment_state=label('코멘트 변경 없음','muted');dv.addWidget(self.comment_state)
        self.journal_comment.textChanged.connect(self.comment_changed)
        dv.addWidget(button('코멘트 저장',self.save_comment,primary=True))
        self.log_detail=text_view(LOGS[0][3]);self.log_detail.hide()
        show=button('선택 기록 상세 펼치기');show.setCheckable(True)
        show.toggled.connect(lambda checked:(self.log_detail.setVisible(checked),show.setText('선택 기록 상세 접기' if checked else '선택 기록 상세 펼치기')))
        dv.addWidget(show);dv.addWidget(self.log_detail,1)
        self.log_table.cellClicked.connect(lambda r,c:self.log_detail.setPlainText(LOGS[r][1]+'\n\n'+LOGS[r][2]+'\n\n'+LOGS[r][3]))
        h.addWidget(history,13);h.addWidget(detail,7);v.addWidget(body,1)
        v.addWidget(label('단순 조회·탭 이동은 기록하지 않습니다. 복사 ≠ 전송·배차 확정. 자동 수집·요약·저장 방식은 검토 대상입니다.','muted'));return page
    def comment_changed(self):
        self.comment_dirty=True;self.comment_state.setText('미저장 코멘트 · 이동 전 확인')
    def save_comment(self):
        self.comment_cache[self.journal_loaded]=self.journal_comment.toPlainText();self.comment_dirty=False
        self.comment_state.setText('코멘트를 시제품 안에 보관했습니다. 실제 업무일지는 변경하지 않았습니다.')
    def change_journal_date(self,value):
        new=value.toString('yyyy-MM-dd')
        def load():
            self.journal_loaded=new;self.journal_date.blockSignals(True);self.journal_date.setDate(value);self.journal_date.blockSignals(False)
            self.journal_comment.blockSignals(True);self.journal_comment.setPlainText(self.comment_cache.get(new,''));self.journal_comment.blockSignals(False)
            self.comment_dirty=False;self.comment_state.setText('코멘트 변경 없음')
            self.log_table.setRowCount(len(LOGS) if new=='2026-11-19' else 0)
            if new=='2026-11-19':
                for r,log in enumerate(LOGS):
                    for c,text in enumerate(log[:3]):self.log_table.setItem(r,c,QTableWidgetItem(text))
            self.log_detail.setPlainText('선택한 날짜의 가상 업무 기록입니다.' if new=='2026-11-19' else '이 날짜의 가상 업무 기록이 없습니다.')
            self.log_count.setText('가상 이벤트 '+str(len(LOGS) if new=='2026-11-19' else 0)+'건 · 실시간 자동 수집 미연결')
            for widget,val in self.journal_counts:widget.setText(val if new=='2026-11-19' else '0건')
        if self.comment_dirty:
            self.journal_date.blockSignals(True);self.journal_date.setDate(QDate.fromString(self.journal_loaded,'yyyy-MM-dd'));self.journal_date.blockSignals(False)
            self.prompt('미저장 코멘트','현재 날짜의 코멘트를 저장한 뒤 날짜를 바꿀까요?',(('계속 편집','continue'),('저장하고 이동','save')),lambda choice:(self.save_comment(),load()) if choice=='save' else None)
        else:load()

    def customers(self):
        page,v=column(label('거래처 · 장소','section'))
        self.customer_search=QLineEdit();self.customer_search.setPlaceholderText('거래처명 · 담당자 · 주소 검색')
        v.addWidget(row(self.customer_search,button('＋ 거래처 등록',lambda:self.open_editor('거래처 등록'),primary=True)))
        body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(18)
        listing,lv=box('거래처 목록');self.customer_table=aligned(('거래처','저장 구분','담당자'),[],height=80);lv.addWidget(self.customer_table,1)
        detail,dv=box('거래처 · 납품 장소 상세');self.customer_detail=text_view();dv.addWidget(self.customer_detail,1)
        dv.addWidget(row(button('거래처 수정',lambda:self.open_editor('거래처 수정')),button('장소 추가',lambda:self.open_editor('장소 등록'))))
        dv.addWidget(button('변경 이력',lambda:self.show_demo('거래처 변경 이력','합성 주소 수정 예시\n기준정보의 실제 연결·저장 정책은 이번 시안에서 바뀌지 않습니다.')))
        h.addWidget(listing,11);h.addWidget(detail,9);v.addWidget(body,1)
        self.customer_search.textChanged.connect(self.filter_customers);self.customer_table.cellClicked.connect(lambda r,c:self.select_customer(r));self.filter_customers();return page
    def filter_customers(self):
        self.customer_indices=[i for i,r in enumerate(self.customer_rows) if self.customer_search.text().strip() in ' '.join(r)]
        self.customer_table.setRowCount(len(self.customer_indices))
        for r,i in enumerate(self.customer_indices):
            for c,val in enumerate((self.customer_rows[i][0],self.customer_rows[i][2],self.customer_rows[i][3])):self.customer_table.setItem(r,c,QTableWidgetItem(val))
        if self.customer_indices:self.select_customer(0)
        else:self.customer_detail.setPlainText('조회된 내용이 없습니다.')
    def select_customer(self,r):
        self.customer_selected=self.customer_indices[r];a=self.customer_rows[self.customer_selected];self.customer_table.selectRow(r)
        self.customer_detail.setPlainText(f'{a[0]}\n\n사업자번호  {a[1]}\n저장 구분  {a[2]}\n\n납품 장소  사천 물류센터\n주소  {a[5]}\n담당자  {a[3]}\n연락처  {a[4]}\n\n장소는 거래처에 연결됩니다. 임시저장과 출고 선택 가능 여부는 기존 규칙에 따릅니다.')
    def products(self):
        page,v=column(label('제품 · 라벨','section'))
        search=QLineEdit();search.setPlaceholderText('제품명 · 규격 검색');v.addWidget(row(search,button('＋ 제품 등록',lambda:self.open_editor('제품 등록'),primary=True)))
        body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(18)
        listing,lv=box('제품 목록');t=aligned(('제품명','규격','박스당 수량'),[r[:3] for r in self.product_rows],(2,),height=80);self.product_table=t;lv.addWidget(t,1)
        detail,dv=box('선택 제품의 라벨 정보');title=label(self.product_rows[0][0],'section');self.product_title=title;dv.addWidget(title)
        types=QComboBox();self.product_label_types=types;types.addItems(('속라벨','박스 라벨'));dv.addWidget(row(label('라벨 종류','muted'),types))
        self.product_label_detail=text_view('제품  합성 종이컵 A\n규격  6.5온스\n\n속라벨\n칸 수  10\n한 줄당 제품 수량  25\n폼텍9  합성 등록 파일 예시\n\n적재 기준  확인된 값만 사용');dv.addWidget(self.product_label_detail,1)
        types.currentTextChanged.connect(lambda *_:self.render_product())
        t.cellClicked.connect(lambda r,c:(setattr(self,'product_selected',r),self.render_product()))
        search.textChanged.connect(lambda s:[t.setRowHidden(i,s.strip() not in ' '.join(r)) for i,r in enumerate(self.product_rows)])
        dv.addWidget(row(button('제품 · 라벨 수정',lambda:self.open_editor('제품 수정')),button('라벨 계산 예시',lambda:self.show_demo('라벨 계산 예시','합성 고정 결과: 속라벨 20개 / 용지 2장\n실제 계산기는 연결하지 않았습니다.'))))
        h.addWidget(listing,11);h.addWidget(detail,9);v.addWidget(body,1);return page
    def render_product(self):
        a=self.product_rows[getattr(self,'product_selected',0)];self.product_title.setText(a[0])
        self.product_label_detail.setPlainText('제품  '+a[0]+'\n규격  '+a[1]+'\n박스당 제품 수량  '+a[2]+'\n\n라벨 종류  '+self.product_label_types.currentText()+'\n\n합성 라벨 입력 예시\n칸 수 10 / 한 줄당 제품 수량 25\n\n적재 기준  '+a[4]+'\n\n계산·파일 실행은 연결하지 않았습니다.')
    def refresh_products(self):
        self.product_table.setRowCount(len(self.product_rows))
        for r,a in enumerate(self.product_rows):
            for c,text in enumerate(a[:3]):self.product_table.setItem(r,c,QTableWidgetItem(text))
    def prices(self):
        page,v=column(label('거래처별 단가','section'))
        customer=QComboBox();customer.addItems(('전체 거래처','합성 거래처 A','합성 거래처 B'))
        query=QLineEdit();query.setPlaceholderText('품목명 · 규격 검색');v.addWidget(row(customer,query,button('단가 입력 시연',lambda:self.show_demo('거래처 단가 입력','거래처 기본 단가와 이번 출고의 적용 단가는 구분합니다. 새 가격·금액은 추정하지 않습니다.'))))
        t=aligned(('거래처','품목명','규격','박스당 단가','적용 정보'),(('합성 거래처 A','합성 종이컵 A','6.5온스','15,000원','합성 기본 단가 예시'),('합성 거래처 B','합성 종이컵 A','6.5온스','확인 필요','미입력')), (3,));v.addWidget(t,1)
        values=[('합성 거래처 A','합성 종이컵 A'),('합성 거래처 B','합성 종이컵 A')]
        def refresh(*_):
            for i,r in enumerate(values):t.setRowHidden(i,(customer.currentIndex()>0 and customer.currentText()!=r[0]) or query.text().strip() not in r[1])
        customer.currentIndexChanged.connect(refresh);query.textChanged.connect(refresh)
        v.addWidget(label('부가세 별도 · 기존 기록 출처와 적용 범위를 확인합니다. 단가·금액을 자동 확정하지 않습니다.','muted'));return page
    def companies(self):
        page,v=column(label('우리 업체','section'));body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(18)
        listing,lv=box('업체 목록');t=aligned(('업체','표시 이름'),(('지우','지우 · 합성 설정 예시'),('현대크린상사','현대크린상사 · 합성 설정 예시')));lv.addWidget(t,1)
        detail,dv=box('선택 업체 정보');self.company_detail=text_view('지우 · 합성 설정 예시\n\n회사명 표기\n지우\n\n담당·연락처\n합성 담당자 / 미입력\n\n문서 표기와 연결 정보를 구분합니다.');dv.addWidget(self.company_detail,1)
        t.cellClicked.connect(lambda r,c:self.company_detail.setPlainText(t.item(r,1).text()+'\n\n회사명 표기\n'+t.item(r,0).text()+'\n\n담당·연락처\n합성 정보\n\n원래 회사 설정은 변경하지 않습니다.'))
        dv.addWidget(button('업체 정보 수정 시연',lambda:self.show_demo('업체 정보 수정','회사명·문서 표기·연락처 입력을 그룹으로 분리하는 위치입니다. 실제 설정은 변경하지 않습니다.')))
        h.addWidget(listing,9);h.addWidget(detail,11);v.addWidget(body,1);return page

    def dispatch_view(self):
        if self._detail_build:return super().dispatch_view()
        page,v=column(label('배차 현황 · 여러 출고의 접수 상태 비교','section'),label('이 화면: 대상을 찾고 비교하기  /  출고 상세 배차 탭: 선택한 한 건의 요청문·확정 정보 처리','muted'))
        filters=QComboBox();filters.addItems(('전체 접수 상태','미접수','접수'));search=QLineEdit();search.setPlaceholderText('거래처 · 하차지 검색');v.addWidget(row(search,filters))
        self.dispatch_table=aligned(('거래처','상차일시','하차지','접수 상태','수단','확정 정보'),DISPATCH,height=76);v.addWidget(self.dispatch_table,1)
        def refresh(*_):
            for i,r in enumerate(DISPATCH):self.dispatch_table.setRowHidden(i,search.text().strip() not in ' '.join(r) or (filters.currentIndex()>0 and r[3]!=filters.currentText()))
        search.textChanged.connect(refresh);filters.currentIndexChanged.connect(refresh)
        self.dispatch_detail=label('선택한 출고: 합성 거래처 A · 요청문과 확정 정보는 출고 상세에서 처리합니다.','muted');v.addWidget(self.dispatch_detail)
        self.dispatch_table.cellClicked.connect(lambda r,c:self.dispatch_detail.setText('선택한 출고: '+DISPATCH[r][0]+' · '+DISPATCH[r][3]))
        v.addWidget(row(button('선택 출고의 배차 탭 열기',self.open_dispatch_detail,primary=True),button('이 화면의 역할',lambda:self.show_demo('배차 현황 역할 · 제안','여러 출고의 대기·접수 상태를 비교하고 처리할 한 건을 찾는 목록입니다.\n요청문 편집·기사·차량·운임 입력은 기존 출고 상세에 둡니다.\n독립 화면 유지 또는 합치기는 사용자 검토 후 결정합니다.')),stretch=True));return page
    def open_dispatch_detail(self):
        row=max(0,self.dispatch_table.currentRow())
        if self.dispatch_table.isRowHidden(row):row=next((i for i in range(len(DISPATCH)) if not self.dispatch_table.isRowHidden(i)),None)
        if row is None:self.show_demo('선택 출고 없음','조회된 출고가 없습니다.');return
        customer=DISPATCH[row][0]
        index=next(i for i,r in enumerate(SHIPMENTS) if r['customer']==customer and r['day']==TODAY)
        self.shipping_tabs.setCurrentIndex(0);self.show_shipment(index);self.detail_tabs.setCurrentIndex(2)

    def proof_view(self,compact=False):
        if self._detail_build:return super().proof_view(compact)
        page,v=column(label('증빙 검수 대기 · 여러 출고에서 처리 대상 찾기','section'),label('이 화면: 미첨부·미검수 대상을 찾기  /  출고 상세 증빙 탭: 파일별 원문·대조·내용 확인','muted'))
        query=QLineEdit();query.setPlaceholderText('거래처 · 증빙 종류 검색');v.addWidget(query)
        self.proof_table=aligned(('출고','일정','필요 증빙','검수 상태','확인 사유'),PROOFS,height=80)
        for r in range(self.proof_table.rowCount()):
            for c in range(self.proof_table.columnCount()):self.proof_table.item(r,c).setBackground(QColor('#4D4329'))
        v.addWidget(self.proof_table,1)
        query.textChanged.connect(lambda s:[self.proof_table.setRowHidden(i,s.strip() not in ' '.join(r)) for i,r in enumerate(PROOFS)])
        v.addWidget(label('확인할 증빙을 선택해 상세에서 이어갑니다. 내용 확인 저장·업무 완료·다음 이동은 분리합니다.','muted'))
        v.addWidget(row(button('선택 출고의 증빙 탭 열기',self.open_proof_detail,primary=True),button('연속 검수 진입 시연',lambda:self.show_demo('증빙 연속 검수','현재 조회 대상 전체를 수집하는 기존 기능의 진입점 제안입니다.\n이번 시제품에서는 대상 목록·원본 파일·OCR을 연결하지 않습니다.')),button('이 화면의 역할',lambda:self.show_demo('증빙 검수 역할 · 제안','여러 출고의 미처리 사유를 살피고 선택한 출고로 이동합니다.\n원문 파일별 확인과 업무 완료를 목록에서 자동 처리하지 않습니다.')),stretch=True));return page
    def open_proof_detail(self):
        row=max(0,self.proof_table.currentRow())
        if self.proof_table.isRowHidden(row):row=next((i for i in range(len(PROOFS)) if not self.proof_table.isRowHidden(i)),None)
        if row is None:self.show_demo('선택 출고 없음','조회된 출고가 없습니다.');return
        customer=PROOFS[row][0]
        index=next(i for i,r in enumerate(SHIPMENTS) if r['customer']==customer)
        self.shipping_tabs.setCurrentIndex(0);self.show_shipment(index);self.detail_tabs.setCurrentIndex(3)

    def general_settings(self):
        page,v=column(label('일반 설정','section'),label('이 화면의 값은 시제품 내부에서만 바뀝니다. Windows 등록·전역 단축키는 변경하지 않습니다.','muted'))
        launch,lv=box('실행 · 입력');self.startup_preview=QCheckBox('Windows 시작 시 업무돌이 실행');lv.addWidget(self.startup_preview)
        self.hotkey_preview=QLineEdit('Ctrl+F2');lv.addWidget(row(label('화면 캡처 단축키','muted'),self.hotkey_preview));v.addWidget(launch)
        appearance,av=box('화면');av.addWidget(label('차콜 다크 · 이번 수정 검토 대상','section'));av.addWidget(label('라이트 테마 N30~N34는 이번 최종 검토에서 보류합니다.','muted'));v.addWidget(appearance)
        v.addStretch();self.settings_notice=label('미변경','muted');actions=row(self.settings_notice,button('시제품 설정 저장',lambda:self.settings_notice.setText('시제품 내부 반영 · 실제 설정은 변경하지 않았습니다.'),primary=True));actions.layout().setStretch(0,1);v.addWidget(actions);return page
    def user_settings(self):
        page,v=column(label('사용자 정보','section'),label('작업 기록에 표시할 사용자를 확인하는 배치입니다. 계정·권한 기능은 추가하지 않습니다.','muted'))
        v.addWidget(group('사용자 기본 정보',(('표시 이름','김업무 · 합성 사용자'),('사용자 ID','합성 사용자 예시'))))
        info,iv=box('사용 위치');iv.addWidget(label('로컬 PC · 합성 사용자 정보','section'));iv.addWidget(label('실제 사용자 설정·업무 이력은 읽거나 수정하지 않았습니다.','muted'));v.addWidget(info)
        v.addStretch();actions=row(button('변경 취소 시연',lambda:self.show_demo('입력 유지','이 시제품의 사용자 정보 입력만 확인합니다.')),button('시제품 정보 저장',lambda:self.show_demo('사용자 정보 저장 시연','합성 사용자 정보의 저장 안내입니다. 실제 설정 파일에는 쓰지 않습니다.'),primary=True));actions.layout().insertStretch(0,1);v.addWidget(actions);return page
    def backup_settings(self):
        page,v=column(label('백업 · 복원','section'),label('백업은 현재 자료를 보관, 복원은 선택한 보관본으로 되돌리는 작업입니다. 이 화면은 시연 전용입니다.','muted'))
        body=QWidget();h=QHBoxLayout(body);h.setContentsMargins(0,0,0,0);h.setSpacing(18)
        backup,bv=box('1. 현재 자료 백업');bv.addWidget(label('출고 · 업무일지 · 달력','section'))
        bv.addWidget(text_view('합성 자료 묶음\n\n백업에는 DB와 첨부 자료, 복원에 필요한 정보를 함께 보관합니다.\n\n자동 백업·보관 정책은 기존 기능을 유지합니다.'),1)
        self.backup_notice=label('백업 파일은 생성하지 않습니다.','muted');bv.addWidget(self.backup_notice)
        bv.addWidget(button('지금 통합 백업 · 시연',lambda:self.backup_notice.setText('백업 결과 표시 예시 · 실제 파일 생성 없음'),primary=True))
        restore,rv=box('2. 보관본 검사 · 복원');self.backup_selector=QComboBox();self.backup_selector.addItems(('합성 정상 백업 · 2026.11.19','합성 손상 백업 · 실패 예시'));rv.addWidget(self.backup_selector)
        self.restore_detail=text_view('선택 보관본\n2026.11.19 08:30\n\n포함 모듈\n출고 · 업무일지 · 달력\n\n복원 영향\n현재 데이터가 선택한 보관본으로 바뀝니다. 실제 복원 전 확인·보관·검증은 기존 기능을 연결해야 합니다.');rv.addWidget(self.restore_detail,1)
        rv.addWidget(row(button('무결성 검사 · 시연',self.check_backup),button('복원 확인 · 시연',self.confirm_restore)))
        h.addWidget(backup,1);h.addWidget(restore,1);v.addWidget(body,1);return page
    def check_backup(self):
        ok=self.backup_selector.currentIndex()==0
        self.show_demo('무결성 검사 시연','정상 검사 결과의 표시 예시입니다. 실제 백업 파일을 읽지 않았습니다.' if ok else '손상된 보관본의 오류 표시 예시입니다. 복원하지 않습니다.')
    def confirm_restore(self):
        if self.backup_selector.currentIndex()!=0:self.show_demo('복원 불가 예시','선택한 합성 보관본은 손상 예시입니다.');return
        self.prompt('통합 복원 확인 · 시연','출고·업무일지·달력을 선택한 보관본으로 되돌리는 확인창입니다.\n현재 자료의 복원 전 보관과 무결성 확인이 필요합니다.\n이 시제품에서는 실제 파일을 읽거나 복원하지 않습니다.',(('취소','cancel'),('복원 시연','confirm')),lambda choice:self.show_demo('복원 시연 안내','확인 절차의 UI만 시연했습니다. 실제 복원은 실행하지 않았습니다.') if choice=='confirm' else None)

class Window(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 UI/UX 1차 수정 · 합성 시제품')
        self.surface=Surface();central=QWidget();v=QVBoxLayout(central);v.setContentsMargins(8,8,8,8)
        v.addWidget(label('UI 검토 전용 · 실제 업무/DB 미연결 · N04 재검토 대기 / N22·N23 유지 / 라이트 보류','muted'))
        viewport=QScrollArea();viewport.setWidget(self.surface);viewport.setWidgetResizable(False);v.addWidget(viewport,1)
        self.setCentralWidget(central);self.resize(1500,950)
    def closeEvent(self,event):
        if self.surface.editor_dirty:event.ignore();self.surface.ask_leave(self.close)
        elif self.surface.comment_dirty:
            event.ignore();self.surface.prompt('미저장 코멘트','코멘트를 저장한 뒤 닫을까요?',(('계속 편집','continue'),('저장하고 이동','save')),lambda choice:(self.surface.save_comment(),self.close()) if choice=='save' else None)
        else:event.accept()

def main():
    app=QApplication.instance() or QApplication([]);f=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf')
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(f)[0],11));w=Window();w.show();return app.exec()

if __name__=='__main__':raise SystemExit(main())
