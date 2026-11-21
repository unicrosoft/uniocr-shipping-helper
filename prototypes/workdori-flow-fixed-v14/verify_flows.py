"""Synthetic regression checks for the five observed prototype flow defects."""
from pathlib import Path
import sys,json,importlib.util
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-flow-fixes-20261120';OUT.mkdir(exist_ok=True)
baseline='--baseline' in sys.argv
folder='workdori-common-applied-v14' if baseline else 'workdori-flow-fixed-v14'
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('Synthetic UI only')
sys.addaudithook(audit)
sys.path.insert(0,str(ROOT/'prototypes'/folder))
spec=importlib.util.spec_from_file_location('flow_target',ROOT/'prototypes'/folder/'app.py')
ui=importlib.util.module_from_spec(spec);sys.modules[spec.name]=ui;spec.loader.exec_module(ui)
from PySide6.QtWidgets import QApplication,QLineEdit,QPlainTextEdit,QScrollArea
from PySide6.QtCore import QDate,QPoint
from PySide6.QtGui import QFont
app=QApplication([]);ui.load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(ui.tabular(font));checks=[]
def settle():
    for _ in range(8):app.processEvents()
def check(name,value):checks.append({'name':name,'passed':bool(value)})
def close(s):
    if s.dialog:s.dialog.done(0)
    s.editor_dirty=s.comment_dirty=False;s.close();s.deleteLater();settle()
s=ui.Surface();s.show_screen('N02');s.day_input.setDate(QDate(2026,11,2));settle();s.select_list_record(s.day_table,0);s.open_editor('출고 수정');settle()
check('selected B binds B editor',s.editor_inputs['거래처'].text()=='합성 거래처 B')
s.editor_inputs['거래처'].setText('QA_저장값');s.mark_dirty();s.request_save();settle()
check('saved customer appears in detail and daily list','QA_저장값' in s.detail_customer.text() and 'QA_저장값' in s.day_table.item(0,1).text())
s.open_editor('출고 수정');s.editor_inputs['메모'].setText('QA_보호할 메모');s.mark_dirty();s.nav_buttons['홈'].click();settle();s.dialog.buttons['continue'].click();settle()
check('cancelled navigation has one correct selected menu',[k for k,b in s.nav_buttons.items() if b.isChecked()]==['출고'])
close(s)
w=ui.Window();w.resize(1920,1009);w.show();w.surface.show_screen('N05');settle();area=w.findChild(QScrollArea)
save=w.surface.editor_save;rect=area.viewport().rect();p=save.mapTo(area.viewport(),QPoint())
check('save button fully visible without outer scroll at full HD client',rect.contains(p) and rect.contains(p+QPoint(save.width()-1,save.height()-1)) and area.verticalScrollBar().value()==0)
w.surface.editor_dirty=False;w.close();w.deleteLater();settle()
s=ui.Surface();s.show_screen('N12');e=s.event_rows[0];s.event_form(e);settle();d=s.dialog;d.findChildren(QLineEdit)[0].setText('QA_일정 수정');d.findChild(QPlainTextEdit).setPlainText('보호할 본문');d.reject();settle()
check('calendar dirty close asks before losing input',s.dialog is not None and s.dialog is not d and set(s.dialog.buttons)=={'continue','save'})
if s.dialog is not None and s.dialog is not d:s.dialog.buttons['continue'].click();settle()
if hasattr(s,'event_editor') and s.event_editor is not None:
    s.event_editor.title_input.setText(e['title']);s.event_editor.body_input.setPlainText(e['body']);s.event_editor.reject();settle()
close(s)
result={'baseline':baseline,'platform':app.platformName(),'method':'offscreen Qt synthetic regression','checks':checks,'passed':sum(c['passed'] for c in checks),'failed':sum(not c['passed'] for c in checks)}
(OUT/('baseline-regressions.json' if baseline else 'fixed-regressions.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False))
raise SystemExit(result['failed']!=5 if baseline else bool(result['failed']))
