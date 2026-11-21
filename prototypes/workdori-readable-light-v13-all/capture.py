"""Full synthetic UI catalog and behavioral checks, never real product tests."""
import sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v13-all-20261119'
SHOTS=OUT/'screens';SHOTS.mkdir(exist_ok=False)
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('DB/network access is forbidden in this UI-only review')
sys.addaudithook(audit)
import app as ui
from PySide6.QtCore import Qt,QPoint,QRect,QDate
from PySide6.QtGui import QFont,QPainter,QFontInfo,QImage,QColor
from PySide6.QtWidgets import QApplication,QPushButton,QScrollArea,QTableWidget,QLabel,QLineEdit,QGridLayout,QStyleOptionViewItem,QStyle
from PySide6.QtTest import QTest
application=QApplication([]);ui.load_fonts();f=QFont('Pretendard');f.setPixelSize(18);application.setFont(ui.tabular(f))
checks=[];shots=[];metrics={};extra=[]
def settle():
    for _ in range(3):application.processEvents();QTest.qWait(25)
def check(name,value,group='UI'):
    checks.append(dict(group=group,name=name,passed=bool(value)))
    if not value:print('FAIL',group,name)
def prepare(s,code):
    s.show();s.show_screen(code);settle()
    for t in s.findChildren(QTableWidget):
        if t.isVisibleTo(s) and t.rowCount():t.selectRow(0)
    if code=='N01':s.home_shipments.selectRow(3)
    elif code in ('N02','N03'):s.month_table.selectRow(0);s.day_table.selectRow(min(3,s.day_table.rowCount()-1))
    elif code=='N12':s.schedule_date.setDate(QDate(2026,11,20))
    elif code=='N13':s.select_week_day(s.schedule_date.date().toPython())
    for edit in s.findChildren(QLineEdit):edit.deselect()
    s.setFocus();settle()
def capture(s,name,code,main=True):
    settle();image=s.grab().toImage();composition=None
    if s.dialog:
        image.save(str(SHOTS/(name+'-context.png')))
        d=s.dialog;modal=d.grab().toImage();modal.save(str(SHOTS/(name+'-dialog.png')))
        pt=d.mapToGlobal(QPoint())-s.mapToGlobal(QPoint())
        x=max(0,min(pt.x(),s.width()-d.width()));y=max(0,min(pt.y(),s.height()-d.height()))
        painter=QPainter(image);painter.drawImage(QPoint(x,y),modal);painter.end();composition=dict(x=x,y=y,dialog_size=[d.width(),d.height()])
    image.save(str(SHOTS/(name+'.png')))
    record=dict(code=code,file=name+'.png',size=[image.width(),image.height()],modal_composite=composition)
    (shots if main else extra).append(record)
def dismiss(s,choice=None):
    if choice:s.dialog.buttons[choice].click()
    else:s.dialog.reject()
    settle()
def cleanup(s):
    if s.dialog:dismiss(s)
    s.editor_dirty=False;s.comment_dirty=False;s.close();s.deleteLater();settle()
def bounds(s):
    bad=[]
    for b in s.findChildren(QPushButton):
        if not b.isVisibleTo(s):continue
        parent=b.parentWidget();scroll=False
        while parent is not None and parent is not s:
            if isinstance(parent,QScrollArea):scroll=True;break
            parent=parent.parentWidget()
        if not scroll and not s.rect().contains(QRect(b.mapTo(s,QPoint()),b.size())):bad.append(b.text())
    return bad
def contract(widget):
    """Business widget/layout composition, values and source/review ratio, not pixels."""
    layout=widget.layout()
    if layout:
        m=layout.contentsMargins();items=[]
        for i in range(layout.count()):
            item=layout.itemAt(i);child=item.widget()
            position=layout.getItemPosition(i) if isinstance(layout,QGridLayout) else (layout.stretch(i) if hasattr(layout,'stretch') else 0)
            items.append([position,contract(child) if child else 'spacer'])
        return [widget.metaObject().className(),(m.left(),m.top(),m.right(),m.bottom()),items]
    return [widget.metaObject().className(),widget.text() if isinstance(widget,(QLabel,QLineEdit,QPushButton)) else '',widget.isEnabled()]

