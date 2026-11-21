"""Render the prototype and verify only UI navigation/geometry using fake data."""
import argparse,json,sys
from pathlib import Path
from PySide6.QtCore import Qt,QDate,QPoint
from PySide6.QtGui import QFont,QFontDatabase
from PySide6.QtWidgets import QApplication,QPushButton,QScrollArea
from PySide6.QtTest import QTest
from prototype import DesignSurface
from model import NAVIGATION,SHIPMENTS,EXAMPLE_SHIPMENT


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=False)
    app=QApplication([]);font_id=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf')
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0],11))
    def audit(event,args):
        if event=='sqlite3.connect':raise AssertionError('No SQLite access in UI prototype')
    sys.addaudithook(audit)
    w=DesignSurface();w.show();checks=[];shots=[]
    def settle():app.processEvents();QTest.qWait(40);app.processEvents()
    def check(ok,name):
        checks.append({'name':name,'passed':bool(ok)})
        if not ok:raise AssertionError(name)
    def shot(name,title,widget=None,reference=None):
        settle();widget=widget or w;path=output/(name+'.png');check(widget.grab().save(str(path)),'capture '+name)
        if widget is w:
            outside=[]
            for b in w.findChildren(QPushButton):
                if not b.isVisibleTo(w):continue
                parent=b.parentWidget();inside_scroll=False
                while parent is not None and parent is not w:
                    if isinstance(parent,QScrollArea):inside_scroll=True;break
                    parent=parent.parentWidget()
                if not inside_scroll:
                    top=b.mapTo(w,QPoint(0,0));bottom=b.mapTo(w,b.rect().bottomRight())
                    if not w.rect().contains(top) or not w.rect().contains(bottom):outside.append(b.text())
            check(not outside,'fixed controls fit 1080 canvas '+name+str(outside))
        shots.append({'name':name,'title':title,'file':path.name,'theme':w.theme,'reference_page':reference,'size':[widget.grab().width(),widget.grab().height()]})
    def select_tab(tabs,index):tabs.setCurrentIndex(index);settle()
    check(w.current_nav=='홈','first view is Home')
    check(tuple(w.nav_buttons)==NAVIGATION+('설정',),'seven primary menus and fixed settings; no stock')
    shot('01-home-dark','홈 · 오늘 출고 / 증빙 / 일정',reference=4)
    QTest.mouseClick(w.nav_buttons['출고'],Qt.MouseButton.LeftButton);settle()
    check(not w.sync.isChecked() and w.month==(2026,11) and w.day_input.date()==QDate(2026,11,19),'initial month and today; linking off')
    shot('02-shipping-dark','출고 · 월별과 일별 동시 표시',reference=5)
    w.search.setText('합성 거래처 A');settle()
    check(w.month_table.rowCount()==1 and w.day_table.rowCount()==1,'common search applies to both lists')
    w.search.clear();w.day_input.setDate(QDate(2026,10,29));settle()
    check(w.month==(2026,11) and w.day_table.rowCount()==1,'unlinked day change keeps monthly scope')
    shot('03-shipping-separate-scopes','출고 · 다른 월과 일 범위 표시',reference=2)
    w.sync.setChecked(True);settle();check(w.month==(2026,10),'link uses selected daily month')
    check(not w.month_prev.isEnabled() and '미확정' in w.sync_note.text(),'undecided linked manual month precedence is marked demo-only')
    w.sync.setChecked(False);settle();check(w.month==(2026,11),'unlink resets monthly scope to this month')
    w.month_table.verticalScrollBar().setValue(320);settle();position=w.month_table.verticalScrollBar().value()
    w.show_shipment(EXAMPLE_SHIPMENT);settle()
    check(w.detail_tabs.currentIndex()==0 and w.right_stack.currentIndex()==1,'selection opens right detail at Overview')
    shot('04-shipping-detail-dark','출고 · 월별 유지와 개요 기본 상세',reference=6)
    w.back_to_lists();settle()
    check(w.day_input.date()==QDate(2026,10,29) and w.month_table.verticalScrollBar().value()==position,'return restores prior day and monthly scroll instead of today')
    w.day_input.setDate(QDate(2026,11,19));w.month_table.verticalScrollBar().setValue(0);w.show_shipment(EXAMPLE_SHIPMENT)
    w.open_editor('출고 수정');settle()
    check(w.active_editor.width()>1500 and w.active_editor.height()>700,'editor uses wide body instead of small popup')
    shot('05-shipping-editor-dark','출고 · 넓은 본문 등록·수정',reference=7)
    w.editor_inputs['거래처'].setText('입력 보호 합성 거래처');w.editor_inputs['거래처'].textEdited.emit('입력 보호 합성 거래처')
    w.navigate('홈');settle();check(w.leave_dialog is not None,'dirty navigation opens three-choice guard')
    shot('06-unsaved-dialog','미저장 변경 · 세 가지 선택',w.leave_dialog,3)
    check({b.text() for b in w.leave_dialog.findChildren(__import__('PySide6.QtWidgets',fromlist=['QPushButton']).QPushButton)}=={'계속 편집','저장하지 않고 이동','저장하고 이동'},'exact unsaved actions')
    w.leave_dialog.pick('continue');settle();check(w.active_editor is not None and w.editor_inputs['거래처'].text()=='입력 보호 합성 거래처','continue retains edited input')
    w.fail_save=True;w.navigate('홈');settle();w.leave_dialog.pick('save');settle()
    check(w.active_editor is not None and w.editor_dirty and w.editor_error.isVisible(),'failed simulated save keeps input and does not navigate')
    shot('07-save-failure','저장 실패 예시 · 입력 유지',reference=14)
    w.fail_save=False;w.navigate('홈');settle();w.leave_dialog.pick('discard');settle()
    check(w.current_nav=='홈' and not w.editor_dirty,'discard navigates without modifying fixture records')
    w.navigate('출고');w.open_editor('출고 수정');w.editor_inputs['거래처'].setText('메모리 저장 예시');w.mark_dirty();w.save_editor();settle()
    check(w.saved_previews['출고 수정']['거래처']=='메모리 저장 예시' and w.right_stack.currentIndex()==1,'prototype save returns to previous detail using memory only')
    w.saved_previews.clear();w.navigate('파레트');select_tab(w.pages['파레트'],0)
    shot('08-aj-list','파레트 · AJ 전표 목록',reference=8)
    w.open_editor('AJ 전표 등록');shot('09-aj-editor','AJ 전표 · 넓은 등록·확인 화면',reference=8);w.return_editor()
    select_tab(w.pages['파레트'],1);shot('10-kpp','KPP · 전체 잔량과 장소별 이동',reference=9)
    w.navigate('마감·정산');settle()
    check(len(w.closing_panels)==3 and all(p.isVisible() for p in w.closing_panels),'three closing columns coexist')
    before=[p.mapTo(w,QPoint()).y() for p in w.closing_totals]
    for t in w.closing_tables:t.verticalScrollBar().setValue(t.verticalScrollBar().maximum())
    settle();check(before==[p.mapTo(w,QPoint()).y() for p in w.closing_totals],'closing totals remain fixed while each detail scrolls')
    check(w.closing_tables[2].item(0,0).background().color().alpha()==102,'AJ modified-row orange alpha is exactly 40 percent')
    for t in w.closing_tables:t.verticalScrollBar().setValue(0)
    shot('11-closing-dark','마감·정산 · 가로 3영역과 고정 총계',reference=10)
    w.closing_tables[0].verticalScrollBar().setValue(220);saved_scroll=w.closing_tables[0].verticalScrollBar().value();w.open_closing_detail();settle()
    w.navigate('마감·정산');settle();check(w.closing_tables[0].verticalScrollBar().value()==saved_scroll,'closing detail return retains closing scroll')
    w.navigate('일정·업무');settle()
    cw,tw=w.calendar_region.width(),w.todo_region.width();check(abs(cw-2*tw)<=1,'calendar and todo body widths are exactly 2 to 1')
    shot('12-calendar-todo-dark','일정·업무 · 달력 2 : 할 일 1',reference=11)
    select_tab(w.calendar_views,1);settle();xs=[x.mapTo(w,QPoint()).x() for x in w.week_columns]
    check(len(xs)==7 and all(a<b for a,b in zip(xs,xs[1:])),'week remains seven horizontal independent scroll areas')
    shot('13-calendar-week','일정·업무 · 주력 7열',reference=13)
    select_tab(w.calendar_views,2);shot('14-calendar-day','일정·업무 · 일력',reference=13)
    select_tab(w.pages['일정·업무'],1);shot('15-journal','일정·업무 · 넓은 업무일지',reference=13)
    w.navigate('기준정보')
    for i,name,title in ((0,'16-customers','기준정보 · 거래처와 장소'),(1,'17-products','제품 · 라벨 종류별 정보'),(2,'18-prices','기준정보 · 거래처별 단가'),(3,'19-companies','기준정보 · 우리 업체')):
        select_tab(w.pages['기준정보'],i);shot(name,title,reference=12 if i==1 else 13)
    w.open_editor('거래처 등록');shot('20-customer-editor','거래처 · 넓은 본문 등록',reference=3);w.return_editor()
    w.open_editor('제품 수정');shot('21-product-editor','제품 · 넓은 본문 편집',reference=3);w.return_editor()
    w.navigate('문서 인식');shot('22-ocr','문서 인식 · UniOCR',reference=13)
    select_tab(w.pages['문서 인식'],1);shot('23-request-review','문서 인식 · 요청서 검수',reference=13)
    w.navigate('출고');select_tab(w.shipping_tabs,1);shot('24-dispatch','출고 · 배차 현황',reference=13)
    select_tab(w.shipping_tabs,2);shot('25-evidence','출고 · 증빙 검수',reference=13)
    w.navigate('설정')
    for i,name,title in ((0,'26-general-settings','하단 설정 · 일반'),(1,'27-user-settings','하단 설정 · 사용자 정보'),(2,'28-backup','하단 설정 · 백업·복원')):
        select_tab(w.pages['설정'],i);shot(name,title,reference=13)
    w.navigate('출고');select_tab(w.shipping_tabs,0);w.back_to_lists();w.empty_scene=True;w.refresh_lists();shot('29-empty-results','조회 결과 없음 · 월과 일 범위 유지',reference=14);w.empty_scene=False;w.refresh_lists()
    w.set_theme('light')
    for key,name,title in (('홈','30-home-light','홈 · 라이트'),('출고','31-shipping-light','출고 · 라이트'),('마감·정산','32-closing-light','마감·정산 · 라이트'),('일정·업무','33-calendar-todo-light','달력·할 일 · 라이트'),('기준정보','34-products-light','제품 라벨 · 라이트')):
        w.navigate(key)
        if key=='일정·업무':select_tab(w.pages[key],0);select_tab(w.calendar_views,0)
        if key=='기준정보':select_tab(w.pages[key],1)
        shot(name,title)
    check(w.size().width()==1920 and w.size().height()==1080,'fixed reference canvas is 1920 by 1080')
    check(all(s['size']==[1920,1080] for s in shots if s['name']!='06-unsaved-dialog'),'all complete screen captures preserve target dimensions')
    (output/'result.json').write_text(json.dumps({'passed':True,'scope':'prototype UI only; no product/business validation','checks':checks,'shots':shots,
        'calendar_todo_widths':[cw,tw],'product_code_changed':False,'business_database_used':False,'actual_OCR_connected':False,'persistent_save_implemented':False,
        'OS_DPI_verified':False,'linked_manual_month_priority':'undecided; manual demo controls disabled while linked'},ensure_ascii=False,indent=2),encoding='utf-8')
    w.close();print(json.dumps({'passed':True,'checks':len(checks),'screens':len(shots),'calendar_todo_widths':[cw,tw]}))


if __name__=='__main__':main()
