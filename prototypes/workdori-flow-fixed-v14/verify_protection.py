"""Record isolation, failed saves and event input protection; no DB/network."""
from pathlib import Path
import sys,json,copy
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-flow-fixes-20261120'
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('UI-only synthetic QA')
sys.addaudithook(audit)
import app as ui
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtCore import QDate,Qt,QPoint
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
app=QApplication([]);ui.load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(ui.tabular(font));checks=[]
def settle():
    for _ in range(8):app.processEvents()
def check(name,ok):checks.append(dict(name=name,passed=bool(ok)))
def clean(s):
    editor=s.event_editor
    if editor is not None:
        if editor.guard:editor.guard.reject();settle()
        editor.title_input.setText(editor.initial_title);editor.body_input.setPlainText(editor.initial_body);editor.reject();settle()
    if s.dialog:s.dialog.reject();settle()
    s.editor_dirty=s.comment_dirty=False;s.close();s.deleteLater();settle()
s=ui.Surface();before=copy.deepcopy(ui.SHIPMENTS);s.show_screen('N02');s.day_input.setDate(QDate(2026,11,2));settle();s.select_list_record(s.day_table,0);index=s.selected_record
s.open_editor('출고 수정');check('B place bound to selected record',s.editor_inputs['하차지'].text()=='서울 성수 창고')
check('unknown loading date and time remain unspecified',s.editor_inputs['상차 예정일'].text()=='미정' and s.editor_inputs['상차 예정시간'].text()=='미정')
check('shared A item is not presented as B source item',s.item_table.item(0,0).text()=='미정')
s.editor_inputs['거래처'].setText('QA_B');s.editor_inputs['하차지'].setText('QA_납품 장소');s.editor_inputs['메모'].setText('QA_미저장');s.mark_dirty();s.fail_save=True;s.request_save();settle()
check('synthetic failed save preserves inputs and current record',s.editor_inputs['메모'].text()=='QA_미저장' and s.shipments[index]==before[index] and index not in s.shipment_fields)
s.dialog.reject();s.fail_save=False;s.editor_inputs['거래처'].clear();s.request_save();settle()
check('missing required customer cannot mutate source record',s.dialog is not None and s.shipments[index]==before[index])
s.dialog.reject();s.editor_inputs['거래처'].setText('QA_B');s.item_table.item(0,0).setText('QA_수동품목');s.item_table.item(0,2).setText('24');s.request_save();settle()
check('save preserves fixture date time state without reinterpretation',all(s.shipments[index][k]==before[index][k] for k in ('day','time','state','urgent','quantity')))
check('other shipments unchanged',all(s.shipments[i]==r for i,r in enumerate(before) if i!=index))
check('global fixtures never mutated',ui.SHIPMENTS==before)
check('detail displays saved place and item','QA_납품 장소' in s.detail_place.text() and s.detail_item_table.item(0,0).text()=='QA_수동품목')
s.search.setText('QA_납품');settle();check('edited place participates in existing search',s.day_table.rowCount()==1 and 'QA_B' in s.day_table.item(0,1).text())
s.search.clear();s.customer_filter.setCurrentText('QA_B');settle();check('customer filter includes renamed record',s.day_table.rowCount()==1)
s.open_editor('출고 수정');check('reopen restores all saved edited fields',s.editor_inputs['하차지'].text()=='QA_납품 장소' and s.editor_inputs['메모'].text()=='QA_미저장' and s.item_table.item(0,0).text()=='QA_수동품목')
s.editor_inputs['메모'].setText('QA_다른 화면 이동');s.mark_dirty();s.nav_buttons['홈'].click();settle();s.dialog.reject();settle();check('guard X keeps a single active module and dirty memo',[name for name,b in s.nav_buttons.items() if b.isChecked()]==['출고'] and s.editor_inputs['메모'].text()=='QA_다른 화면 이동')
s.nav_buttons['홈'].click();settle();s.dialog.buttons['save'].click();settle();check('save and move stores before navigation',s.current_nav=='홈' and s.shipment_fields[index]['메모']=='QA_다른 화면 이동')
other=ui.Surface();check('fresh preview instance has unmodified synthetic records',other.shipments==before);clean(other);clean(s)
s=ui.Surface();s.show_screen('N02');today_index=next(i for i,r in enumerate(s.shipments) if r['customer']=='합성 거래처 B' and r['day']==ui.TODAY)
s.show_shipment(today_index);s.open_editor('출고 수정');s.editor_inputs['거래처'].setText('QA_홈B');s.mark_dirty();s.request_save();settle()
today=[i for i,r in enumerate(s.shipments) if r['day']==ui.TODAY];home_row=today.index(today_index)
check('home shows edited same-day shipment name','QA_홈B' in s.home_shipments.item(home_row,1).text())
check('home tooltip matches updated name',s.home_shipments.item(home_row,1).toolTip()==s.home_shipments.item(home_row,1).text())
check('same customer on different dates remains independent',s.shipments[index]['customer']=='합성 거래처 B');clean(s)
for action in ('cancel','x','escape'):
    s=ui.Surface();s.show_screen('N12');original=copy.deepcopy(s.event_rows);s.event_form(s.event_rows[0]);settle();d=s.event_editor
    check(action+' original form button order unchanged',list(d.buttons)==['cancel','save'])
    d.title_input.setText('QA_일정');d.body_input.setPlainText('첫 줄\n둘째 줄')
    if action=='cancel':d.buttons['cancel'].click()
    elif action=='x':d.findChild(QPushButton,'closeDialog').click()
    else:QTest.keyClick(d,Qt.Key.Key_Escape)
    settle();g=s.dialog;check(action+' close guards unsaved input',g is not d and set(g.buttons)=={'continue','save'})
    check(action+' guard wording unchanged',g.windowTitle()==ui.UNSAVED_TITLE and g.message.text()==ui.UNSAVED_BODY)
    g.buttons['continue'].click();settle();check(action+' continue retains fields',s.dialog is d and d.title_input.text()=='QA_일정' and d.body_input.toPlainText()=='첫 줄\n둘째 줄' and s.event_rows==original)
    d.reject();settle();s.dialog.reject();settle();check(action+' guard X retains fields',s.dialog is d and d.is_dirty() and s.event_rows==original)
    d.reject();settle();s.dialog.buttons['save'].click();settle();check(action+' explicit save applies just selected event',s.dialog is None and s.event_editor is None and s.event_rows[0]['title']=='QA_일정' and s.event_rows[1:]==original[1:])
    clean(s)