for code in ui.SCREENS:
    s=ui.Surface();prepare(s,code);capture(s,code,code)
    check(code+' full canvas',s.size().toTuple()==(1920,1080),'render')
    check(code+' fixed actions fit reference canvas',not bounds(s),'render')
    check(code+' embedded Pretendard',QFontInfo(s.font()).family()=='Pretendard','font')
    if code=='N03':
        check('independent month/day dates',s.month==(2026,11) and s.day_input.date()==QDate(2026,10,29),'N03')
        month=s.month;s.sync.click();settle();check('checkbox does not alter dates',s.month==month and s.day_input.date()==QDate(2026,10,29),'N03')
    elif code=='N04':
        check('six original shipment tabs',s.detail_tabs.count()==6,'N04')
        check('synthetic detail item remains one row with five complete field values',s.detail_item_table.rowCount()==1 and [s.detail_item_table.item(0,c).text() for c in range(5)]==['합성 종이컵','6.5온스','65','거래처 적용 단가','합성 금액 예시'],'N04')
        for i in range(6):
            s.detail_tabs.setCurrentIndex(i);settle();check('detail tab '+str(i)+' accessible',s.detail_tabs.currentWidget().isVisibleTo(s),'N04')
            if i:capture(s,'N04-'+('overview','items','dispatch','proof','work','history')[i],code,False)
            if i==1:check('detail box quantity right aligned',bool(s.detail_item_table.item(0,2).textAlignment() & Qt.AlignmentFlag.AlignRight),'N04')
            if i in (2,3):
                page=s.detail_tabs.currentWidget();t=page.findChild(QTableWidget)
                check('detail '+str(i)+' data rows not collapsed to header',t.viewport().height()>=t.rowCount()*80,'N04')
                page.body_scroll.verticalScrollBar().setValue(page.body_scroll.verticalScrollBar().maximum());settle()
                capture(s,'N04-'+('dispatch' if i==2 else 'proof')+'-bottom',code,False)
    elif code=='N05':
        widths=[s.item_table.columnWidth(i) for i in range(s.item_table.columnCount())]
        s.item_count.setCurrentIndex(2);settle()
        check('twenty items retain original columns',s.item_table.rowCount()==20 and widths==[s.item_table.columnWidth(i) for i in range(s.item_table.columnCount())],'N05')
        s.editor_scroll.verticalScrollBar().setValue(330);settle();capture(s,'N05-many',code,False)
        s.editor_scroll.verticalScrollBar().setValue(s.editor_scroll.verticalScrollBar().maximum());settle();capture(s,'N05-bottom',code,False)
        check('long editor keeps bottom save accessible',s.editor_save.isVisibleTo(s) and s.rect().contains(QRect(s.editor_save.mapTo(s,QPoint()),s.editor_save.size())),'N05')
    elif code=='N06':
        check('two unsaved actions plus close',set(s.dialog.buttons)=={'continue','save'} and s.dialog.findChild(QPushButton,'closeDialog') is not None,'N06')
        dismiss(s);check('closing prompt preserves unsaved edit',s.editor_dirty and s.editor_inputs['거래처'].text()=='보호할 합성 입력','N06')
        s.navigate('홈');dismiss(s,'continue');check('continue stays in editor',s.active_editor is not None,'N06')
        s.navigate('홈');dismiss(s,'save');check('only explicit successful memory save allows navigation',s.current_nav=='홈' and s.active_editor is None,'N06')
    elif code=='N07':
        check('specific missing fields reported',all(t in s.dialog.message.text() for t in ('거래처','출고 회사','입력 내용은 유지')),'N07')
        dismiss(s);check('missing fields highlighted and inputs retained',s.editor_inputs['거래처'].property('invalid') and s.editor_inputs['출고 회사'].property('invalid') and bool(s.editor_inputs['상차지'].text()),'N07')
        s.editor_inputs['거래처'].setText('합성 거래처');s.editor_inputs['출고 회사'].setText('지우');s.fail_save=True;s.request_save();settle()
        check('unknown storage failure does not invent cause','원인은 확인되지 않았습니다' in s.dialog.message.text() and s.active_editor is not None,'N07');capture(s,'N07-unknown',code,False)
    elif code=='N09':
        s.editor_scroll.verticalScrollBar().setValue(s.editor_scroll.verticalScrollBar().maximum());settle();capture(s,'N09-bottom',code,False)
        original=[r[:] for r in s.ui_aj];s.request_save();settle();capture(s,'N09-confirm',code,False)
        check('AJ save confirmation unchanged',set(s.dialog.buttons)=={'cancel','save'},'N09')
        dismiss(s,'cancel');check('AJ confirmation cancellation preserves values',s.ui_aj==original and s.editor_inputs['수량'].text()=='12','N09')
        s.request_save();settle();dismiss(s,'save');check('AJ explicit memory save only',len(s.ui_aj)==len(original)+1,'N09')
    elif code=='N11':
        aj=[tuple(s.closing_tables[1].item(r,c).text() for c in range(3)) for r in range(s.closing_tables[1].rowCount())]
        s.carrier_buttons['제이엘'].click();settle();capture(s,'N11-JL',code,False)
        check('carrier selection retains AJ data',aj==[tuple(s.closing_tables[1].item(r,c).text() for c in range(3)) for r in range(s.closing_tables[1].rowCount())],'N11')
        s.print_button.click();settle();capture(s,'N11-print',code,False)
        check('printing remains disabled',not s.dialog.buttons['print'].isEnabled(),'N11')
    elif code=='N12':
        task=s.todo_cards[0];task['more'].click();settle();capture(s,'N12-more',code,False)
        check('more menu is separate from completion',not task['check'].isChecked(),'N12')
    elif code=='N13':
        check('all seven original weekday rows visible',s.week_table.rowCount()==7 and s.week_table.viewport().rect().contains(s.week_table.visualRect(s.week_table.model().index(6,0))),'N13')
        check('summary and lower detail do not overlap',s.week_table.mapTo(s,QPoint()).y()+s.week_table.height()<=s.week_events.mapTo(s,QPoint()).y(),'N13')
        s.week_mode.setCurrentIndex(1);settle();check('all 20 synthetic events remain selectable',s.week_events.count()==20,'N13')
        s.week_events.setCurrentRow(19);settle();check('twentieth event full detail available','20' in s.week_detail.toPlainText(),'N13');capture(s,'N13-many',code,False)
        selected=s.selected_event('week');s.edit_event('week');settle();fields=s.dialog.findChildren(QLineEdit);fields[0].setText('취소할 제목');dismiss(s,'cancel')
        check('event edit cancellation preserves title',selected['title']!='취소할 제목','N13')
        s.calendar_views.setCurrentIndex(0);settle();check('week header hides in monthly view',not s.week_header.isVisibleTo(s),'N13')
        s.calendar_views.setCurrentIndex(1);settle();check('week header returns without losing seven rows',s.week_header.isVisibleTo(s) and s.week_table.rowCount()==7,'N13')
    elif code=='N14':
        original=[e['done'] for e in s.day_rows];s.day_events.setCurrentRow(1);settle();check('selection does not complete calendar occurrence',[e['done'] for e in s.day_rows]==original,'N14')
        s.day_complete.click();settle();check('explicit completion changes selected memory occurrence only',s.day_rows[1]['done']!=original[1] and s.day_rows[0]['done']==original[0],'N14')
        s.schedule_date.setDate(QDate(2026,11,18));settle();check('empty day explained without stale selection',s.day_events.count()==0 and '없습니다' in s.day_detail.toPlainText() and not s.day_complete.isEnabled(),'N14');capture(s,'N14-empty',code,False)
    elif code=='N15':
        check('generated records and editable comments separated',s.log_table is not None and not s.journal_comment.isReadOnly() and '확정 아님' in s.log_table.item(1,2).text(),'N15')
        s.journal_comment.setPlainText('보호할 합성 코멘트');s.navigate('홈');settle();check('dirty comment navigation guarded',s.dialog is not None and s.comment_dirty,'N15')
        dismiss(s);check('closing prompt preserves comment',s.journal_comment.toPlainText()=='보호할 합성 코멘트','N15')
        s.save_comment();s.journal_date.setDate(QDate(2026,11,18));settle();s.journal_date.setDate(QDate(2026,11,19));settle()
        check('same-session comment restored by date',s.journal_comment.toPlainText()=='보호할 합성 코멘트','N15')
        show=next(b for b in s.pages['일정·업무'].findChildren(QPushButton) if b.text()=='선택 기록 상세 펼치기');show.click();settle();capture(s,'N15-detail',code,False)
        s.pages['일정·업무'].widget(1).setCurrentIndex(1);settle();capture(s,'N15-manual',code,False)
    elif code=='N16':
        s.customer_search.setText('합성 거래처 B');settle();check('customer query matches detail',s.customer_table.rowCount()==1 and 'B' in s.customer_detail.toPlainText(),'N16')
    elif code=='N17':
        check('product names and label choices retained',s.product_table.rowCount()==len(s.product_rows) and s.product_label_types.count()>0,'N17')
    elif code=='N18':
        t=next(t for t in s.findChildren(QTableWidget) if t.isVisibleTo(s));check('price header and amount alignment agree',t.horizontalHeaderItem(3).textAlignment()==t.item(0,3).textAlignment() and bool(t.item(0,3).textAlignment() & Qt.AlignmentFlag.AlignRight),'N18')
    elif code in ('N20','N21'):
        required=('거래처명','주소','담당자') if code=='N20' else ('제품명','규격','라벨 종류','적재 기준')
        check('all existing editor groups retained',all(key in s.editor_inputs for key in required),code)
        s.editor_inputs[required[0]].setText('저장 전 합성 입력');s.mark_dirty();s.navigate('홈');settle();check('editor retains two-action unsaved guard',set(s.dialog.buttons)=={'continue','save'},code)
        dismiss(s,'continue');check('continue retains typed value',s.editor_inputs[required[0]].text()=='저장 전 합성 입력',code)
    elif code in ('N22','N23'):
        original=ui.h.Surface();original.show();original.navigate('문서 인식');original.pages['문서 인식'].setCurrentIndex(0 if code=='N22' else 1);settle()
        new=s.pages['문서 인식'].currentWidget();old=original.pages['문서 인식'].currentWidget()
        check('OCR widget order values layout and split unchanged',contract(new)==contract(old),code)
        check('OCR actions remain unconnected',all(not b.isEnabled() for b in new.findChildren(QPushButton)),code)
        metrics[code]=dict(structure_equal=contract(new)==contract(old),values=[e.text() for e in new.findChildren(QLineEdit)])
        original.close();original.deleteLater();settle()
    elif code=='N24':
        notice=next(l for l in s.pages['출고'].widget(1).findChildren(QLabel) if l.property('designNotice'))
        check('dispatch proposal explicitly undecided','미확정' in notice.text(),'N24')
        s.dispatch_table.selectRow(1);s.open_dispatch_detail();settle();check('explicit dispatch entry selects matching shipment',s.detail_tabs.currentIndex()==2 and 'E' in s.detail_customer.text(),'N24')
    elif code=='N25':
        notice=next(l for l in s.pages['출고'].widget(2).findChildren(QLabel) if l.property('designNotice'))
        check('proof proposal explicitly undecided','미확정' in notice.text(),'N25')
        s.proof_table.selectRow(0);s.open_proof_detail();settle();check('explicit proof entry selects matching shipment',s.detail_tabs.currentIndex()==3 and 'C' in s.detail_customer.text(),'N25')
    elif code=='N26':
        s.startup_preview.click();check('settings remain synthetic without OS registration',s.startup_preview.isChecked(),'N26')
    elif code=='N28':
        s.backup_selector.setCurrentIndex(1);s.confirm_restore();settle();check('corrupt backup example cannot restore','손상' in s.dialog.message.text(),'N28');capture(s,'N28-corrupt',code,False);dismiss(s)
        s.backup_selector.setCurrentIndex(0);s.confirm_restore();settle();check('restore remains an explicit confirmation demo',set(s.dialog.buttons)=={'cancel','confirm'} and '실제 파일' in s.dialog.message.text(),'N28');capture(s,'N28-confirm',code,False);dismiss(s,'cancel')
    elif code=='N29':
        check('exact empty-state text retained',s.month_table.empty_overlay.text()==s.day_table.empty_overlay.text()=='조회된 내용이 없습니다.','N29')
    cleanup(s)

