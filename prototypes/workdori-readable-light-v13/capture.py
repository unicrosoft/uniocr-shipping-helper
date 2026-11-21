"""Focused 100% UI checks. No real DB, network, printer or product imports."""
import sys,json,argparse
from pathlib import Path
parser=argparse.ArgumentParser();parser.add_argument('--mode',choices=('before','after'),required=True);args=parser.parse_args()
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-readable-light-v13-20261119'/args.mode;OUT.mkdir(exist_ok=False)
def audit(event,arguments):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('DB and network access forbidden during UI review')
sys.addaudithook(audit)
if args.mode=='before':sys.path.insert(0,str(ROOT/'prototypes/workdori-readable-light-v12'))
import app as ui
from PySide6.QtCore import Qt,QDate,QPoint,QRect
from PySide6.QtGui import QFont,QFontInfo
from PySide6.QtWidgets import QApplication,QLineEdit,QLabel,QPushButton,QStyleOptionViewItem,QStyle
from PySide6.QtTest import QTest
application=QApplication([]);ui.load_fonts();font=QFont('Pretendard');font.setPixelSize(18);application.setFont(ui.tabular(font))
checks=[];metrics={}
def settle():
    for _ in range(3):application.processEvents();QTest.qWait(30)
def check(group,name,yes):
    checks.append(dict(group=group,name=name,passed=bool(yes)))
    if not yes:print('FAIL',group,name)
def pos(widget,surface):return widget.mapTo(surface,QPoint())
def rows(t):return tuple(tuple(t.item(r,c).text() for c in range(t.columnCount())) for r in range(t.rowCount()))
def prepare(s,code):
    s.show();s.show_screen(code);settle()
    if code=='N01':s.home_shipments.selectRow(3)
    elif code=='N02':s.month_table.selectRow(0);s.day_table.selectRow(3)
    elif code=='N05':s.item_table.selectRow(0)
    elif code=='N08':s.aj_table.selectRow(0)
    elif code=='N10':s.kpp_tables[0].selectRow(0)
    elif code=='N11':
        for t in s.closing_tables:t.selectRow(0)
    elif code=='N12':s.schedule_date.setDate(QDate(2026,11,20));s.calendar_views.setCurrentIndex(0)
    for w in s.findChildren(QLineEdit):w.deselect()
    s.setFocus(Qt.FocusReason.OtherFocusReason);settle()

