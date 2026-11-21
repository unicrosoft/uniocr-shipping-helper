"""v1.3 design expansion only. Existing memory-only prototype flows are reused."""
from pathlib import Path
import importlib.util,sys
HERE=Path(__file__).resolve().parent
PREVIOUS=HERE.parent/'workdori-readable-light-v13'
sys.path.insert(0,str(PREVIOUS))
spec=importlib.util.spec_from_file_location('readability_v13',PREVIOUS/'app.py')
base=importlib.util.module_from_spec(spec);sys.modules[spec.name]=base;spec.loader.exec_module(base)
h=base.h;C=base.C;load_fonts=base.load_fonts;tabular=base.tabular;icon=base.icon;GridDelegate=base.GridDelegate
from PySide6.QtCore import Qt,QSize,QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QLineEdit,QPlainTextEdit,QDateEdit,QTableWidget,QTableWidgetItem,
    QVBoxLayout,QScrollArea,QComboBox,QMainWindow,QGridLayout,QListWidget)

SCREENS={
 'N01':('홈','홈'), 'N02':('출고','출고 조회'), 'N03':('출고','월·일 날짜 독립'),
 'N04':('출고','출고 상세 · 재검토 대상'), 'N05':('출고','출고 등록'),
 'N06':('출고','미저장 변경 확인'), 'N07':('출고','저장 실패 안내'),
 'N08':('파레트','AJ 전표 목록'), 'N09':('파레트','AJ 전표 등록'), 'N10':('파레트','KPP 관리'),
 'N11':('마감·정산','마감·정산'), 'N12':('일정·업무','달력 및 할 일'),
 'N13':('일정·업무','주력 · 기존 시제품 구조'), 'N14':('일정·업무','일력'),
 'N15':('일정·업무','업무일지'), 'N16':('기준정보','거래처 관리'),
 'N17':('기준정보','제품 관리'), 'N18':('기준정보','거래처별 단가'), 'N19':('기준정보','우리 업체'),
 'N20':('기준정보','거래처 등록'), 'N21':('기준정보','제품 편집'),
 'N22':('문서 인식','UniOCR · 기존 구조 유지'), 'N23':('문서 인식','요청서 검수 · 기존 구조 유지'),
 'N24':('출고','배차 현황 · 설계 미확정'), 'N25':('출고','증빙 대기 · 설계 미확정'),
 'N26':('설정','일반 설정'), 'N27':('설정','사용자 정보'), 'N28':('설정','백업 및 복원'),
 'N29':('출고','조회 결과 없음')}
for code in base.SCREENS:SCREENS[code]=base.SCREENS[code]

def layout_snapshot(root):
    result=[]
    for w in (root,*root.findChildren(QWidget)):
        layout=w.layout()
        if layout:
            m=layout.contentsMargins()
            result.append((layout,(m.left(),m.top(),m.right(),m.bottom()),layout.spacing(),
                (layout.horizontalSpacing(),layout.verticalSpacing()) if isinstance(layout,QGridLayout) else None))
    return result