# Compare the four last-approved v1.3 screens. Only nav enable-state legitimately changes.
for code in ('N02','N10','N11','N12'):
    old=ui.base.Surface();new=ui.Surface();prepare(old,code);prepare(new,code)
    a=old.grab().toImage().copy(QRect(224,0,1696,1080));b=new.grab().toImage().copy(QRect(224,0,1696,1080))
    check(code+' last-approved content pixels preserved',a==b,'v1.3 preservation');cleanup(old);cleanup(new)

sys.path.insert(0,str(ROOT/'scripts'));from module_manifest import manifest
check('product file hashes unchanged',manifest(ROOT)==json.loads((OUT/'product-before.json').read_text(encoding='utf-8'))['files'],'preservation')
previous=json.loads((OUT/'previous-prototypes.json').read_text(encoding='utf-8'))
check('all previous prototype file hashes unchanged',all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==value for p,value in previous.items()),'preservation')
summary=dict(checks=checks,passed=sum(c['passed'] for c in checks),failed=sum(not c['passed'] for c in checks),shots=shots,extra=extra,metrics=metrics,
    platform='Qt offscreen',scale=1,synthetic_only=True,product_changed=False,previous_files=len(previous),
    not_verified=['physical Windows 100% monitor','125%/150%','real DB/OCR/backup/printing','EXE','other PC','real persistence'],
    scope='N01-N29 UI prototypes; N04 remains review target; N24/N25 roles undecided; N30-N34 old comparison variants preserved')
(OUT/'result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:summary[k] for k in ('passed','failed','previous_files')},ensure_ascii=False))
raise SystemExit(1 if summary['failed'] else 0)