for code in ('N02','N10','N11','N12'):
    s=ui.Surface();prepare(s,code);s.grab().save(str(OUT/(code+'.png')))
    check(code,'1920x1080 canvas',s.size().toTuple()==(1920,1080))
    if code=='N02':
        metrics['N02']={'month_panel':pos(s.month_table.parentWidget(),s).toTuple(),'day_panel':pos(s.day_table.parentWidget(),s).toTuple(),
            'month_table_y':pos(s.month_table,s).y(),'day_table_y':pos(s.day_table,s).y()}
        if args.mode=='after':
            left=pos(s.month_display,s);right=pos(s.day_input,s)
            check(code,'controller tops match',left.y()==right.y())
            check(code,'table tops match',pos(s.month_table,s).y()==pos(s.day_table,s).y())
            check(code,'panel tops match',pos(s.month_table.parentWidget(),s).y()==pos(s.day_table.parentWidget(),s).y())
            for a,b in zip(s.n02_previous+s.n02_next+s.n02_today,[s.n02_previous[1],s.n02_previous[0],s.n02_next[1],s.n02_next[0],s.n02_today[1],s.n02_today[0]]):
                check(code,'matching action positions and sizes',a.height()==b.height()==48 and a.width()==b.width() and pos(a,s).y()==pos(b,s).y())
            s.month_display.grab().save(str(OUT/'N02-month-field.png'));s.day_input.grab().save(str(OUT/'N02-day-field.png'))
            check(code,'yyyy.MM prefix same',s.month_display.text()==s.day_input.date().toString('yyyy.MM'))
            month=s.month;s.day_input.setDate(QDate(2026,12,3));settle();check(code,'day change does not move month',s.month==month)
            day=s.day_input.date();s.month_next.click();settle();check(code,'month change does not move day',s.day_input.date()==day)
            check(code,'same conditions default checked',s.sync.text()=='같은 조건으로 보기' and s.sync.isChecked() and not s.linked)
            s.search.setText('존재하지않는합성검색');settle();check(code,'common search and exact empty message',s.month_table.rowCount()==0 and s.day_table.rowCount()==0 and s.day_table.empty_overlay.text()=='조회된 내용이 없습니다.')
    elif code=='N10':
        metrics['KPP']=dict(tabs=[s.kpp_tabs.tabText(i) for i in range(4)],data=[rows(t) for t in s.kpp_tables])
        if args.mode=='after':
            a=pos(s.kpp_summary_region,s);b=pos(s.kpp_detail_region,s)
            check(code,'summary and detail same top',a.y()==b.y())
            check(code,'side by side with 24px gap',b.x()-a.x()-s.kpp_summary_region.width()==24)
            check(code,'original totals present',all(any(value in label.text() for label in s.kpp_summary_region.findChildren(QLabel)) for value in ('30장','12장','18장')))
            for i in range(4):s.kpp_tabs.setCurrentIndex(i);settle();check(code,'detail tab '+str(i)+' accessible',s.kpp_tables[i].isVisibleTo(s))
            s.kpp_tabs.setCurrentIndex(3);settle();s.grab().save(str(OUT/'N10-adjustment.png'))
    elif code=='N11':
        metrics['closing']=dict(freight=rows(s.closing_tables[0]),aj=rows(s.closing_tables[1]))
        if args.mode=='after':
            original=rows(s.closing_tables[0]);aj=rows(s.closing_tables[1]);aj_total=s.closing_totals[1].layout().itemAt(1).widget().text()
            check(code,'carrier default all',s.carrier_buttons['전체'].isChecked())
            for carrier,count,amount in (('제이엘',13,2080000),('고쏙',13,2340000),('전체',26,4420000)):
                s.carrier_buttons[carrier].click();settle();snapshot=s.print_snapshot()
                check(code,carrier+' display and print scope match',snapshot['carrier']==carrier and len(snapshot['freight_rows'])==count and snapshot['amount']==amount)
                check(code,carrier+' leaves AJ unchanged',rows(s.closing_tables[1])==aj and s.closing_totals[1].layout().itemAt(1).widget().text()==aj_total)
                check(code,carrier+' does not rewrite freight',rows(s.closing_tables[0])==original)
            s.carrier_buttons['제이엘'].click();settle();s.grab().save(str(OUT/'N11-JL.png'))
            s.print_button.click();settle();check(code,'print scope modal opened',s.dialog is not None)
            check(code,'no actual print action enabled',not s.dialog.buttons['print'].isEnabled() and 'QtPrintSupport' not in ' '.join(sys.modules))
            check(code,'current period and carrier shown',all(value in s.print_summary.toPlainText() for value in (*s.applied_period,'제이엘','13건','2,080,000원','26건')))
            s.dialog.grab().save(str(OUT/'N11-print-scope.png'));s.print_targets[0].setChecked(False);settle();check(code,'AJ-only scope omits freight', '운송비 대상' not in s.print_summary.toPlainText() and 'AJ 대상' in s.print_summary.toPlainText())
            s.print_targets[1].setChecked(False);settle();check(code,'empty print target explained','출력할 대상을 선택' in s.print_summary.toPlainText())
            s.dialog.reject();settle();s.closing_dates[0].setDate(QDate(2026,11,2));settle();check(code,'unapplied period not misrepresented as printed query',not s.print_button.isEnabled() and '아직 조회되지' in s.closing_applied.text())
            s.closing_dates[0].setDate(QDate(2026,11,1));settle();check(code,'current period restores scope access',s.print_button.isEnabled())
    elif code=='N12':
        metrics['calendar']=dict(horizontal=s.month_grid.horizontalSpacing(),vertical=s.month_grid.verticalSpacing(),cells=[b.size().toTuple() for b in s.month_buttons[:7]],ratio=s.calendar_region.width()/s.todo_region.width())
        if args.mode=='after':
            check(code,'horizontal half and vertical unchanged',s.month_grid.horizontalSpacing()==12 and s.month_grid.verticalSpacing()==8)
            check(code,'calendar todo 2:1',abs(s.calendar_region.width()/s.todo_region.width()-2)<.015)
            check(code,'no always-visible edit/delete buttons',all(not task['edit'].isVisibleTo(s) and not task['delete'].isVisibleTo(s) and task['more'].size().toTuple()==(48,48) for task in s.todo_cards))
            task=s.todo_cards[0];task['check'].click();settle();check(code,'checkbox completion preserved',task['check'].isChecked())
            task['more'].click();settle();s.grab().save(str(OUT/'N12-menu-open.png'))
            menu_rect=QRect(pos(task['menu'],s),task['menu'].size())
            others=[QRect(pos(other['card'],s),other['card'].size()) for other in s.todo_cards if other is not task]
            check(code,'menu is inside owning card and does not cover other tasks',QRect(pos(task['card'],s),task['card'].size()).contains(menu_rect) and all(not menu_rect.intersects(r) for r in others))
            check(code,'more does not toggle completion',task['check'].isChecked())
            QTest.keyClick(task['edit'],Qt.Key.Key_Escape);settle();check(code,'Escape closes menu',not task['menu'].isVisibleTo(s))
            s.todo_input.setText('아직 추가하지 않은 입력')
            task['more'].click();settle();s.todo_cards[1]['more'].click();settle()
            check(code,'opening another menu closes the first without changing completion',not task['menu'].isVisibleTo(s) and s.todo_cards[1]['menu'].isVisibleTo(s) and task['check'].isChecked())
            s.todo_cards[1]['more'].click();settle();task['more'].click();settle();task['edit'].click();settle()
            old_title=task['text'];s.todo_edit_field.setText('취소할 수정 내용');s.dialog.buttons['cancel'].click();settle()
            check(code,'rename cancellation preserves title and completion',task['text']==old_title and task['check'].isChecked())
            check(code,'menu and rename cancellation preserve pending quick input',s.todo_input.text()=='아직 추가하지 않은 입력')
            task['more'].click();settle();task['edit'].click();settle();s.todo_edit_field.clear();check(code,'empty rename cannot save',not s.dialog.buttons['save'].isEnabled())
            s.todo_edit_field.setText('수정한 합성 할 일');s.dialog.buttons['save'].click();settle();check(code,'rename preserves completion',task['text']=='수정한 합성 할 일' and task['check'].isChecked())
            task['more'].click();settle();task['delete'].click();settle();check(code,'delete confirmation uses current title','수정한 합성 할 일' in s.dialog.message.text())
            s.dialog.grab().save(str(OUT/'N12-delete-confirm.png'));s.dialog.buttons['cancel'].click();settle();check(code,'delete cancellation preserves task',task in s.todo_cards and task['check'].isChecked())
            before=[x['text'] for x in s.todo_cards];task['more'].click();settle();task['delete'].click();settle();s.dialog.buttons['confirm'].click();settle();check(code,'delete changes only chosen task',[x['text'] for x in s.todo_cards]==before[1:])
            remaining=s.todo_cards[0];previous=remaining['check'].isChecked();QTest.mouseClick(remaining['label'],Qt.MouseButton.LeftButton);settle();check(code,'title click still toggles checkbox',remaining['check'].isChecked()!=previous)
            s.todo_input.setText('긴 합성 업무 제목 · Long title '+('한글과 숫자 12345 '*12));s.add_todo();settle();check(code,'long task does not break 2:1 layout',abs(s.calendar_region.width()/s.todo_region.width()-2)<.015)
            old_month=s.schedule_date.date().month();s.shift_month(1);settle();check(code,'month navigation retained',s.schedule_date.date().month()!=old_month and s.month_grid.horizontalSpacing()==12)
    s.close();s.deleteLater();settle()