s=ui.Surface();s.show_screen('N12');count=len(s.event_rows);s.new_event();settle();d=s.event_editor
check('new blank event save remains disabled',not d.buttons['save'].isEnabled());d.reject();settle();check('untouched event closes without extra guard',s.dialog is None and len(s.event_rows)==count)
s.event_form(s.event_rows[0]);settle();d=s.event_editor;d.title_input.clear();d.reject();settle();check('invalid title disables guarded save',not s.dialog.buttons['save'].isEnabled());s.dialog.buttons['continue'].click();settle();d.title_input.setText(d.initial_title);d.reject();settle();check('restored original text becomes clean',s.dialog is None);clean(s)
w=ui.Window();w.resize(1920,1009);w.show();w.surface.show_screen('N12');settle();s=w.surface;s.event_form(s.event_rows[0]);settle();s.event_editor.body_input.setPlainText('창 종료 전 보호');w.close();settle();check('window close guards event input',w.isVisible() and s.event_editor.guard is s.dialog)
s.dialog.buttons['continue'].click();settle();check('window close cancelled preserves event body',w.isVisible() and s.event_editor.body_input.toPlainText()=='창 종료 전 보호')
w.close();settle();s.dialog.buttons['save'].click();settle();check('window save close stores event then exits',not w.isVisible() and s.event_rows[0]['body']=='창 종료 전 보호')
result={'platform':app.platformName(),'method':'offscreen synthetic checks; process memory only','checks':checks,'passed':sum(c['passed'] for c in checks),'failed':sum(not c['passed'] for c in checks)}
(OUT/'protection-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False));raise SystemExit(bool(result['failed']))
