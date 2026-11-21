"""Synthetic UI tests only, never a product/business or persistence test suite."""
import argparse,json,sys,hashlib
from pathlib import Path
from PySide6.QtWidgets import QApplication,QPushButton,QScrollArea,QToolTip,QWidget,QLabel,QLineEdit,QFrame
from PySide6.QtGui import QFont,QFontDatabase,QImage,QHelpEvent
from PySide6.QtCore import Qt,QPoint,QDate,QEvent,QRect
from PySide6.QtTest import QTest
from app import Surface,PreviousSurface,BASE,CalmDelegate,P,round1
from collections import Counter
from PIL import Image
from PySide6.QtGui import QFontMetricsF

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    app=QApplication([]);font_id=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf');app.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0],11))
    def audit(event,args):
        if event in ('sqlite3.connect','socket.connect'):raise AssertionError('UI prototype must not access databases or networks')
    sys.addaudithook(audit)
    w=Surface();w.show();checks=[];shots=[]
    def ocr_body(surface):
        page=surface.pages['문서 인식']
        return [(type(x).__name__,x.geometry().getRect(),x.font().pixelSize(),int(x.font().weight()),x.isEnabled(),x.text() if isinstance(x,(QLabel,QPushButton,QLineEdit)) else '') for x in page.findChildren(QWidget)]
    def ocr_panels(surface):
        return [p.grab(p.rect().adjusted(12,12,-12,-12)).toImage() for p in surface.pages['문서 인식'].findChildren(QFrame) if p.objectName()=='panel' and p.isVisibleTo(surface.pages['문서 인식'])]
    def settle():app.processEvents();QTest.qWait(40);app.processEvents()
    def check(ok,name):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def click(b):QTest.mouseClick(b,Qt.MouseButton.LeftButton);settle()
    def shot(name,title,number,widget=None,scope='modified'):
        settle();target=widget or w;path=out/(name+'.png');check(target.grab().save(str(path)),'capture '+name)
        if target is w:
            check(w.size().width()==1920 and w.size().height()==1080,'1080 dimensions '+name)
            outside=[]
            for b in w.findChildren(QPushButton):
                if not b.isVisibleTo(w):continue
                parent=b.parentWidget();in_scroll=False
                while parent is not None and parent is not w:
                    if isinstance(parent,QScrollArea):in_scroll=True;break
                    parent=parent.parentWidget()
                if not in_scroll and not w.rect().contains(b.mapTo(w,b.rect().bottomRight())):outside.append(b.text())
            check(not outside,'fixed buttons fit '+name+str(outside))
        shots.append(dict(name=name,file=path.name,title=title,number=number,scope=scope,size=[target.width(),target.height()]))
    def close_dialog(choice=None):
        check(w.dialog is not None,'dialog exists')
        if choice:click(w.dialog.buttons[choice])
        else:w.dialog.reject();settle()
    def tab(t,i):t.setCurrentIndex(i);settle()
    def contrast(a,b):
        def luminance(h):
            rgb=[int(h[i:i+2],16)/255 for i in (1,3,5)];rgb=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in rgb]
            return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]
        x,y=sorted((luminance(a),luminance(b)));return (y+.05)/(x+.05)
    color_checks={}
    for name,fg,bg in (('body',P['text'],P['surface']),('helper',P['muted'],P['surface']),('selected',P['text'],P['selected']),('warning',P['warning_text'],P['warning_bg']),('completed','#B8C0CF',P['complete_bg']),('primary','#12203B',P['blue']),('danger',P['danger'],P['danger_bg']),('placeholder','#9EAABE',P['input'])):
        color_checks[name]=round(contrast(fg,bg),2);check(contrast(fg,bg)>=4.5,'text contrast 4.5 '+name)
    shot('N01','오늘 출고 · 기존 진행/완료/취소 상태 색상','N01')
    pixels=Counter(Image.open(out/'N01.png').convert('RGB').get_flattened_data())
    for token in ('text','warning_bg','warning_text','complete_bg'):
        rgb=tuple(int(P[token][i:i+2],16) for i in (1,3,5));check(pixels[rgb]>=20,'rendered color present '+token)
    check(w.nav_buttons['출고'].icon().isNull()==False,'consistent native outline navigation icons')
    check('진행 중' in w.home_shipments.item(0,3).text() and w.home_shipments.item(5,3).text()=='완료' and w.home_shipments.item(6,3).text()=='취소','existing three status meanings and separate urgency')
    w.navigate('출고');settle()
    check(w.sync.text()=='같은 조건으로 보기' and w.sync.isChecked() and not w.sync_note.isVisible(),'new name default checked and no persistent explanation')
    check(bool(w.help_button.toolTip()) and not w.linked,'help exists and date linking remains deferred')
    shot('N02','월별·일별 · 기본 체크와 물음표 도움말','N02')
    help_event=QHelpEvent(QEvent.Type.ToolTip,QPoint(10,10),w.help_button.mapToGlobal(QPoint(10,10)))
    QApplication.sendEvent(w.help_button,help_event);settle()
    tooltip=next((p for p in QApplication.topLevelWidgets() if p.windowType()==Qt.WindowType.ToolTip and p.isVisible()),None)
    check(tooltip is not None and w.dialog is None,'question mark uses hover tooltip only, not a modal')
    shot('N02-help','같은 조건으로 보기 · 마우스 도움말','N02',tooltip);QToolTip.hideText();settle()
    w.day_input.setDate(QDate(2026,10,29));settle();check(w.month==(2026,11),'right date does not change monthly scope')
    click(w.sync);check(w.month==(2026,11) and w.day_input.date()==QDate(2026,10,29),'checkbox does not change dates')
    click(w.sync);w.search.setText('합성 거래처 A');settle();check(w.month_table.rowCount()==1 and w.day_table.rowCount()==1,'existing common search still affects both lists');w.search.clear()
    shot('N03','다른 월·일 범위 · 날짜 독립 유지','N03')
    w.show_shipment(w.selected_record);shot('N04','개요 상세 · 내용 유지, 이번 최종 검토 보류','N04',scope='deferred')
    w.back_to_lists();w.open_editor('출고 수정');settle()
    check(not w.editor_dirty,'visual styling alone does not create dirty input')
    check(w.editor_save.property('role')=='primary' and not w.editor_cancel.property('danger'),'save primary and cancel neutral meaning preserved')
    font_metrics=QFontMetricsF(w.item_table.font());widths=[font_metrics.horizontalAdvance(str(i)) for i in range(10)]
    check(max(widths)-min(widths)<.1,'numeric glyph widths consistent for comparison')
    baseline_widths=[w.item_table.columnWidth(i) for i in range(w.item_table.columnCount())]
    shot('N05-one','출고 수정 · 그룹 정렬과 품목 1개','N05')
    w.item_count.setCurrentIndex(1);settle();check(w.item_table.rowCount()==5,'five item rows');shot('N05-five','출고 수정 · 품목 5개','N05')
    w.item_count.setCurrentIndex(2);settle();check(w.item_table.rowCount()==20,'twenty item rows')
    check(baseline_widths==[w.item_table.columnWidth(i) for i in range(w.item_table.columnCount())],'column widths stable for 1 5 and 20 rows')
    check(all(w.item_table.item(r,2).textAlignment() & Qt.AlignmentFlag.AlignRight for r in range(20)),'all item quantities right aligned')
    check(w.item_table.horizontalHeaderItem(2).textAlignment()==w.item_table.item(0,2).textAlignment(),'quantity header and cells share alignment')
    w.editor_scroll.verticalScrollBar().setValue(350);settle();shot('N05-twenty','출고 수정 · 20개 품목과 고정 저장 버튼','N05')
    check(w.editor_save.mapTo(w,QPoint()).y()<1045 and w.editor_save.isVisibleTo(w),'save remains fixed with long editor scroll')
    w.editor_inputs['거래처'].setText('미저장 입력 예시');w.mark_dirty();w.navigate('홈');settle()
    check(set(w.dialog.buttons)=={'continue','save'},'unsaved dialog has only continue and save actions plus close')
    shot('N06','미저장 입력 · 계속 편집/저장하고 이동/×','N06',w.dialog)
    close_dialog();check(w.editor_dirty and w.editor_inputs['거래처'].text()=='미저장 입력 예시','close only dismisses prompt and retains input')
    w.navigate('홈');close_dialog('continue');check(w.active_editor is not None,'continue stays in editor')
    w.navigate('홈');close_dialog('save');check(w.current_nav=='홈' and w.active_editor is None,'successful memory save then original navigation')
    w.navigate('출고');w.open_editor('출고 수정');settle();check(w.item_table.rowCount()==20 and w.item_count.currentIndex()==2,'item data and count restored in same-session editor')
    click(w.editor_save)
    w.navigate('출고');w.open_editor('출고 등록');w.editor_inputs['거래처'].clear();w.editor_inputs['출고 회사'].clear();w.mark_dirty();click(w.editor_save)
    check('거래처' in w.dialog.message.text() and '출고 회사' in w.dialog.message.text(),'all missing existing required fields named')
    check(w.editor_inputs['거래처'].property('invalid') and w.editor_inputs['출고 회사'].property('invalid'),'missing fields highlighted')
    shot('N07-validation','필수 정보 누락 · 모든 사유 안내','N07',w.dialog);close_dialog()
    shot('N07-fields','오류 필드 강조 · 입력 유지','N07')
    check(w.active_editor is not None and not w.editor_inputs['상차지'].text().strip()=='','validation failure retains other inputs and stays')
    w.editor_inputs['거래처'].setText('합성 거래처 A');w.editor_inputs['출고 회사'].setText('지우');w.fail_save=True;click(w.editor_save)
    check('원인은 확인되지 않았습니다' in w.dialog.message.text(),'unknown failure cause not fabricated')
    shot('N07-unknown','원인 미확정 저장 오류 · 추측하지 않음','N07',w.dialog);close_dialog();w.fail_save=False;click(w.editor_save)
    w.navigate('파레트');shot('N08','AJ · 검색/전표 목록/선택 상세','N08')
    check(isinstance(w.aj_table.itemDelegate(),CalmDelegate),'common readable table delegate applied')
    selected_before=[x.row() for x in w.aj_table.selectionModel().selectedRows()]
    center=w.aj_table.visualRect(w.aj_table.model().index(1,1)).center();QTest.mouseMove(w.aj_table.viewport(),center);settle()
    check(selected_before==[x.row() for x in w.aj_table.selectionModel().selectedRows()],'hover does not alter selection')
    check(w.aj_table.property('styleHoverRow')==1,'whole-row hover follows pointer')
    d=w.aj_table.itemDelegate();b1=d.colors(w.aj_table.model().index(1,0),False,True)[0];b2=d.colors(w.aj_table.model().index(1,0),True,False)[0]
    check(b1!=b2,'hover and selected colors are distinct')
    shot('N08-hover','선택 행 · 마우스 호버 · 수량 수정 색상 구분','N08')
    w.aj_query.setText('AJ-예시-002');settle();check(w.aj_table.rowCount()==1 and '002' in w.aj_detail.toPlainText(),'AJ search and selected detail match');w.aj_query.clear()
    w.open_editor('AJ 전표 등록');shot('N09','AJ 등록 · 기본/이동/운송/품목 그룹','N09')
    check(not any(b.text()=='돌아가 수정' for b in w.active_editor.findChildren(QPushButton)),'old always-visible modify action removed')
    click(w.editor_save);shot('N09-confirm','AJ 저장 버튼에서만 확인','N09',w.dialog);check(set(w.dialog.buttons)=={'cancel','save'},'AJ confirmation exactly cancel and save')
    close_dialog('cancel');check(w.active_editor is not None and w.editor_inputs['수량'].text()=='12','AJ cancel retains input')
    w.editor_inputs['전표 번호'].setText('AJ-합성-추가');click(w.editor_save);close_dialog('save')
    check(any(a[0]=='AJ-합성-추가' for a in w.ui_aj) and w.active_editor is None,'AJ save updates only memory list')
    tab(w.pages['파레트'],1);shot('N10','KPP · 전체/장소 잔량과 구분된 이동 기록','N10')
    tab(w.kpp_tabs,3);shot('N10-adjust','KPP · 수량 조정 이력','N10')
    w.navigate('마감·정산');settle();check(len(w.closing_panels)==2,'closing now only freight and AJ')
    before=[p.mapTo(w,QPoint()).y() for p in w.closing_totals]
    for t in w.closing_tables:t.verticalScrollBar().setValue(100)
    settle();check(before==[p.mapTo(w,QPoint()).y() for p in w.closing_totals],'both totals stay fixed while rows scroll')
    for t in w.closing_tables:t.verticalScrollBar().setValue(0)
    shot('N11','운송비·AJ 마감 · 2영역과 구분된 합계','N11')
    w.navigate('일정·업무');settle();check(abs(w.calendar_region.width()-2*w.todo_region.width())<=1,'calendar todo ratio 2 to 1 retained')
    shot('N12','일정·할 일 · 2:1 정렬과 빠른 입력','N12')
    w.todo_input.setText('합성 추가 할 일');w.add_todo();settle();check(w.todo_input.text()=='','quick todo add clears successful input')
    tab(w.calendar_views,1);shot('N13-few','주력 · 요일별 비교와 선택 날짜 목록/상세','N13')
    check(w.week_table.viewport().rect().contains(w.week_table.visualRect(w.week_table.model().index(6,0))),'all seven weekday rows visible together')
    w.week_mode.setCurrentIndex(1);settle();check(w.week_events.count()==20,'many week fixture exposes all 20 events in selected day list')
    w.week_events.setCurrentRow(19);settle();check('20' in w.week_detail.toPlainText(),'last of 20 events selectable with full detail')
    shot('N13-many','주력 · 하루 20건과 독립 상세 스크롤','N13')
    cell=w.week_table.visualRect(w.week_table.model().index(3,1));render=w.week_table.viewport().grab(cell).toImage();ink=[]
    foreground=int(P['text'][1:],16)
    for y in range(7,render.height()-7):
        if sum((render.pixel(x,y)&0xffffff)==foreground for x in range(12,render.width()-12))>=3:ink.append(y)
    lines=1+sum(b-a>=4 for a,b in zip(ink,ink[1:])) if ink else 0
    check(lines>=2,'painted weekly preview preserves explicit line breaks as two visible text lines')
    tab(w.calendar_views,2);shot('N14','일력 · 날짜→목록→상세→수정','N14')
    selected=w.day_rows[0];old=selected['done'];w.day_events.setCurrentRow(1);settle();check(selected['done']==old,'row selection alone does not complete event')
    click(w.day_complete);check(w.day_rows[1]['done'],'explicit completion only in memory')
    w.schedule_date.setDate(QDate(2026,11,18));settle();check(w.day_events.count()==0 and '없습니다' in w.day_detail.toPlainText(),'date change gives valid empty state')
    shot('N14-empty','일력 · 일정 없는 날짜','N14');w.schedule_date.setDate(QDate(2026,11,19))
    tab(w.pages['일정·업무'],1);shot('N15','업무일지 · 가상 작업 기록과 사용자 코멘트','N15')
    check(not w.comment_dirty,'styling and viewing activity do not mark comment dirty')
    check('확정 아님' in w.log_table.item(1,2).text(),'copy record is not dispatch confirmation')
    w.journal_comment.setPlainText('보호할 합성 코멘트');w.navigate('홈');settle();check(w.dialog is not None and w.comment_dirty,'unsaved journal comment navigation guard')
    close_dialog();check(w.journal_comment.toPlainText()=='보호할 합성 코멘트','comment retained after closing guard')
    w.save_comment();w.navigate('기준정보')
    w.navigate('일정·업무');w.journal_comment.setPlainText('날짜 이동 보호 코멘트');w.journal_date.setDate(QDate(2026,11,18));settle()
    check(w.journal_date.date()==QDate(2026,11,19) and w.dialog is not None,'dirty journal date change stays on prior date pending confirmation')
    close_dialog('save');check(w.journal_loaded=='2026-11-18' and w.log_table.rowCount()==0,'save comment then date navigation does not show unrelated logs')
    w.journal_date.setDate(QDate(2026,11,19));settle();check(w.journal_comment.toPlainText()=='날짜 이동 보호 코멘트','same-session date comment restored')
    show=next(b for b in w.pages['일정·업무'].findChildren(QPushButton) if b.text()=='선택 기록 상세 펼치기');click(show)
    shot('N15-detail','업무일지 · 상세 펼침과 보존된 코멘트','N15');w.navigate('기준정보')
    shot('N16','거래처 · 검색/목록/장소 상세','N16');w.customer_search.setText('합성 거래처 B');settle();check(w.customer_table.rowCount()==1 and 'B' in w.customer_detail.toPlainText(),'customer filter matches detail');w.customer_search.clear()
    for i,n,title in ((1,'N17','제품 · 제품 목록과 라벨 종류'),(2,'N18','거래처별 단가 · 열 정렬'),(3,'N19','우리 업체 · 목록과 그룹 상세')):tab(w.pages['기준정보'],i);shot(n,title,n)
    w.open_editor('거래처 등록');shot('N20','거래처 등록 · 기본정보/납품 장소/비고','N20');w.editor_inputs['거래처명'].setText('합성 신규 거래처');click(w.editor_save);check(any(a[0]=='합성 신규 거래처' for a in w.customer_rows),'customer preview save reflected in memory list')
    w.open_editor('제품 수정');shot('N21','제품 편집 · 기본/라벨/적재 기준','N21');click(w.editor_save)
    w.navigate('문서 인식');previous=PreviousSurface();previous.show();previous.navigate('문서 인식');settle()
    check(ocr_body(w)==ocr_body(previous),'N22 widget structure geometry fonts and visible values preserved; shared shell restyled')
    check(ocr_panels(w)==ocr_panels(previous),'N22 source and candidate panel interiors render identically')
    shot('N22','UniOCR · 이전 구성 유지','N22',scope='preserved')
    tab(w.pages['문서 인식'],1);tab(previous.pages['문서 인식'],1)
    check(ocr_body(w)==ocr_body(previous),'N23 widget structure geometry fonts and visible values preserved; shared shell restyled')
    check(ocr_panels(w)==ocr_panels(previous),'N23 source and review panel interiors render identically')
    shot('N23','요청서 검수 · 이전 구성 유지','N23',scope='preserved');previous.close()
    w.navigate('출고');tab(w.shipping_tabs,1);shot('N24','배차 현황 역할 제안 · 여러 건 비교, 한 건은 상세에서','N24',scope='proposal')
    w.dispatch_table.selectRow(1);w.open_dispatch_detail();settle();check(w.detail_tabs.currentIndex()==2 and 'E' in w.detail_customer.text(),'selected dispatch row opens corresponding shipment detail')
    tab(w.shipping_tabs,2);shot('N25','증빙 검수 역할 제안 · 대기 목록과 파일 검수 분리','N25',scope='proposal')
    w.proof_table.selectRow(0);w.open_proof_detail();settle();check(w.detail_tabs.currentIndex()==3 and 'C' in w.detail_customer.text(),'selected proof row opens corresponding shipment detail')
    w.navigate('설정')
    for i,n,title in ((0,'N26','일반 설정 · 실행/화면 그룹'),(1,'N27','사용자 정보 · 기본/사용 위치'),(2,'N28','백업·복원 · 보관과 되돌리기 분리')):tab(w.pages['설정'],i);shot(n,title,n)
    w.backup_selector.setCurrentIndex(1);w.confirm_restore();settle();check('손상' in w.dialog.message.text(),'corrupt backup simulation does not offer restore success');close_dialog()
    w.navigate('출고');tab(w.shipping_tabs,0);w.back_to_lists();w.empty_scene=True;w.refresh_lists();settle()
    check(w.month_table.empty_overlay.isVisibleTo(w) and w.day_table.empty_overlay.isVisibleTo(w),'both empty list overlays visible')
    check(w.month_table.empty_overlay.text()=='조회된 내용이 없습니다.','empty state exact requested message')
    shot('N29','조회 결과 없음 · 중앙 문구와 기존 날짜/조건 유지','N29')
    summary=dict(passed=True,checks=checks,shots=shots,scope='UI prototype style only; memory save only',contrast_ratios=color_checks,business_data_used=False,product_code_changed=False,OS_DPI_verified=False,light_review='deferred N30-N34',N04='not final approval target',checkbox_policy='date scopes independent; checkbox behavior deferred; common search preserved')
    (out/'result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    w.close();print(json.dumps({'passed':True,'checks':len(checks),'screens':len(shots)}))

if __name__=='__main__':main()