class Surface(base.Surface):
    def __init__(self):
        self.current_code='N01';self._ocr_layouts=[]
        super().__init__()
        for key in ('문서 인식','설정'):
            self.nav_buttons[key].setEnabled(True)
            self.nav_buttons[key].setToolTip('전체 화면 디자인 검토 · 합성 자료만 사용합니다.')
        self.mark_version()
    def mark_version(self):
        if getattr(self,'_footer_original',None) is not None:
            self._footer_label.setText(self._footer_original.replace('v1.2','v1.3'))
    def documents(self):
        # Same builders, fields, control order and 5:4 source/review split.
        page=h.Surface.documents(self);page.setObjectName('protectedOCR')
        page.setStyleSheet(base.base.stylesheet())
        self._ocr_layouts=layout_snapshot(page)
        return page
    def restore_ocr_spacing(self):
        for layout,margins,spacing,grid in self._ocr_layouts:
            layout.setContentsMargins(*margins)
            if grid:layout.setHorizontalSpacing(grid[0]);layout.setVerticalSpacing(grid[1])
            else:layout.setSpacing(spacing)
    def apply_grid(self,root):
        super().apply_grid(root);self.restore_ocr_spacing()
    def apply_skin(self,root):
        super().apply_skin(root);self.restore_ocr_spacing()
        # QListWidget uses the same stable 400/600 text plan as the data tables.
        if root is not None:
            for listing in [w for w in (root,*root.findChildren(QWidget)) if isinstance(w,QListWidget)]:
                if not isinstance(listing.itemDelegate(),GridDelegate):listing.setItemDelegate(GridDelegate(listing))
                for i in range(listing.count()):listing.item(i).setSizeHint(QSize(0,80))
            for table in [w for w in (root,*root.findChildren(QWidget)) if isinstance(w,QTableWidget) and w.property('detailItems')]:
                alignment=Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter
                table.horizontalHeaderItem(2).setTextAlignment(alignment)
                for i in range(table.rowCount()):table.item(i,2).setTextAlignment(alignment)
        self.finish_expanded_view()
    def detail_page(self):
        page=super().detail_page()
        table=self.detail_tabs.widget(1).findChild(QTableWidget);table.setProperty('detailItems',True)
        # The original prototype passed five synthetic strings as five rows,
        # so QTableWidget displayed their individual characters. Preserve the
        # same five illustrative values as the intended single item row.
        values=('합성 종이컵','6.5온스','65','거래처 적용 단가','합성 금액 예시')
        table.setRowCount(1)
        for col,value in enumerate(values):
            item=QTableWidgetItem(value);item.setToolTip(value);table.setItem(0,col,item)
        self.detail_item_table=table
        return page
    def finish_expanded_view(self):
        if hasattr(self,'week_header'):
            self.week_header.setVisible(self.calendar_views.currentIndex()==1)
        # Approved representative views retain their exact v1.3 appearance.
        if self.current_code in ('N01','N02','N05','N08','N10','N11','N12','N16'):return
        if not hasattr(self,'stack'):return
        if self.current_code=='N13' and hasattr(self,'week_table') and hasattr(self,'calendar_views'):
            page=self.calendar_views.widget(1)
            if not hasattr(self,'week_header'):
                self.week_header=page.layout().itemAt(0).widget();page.layout().removeWidget(self.week_header)
                self.calendar_views.setCornerWidget(self.week_header,Qt.Corner.TopRightCorner)
                self.week_header.show()
            self.week_table.horizontalHeader().setFixedHeight(48)
            self.week_table.verticalHeader().setDefaultSectionSize(64)
            self.week_table.setFixedHeight(7*64+56)
            page.layout().setSpacing(8)
            page.layout().itemAt(1).widget().layout().itemAt(1).widget().layout().setSpacing(8)
        for date in self.stack.currentWidget().findChildren(QDateEdit) if self.stack.currentWidget() else ():
            date.setMinimumHeight(48);date.lineEdit().setMinimumHeight(0)
            date.setStyleSheet('QDateEdit {padding:0px 16px;} QDateEdit QLineEdit {padding:0;border:none;background:transparent;}')
    def dispatch_view(self):
        page=super().dispatch_view()
        if not self._detail_build:
            page.layout().insertWidget(1,self.design_notice('설계 검토 중 · 독립 목록 유지/통합 여부 미확정 · 실제 접수·자동 배차 미연결'))
        else:self.scroll_detail_body(page,1)
        return page
    def proof_view(self,compact=False):
        page=super().proof_view(compact)
        if not self._detail_build:
            page.layout().insertWidget(1,self.design_notice('설계 검토 중 · 목록과 파일 검수의 역할 미확정 · 자동 승인·완료·이동 없음'))
        else:self.scroll_detail_body(page,2)
        return page
    def scroll_detail_body(self,page,fixed_rows):
        # Preserve every control and action; scroll the long content rather than
        # collapsing the data table to an unreadable header-only viewport.
        layout=page.layout();actions=[]
        for _ in range(fixed_rows):actions.insert(0,layout.takeAt(layout.count()-1).widget())
        body,v=h.column()
        while layout.count():
            item=layout.takeAt(0)
            if item.widget():v.addWidget(item.widget())
        for table in body.findChildren(QTableWidget):table.setMinimumHeight(64+table.rowCount()*80+8)
        area=h.scroll(body);page.body_scroll=area;layout.addWidget(area,1)
        for action in actions:layout.addWidget(action)
    def design_notice(self,text):
        notice=h.label(text);notice.setProperty('designNotice',True)
        notice.setStyleSheet('background:#E8F0FF;color:#155EEF;border:1px solid #155EEF;border-radius:8px;padding:16px;')
        return notice
    def week_calendar(self):
        page=super().week_calendar()
        # The compact 64px rows still fit two 18px text lines; all seven days
        # remain visible and the list/detail retain their own scrolling.
        self.week_table.setMinimumHeight(0);self.week_table.setMaximumHeight(16777215)
        self.week_table.setColumnWidth(2,128)
        return page
    def calendar_todo(self):
        page=super().calendar_todo()
        self.calendar_views.currentChanged.connect(self.calendar_view_changed)
        return page
    def calendar_view_changed(self,index):
        self.current_code=('N12','N13','N14')[index]
        self.apply_skin(self.calendar_views.currentWidget());self.apply_grid(self);self.finish_expanded_view()
    def select_week_day(self,day):
        super().select_week_day(day)
        self.apply_skin(self.week_events)
    def refresh_day(self):
        super().refresh_day()
        self.apply_skin(self.day_events)
    def tabs(self,names,builders):
        tabs=super().tabs(names,builders)
        def styled():
            self.apply_skin(tabs.currentWidget())
            if getattr(self,'_type_ready',False):self.apply_typography(self)
        tabs.currentChanged.connect(lambda _:QTimer.singleShot(0,styled))
        return tabs
    def general_settings(self):
        page=super().general_settings()
        for label in page.findChildren(QLabel):
            if label.text()=='차콜 다크 · 이번 수정 검토 대상':label.setText('고가시성 라이트 · v1.3 공통 디자인')
            elif 'N30~N34' in label.text():label.setText('기존 차콜 시안은 별도 보존합니다. 이 화면은 테마를 실제 설정에 저장하지 않습니다.')
        return page
    def open_editor(self,kind):
        super().open_editor(kind)
        if self.active_editor is not None and kind.startswith('출고'):
            self.item_table.setMinimumHeight(256)
            for col,width in ((1,168),(2,128),(3,96),(4,192)):self.item_table.setColumnWidth(col,width)
    def show_screen(self,code):
        if self.dialog is not None:return
        if self.editor_dirty:
            self.ask_leave(lambda:self.show_screen(code));return
        if self.comment_dirty and SCREENS[code][0]!=self.current_nav:
            self.prompt('미저장 코멘트','코멘트를 저장하고 이동할까요? × 또는 계속 편집을 누르면 입력을 유지합니다.',
                (('계속 편집','continue'),('저장하고 이동','save')),
                lambda choice:(self.save_comment(),self.show_screen(code)) if choice=='save' else None);return
        if self.active_editor is not None:self.return_editor()
        self.current_code=code
        nav,title=SCREENS[code];self.navigate(nav)
        if code in ('N02','N03','N29'):
            self.shipping_tabs.setCurrentIndex(0);self.back_to_lists();self.empty_scene=code=='N29'
            if code=='N03':self.day_input.setDate(h.QDate(2026,10,29))
            self.refresh_lists()
        elif code=='N04':self.shipping_tabs.setCurrentIndex(0);self.show_shipment(self.selected_record);self.detail_tabs.setCurrentIndex(0)
        elif code in ('N05','N06','N07'):
            self.open_editor('출고 수정' if code=='N06' else '출고 등록')
            if code=='N06':self.editor_inputs['거래처'].setText('보호할 합성 입력');self.mark_dirty();self.navigate('홈')
            elif code=='N07':
                self.editor_inputs['거래처'].clear();self.editor_inputs['출고 회사'].clear();self.mark_dirty();self.request_save()
        elif code in ('N08','N09','N10'):
            self.pages['파레트'].setCurrentIndex(1 if code=='N10' else 0)
            if code=='N09':self.open_editor('AJ 전표 등록')
        elif code in ('N12','N13','N14','N15'):
            self.pages['일정·업무'].setCurrentIndex(1 if code=='N15' else 0)
            if code!='N15':self.calendar_views.setCurrentIndex(('N12','N13','N14').index(code))
        elif code in ('N16','N17','N18','N19','N20','N21'):
            self.pages['기준정보'].setCurrentIndex(1 if code in ('N17','N21') else 2 if code=='N18' else 3 if code=='N19' else 0)
            if code in ('N20','N21'):self.open_editor('거래처 등록' if code=='N20' else '제품 수정')
        elif code in ('N22','N23'):self.pages['문서 인식'].setCurrentIndex(0 if code=='N22' else 1)
        elif code in ('N24','N25'):self.shipping_tabs.setCurrentIndex(1 if code=='N24' else 2)
        elif code in ('N26','N27','N28'):self.pages['설정'].setCurrentIndex(('N26','N27','N28').index(code))
        self.page_title.setText(title);self.apply_skin(self.stack.currentWidget());self.apply_grid(self);self.apply_typography(self)
        self.finish_expanded_view();self.finish_views();self.mark_version()

class Window(base.Window):
    def __init__(self):
        QMainWindow.__init__(self);self.setWindowTitle('업무돌이 · v1.3 전체 화면 디자인 검토')
        self.surface=Surface();container=QWidget();v=QVBoxLayout(container)
        self.preview_selector=QComboBox();self.preview_selector.addItems([k+' · '+value[1] for k,value in SCREENS.items()])
        self.preview_selector.currentTextChanged.connect(lambda value:self.surface.show_screen(value.split(' · ')[0]))
        v.addWidget(self.preview_selector);area=QScrollArea();area.setWidget(self.surface);v.addWidget(area,1);self.setCentralWidget(container);self.resize(1600,1000)
    def closeEvent(self,event):
        if self.surface.comment_dirty:
            event.ignore();self.surface.prompt('미저장 코멘트','코멘트를 저장하고 닫을까요? × 또는 계속 편집은 입력을 유지합니다.',
                (('계속 편집','continue'),('저장하고 닫기','save')),
                lambda choice:(self.surface.save_comment(),self.close()) if choice=='save' else None)
        else:super().closeEvent(event)

def main():
    app=QApplication.instance() or QApplication([]);load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(tabular(font))
    w=Window();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