# Protected views: no layout/font/palette changes, compared pixel for pixel later.
for code in ('N01','N05','N08','N16'):
    s=ui.Surface();prepare(s,code);s.grab().save(str(OUT/(code+'-protected.png')))
    if args.mode=='after' and code=='N05':
        field=s.editor_inputs['거래처'];field.setFocus();field.selectAll();QTest.keyClicks(field,'Protected memo');s.navigate('홈');settle()
        check('protection','unsaved input still protected',s.dialog is not None and set(s.dialog.buttons)=={'continue','save'})
        s.dialog.buttons['continue'].click();settle();check('protection','continue retains edit',field.text()=='Protected memo' and s.editor_dirty)
        s.request_save();settle()
    s.close();s.deleteLater();settle()

result={'mode':args.mode,'qt_platform':'offscreen','qt_scale':1,'canvas':[1920,1080],'groups':['N02','N10','N11','N12','protection'],
    'checks':checks,'passed':sum(x['passed'] for x in checks),'failed':sum(not x['passed'] for x in checks),'metrics':metrics,
    'not_run':['Windows physical monitor 100%','125%','150%','responsive layout','real printer','real business DB and EXE']}
(OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:result[k] for k in ('mode','passed','failed')},ensure_ascii=False))
raise SystemExit(1 if result['failed'] else 0)
