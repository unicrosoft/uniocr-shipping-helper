"""Only the memory UI proposal. Not a product, SQLite or EXE regression suite."""
from pathlib import Path
from copy import deepcopy
import json,sys
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QPushButton
from preview import ROOT,Preview,Editor,Prompt,demo_rows,guard

OUT=ROOT/'output/design/kpp-movement-simple-v1-20261123';OUT.mkdir(parents=True,exist_ok=True)
sys.addaudithook(guard);app=QApplication([]);checks=[]
def settle():
    for _ in range(4):app.processEvents();QTest.qWait(5)
def check(value,name):
    checks.append(dict(name=name,passed=bool(value)));assert value,name
def capture(w,name,size):
    w.show();settle();w.resize(*size);settle();check(w.grab().save(str(OUT/name)),name+' saved')
def prompt(key):
    errors=[]
    def act():
        d=app.activeModalWidget()
        if isinstance(d,Prompt):d.buttons[key].click()
        else:errors.append('Expected explicit Prompt')
    QTimer.singleShot(40,act);return errors

w=Preview();capture(w,'01-movement-list.png',(1920,1080))
check(not any('계정' in b.text() or '기초' in b.text() or '잔량' in b.text() for b in w.findChildren(QPushButton)),'no account/opening/balance action in new UI')
check(w.list.rowCount()==4 and w.rows[-1]['state']=='취소','cancelled source remains visible; no deletion')
check(w.list.item(0,5).textAlignment()&Qt.AlignmentFlag.AlignRight,'quantity column right aligned')
check(w.list.columnWidth(0)>w.list.fontMetrics().horizontalAdvance('2026-11-23')+64,'full date fits without wrapping')
check(w.rect().contains(w.new_button.geometry()) and w.new_button.isVisible(),'main create control reachable')
baseline=deepcopy(w.rows)
d=Editor(w);d.fill(demo_rows()[0]);d.memo.setText('합성 확인 메모 · 실제 출고 수량 직접 입력')
capture(d,'02-movement-form.png',(960,760))
check(d.kind.currentText()=='출고' and d.company.currentText().startswith('합성'),'form demo uses explicit synthetic scope')
check(d.day.date().toString(Qt.DateFormat.ISODate)=='2026-11-23','example date not inferred from shipment')
for bad in ('0','-2','1O'):
    d.quantity.setText(bad);d.save();check(d.saved is None and d.quantity.text()==bad and d.notice.text(),'invalid quantity retains input: '+bad)
d.quantity.setText('72');d.notice.setText('');errors=prompt('cancel');d.save();check(not errors and d.saved is None and d.quantity.text()=='72','save confirmation cancel keeps draft')
errors=prompt('cancel');d.reject();check(not errors and d.isVisible() and d.quantity.text()=='72','unsaved close continue editing preserves input')
errors=prompt('confirm');d.save();check(not errors and d.saved and d.saved['quantity']=='72','explicit confirmation yields memory save only')
w.rows.append(d.saved);w.reload();check(len(w.rows)==5 and baseline==w.rows[:4],'new record does not rewrite previous rows')
d.deleteLater();settle()
w.kind.setCurrentIndex(w.kind.findText('회수'));w.reload();check(w.list.rowCount()==2 and all(w.rows[i]['kind']=='회수' for i in w.mapping),'return filter preserves cancelled entries')
w.kind.setCurrentIndex(0);w.query.setText('존재하지 않는 합성값');w.reload();check(w.empty.isVisible() and not w.edit_button.isEnabled(),'empty filter has no stale selection or enabled edit')
w.query.clear();w.reload()
standalone=Editor(w);value=demo_rows()[1];standalone.fill(value);standalone.quantity.setText('999');errors=prompt('confirm');standalone.save()
check(not errors and standalone.saved['kind']=='회수' and standalone.saved['quantity']=='999','movement-only proposal allows independent return without opening or balance calculation')
standalone.deleteLater();settle()
edit=Editor(w,w.rows[0]);edit.quantity.setText('71');edit.save();check(edit.saved is None and '사유' in edit.notice.text(),'correction needs reason and preserves prior row')
edit.reason.setText('합성 수량 오기 정정');errors=prompt('confirm');edit.save();check(not errors and edit.saved['quantity']=='71' and w.rows[0]['quantity']=='72','correction copy remains separate until parent accepts')
edit.deleteLater();settle()
w.list.setCurrentCell(0,0);settle()
def cancel_reason():
    d=app.activeModalWidget();check(isinstance(d,Prompt),'cancel uses explicit prompt')
    from PySide6.QtWidgets import QLineEdit
    check(not d.buttons['confirm'].isEnabled(),'cancel blocked without reason')
    d.findChild(QLineEdit).setText('합성 중복 기록');d.buttons['confirm'].click()
QTimer.singleShot(40,cancel_reason);w.cancel_record();check(w.rows[0]['state']=='취소' and len(w.rows)==5 and w.history[0][1]['quantity']=='72','cancel preserves previous value and row')
empty=Preview(rows=[]);capture(empty,'03-empty.png',(1920,1080));check(empty.empty.isVisible() and empty.new_button.isEnabled(),'first movement does not require account registration')
empty.close();empty.deleteLater();settle()
for event in ('sqlite3.connect','socket.connect','winreg.SetValue'):
    try:sys.audit(event,None)
    except PermissionError:check(True,'guard rejects '+event)
    else:check(False,'guard rejects '+event)
check(not any(x.startswith(('uni_data','shipping_store','pallet_ui')) for x in sys.modules),'product data/UI module not imported')
w.close();w.deleteLater();settle()
result=dict(passed=True,checks=checks,scope='Synthetic memory UI only; offscreen Qt100,1920x1080 view and960x760 form. Not Windows/DB/save/restart verification.',screens=['01-movement-list.png','02-movement-form.png','03-empty.png'],actual_business_data_used=False,product_or_db_changed=False,storage_persistence_implemented=False)
(OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(passed=True,checks=len(checks),screens=result['screens'],scope=result['scope']),ensure_ascii=False))
