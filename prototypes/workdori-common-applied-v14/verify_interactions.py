"""Interactions retained across common parts, including custom prompt inputs."""
from pathlib import Path
import sys,json,ctypes
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-common-applied-20261120';CAP=OUT/'examples';CAP.mkdir(exist_ok=True)
def audit(event,args):
 if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('Synthetic UI only')
sys.addaudithook(audit)
import app as ui
from PySide6.QtCore import Qt,QPoint,QDate
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QWidget,QLineEdit,QPlainTextEdit,QDateEdit,QPushButton,QToolButton,QSpinBox,QTableView
from PySide6.QtTest import QTest
from workdori_ui_v14 import CalendarPopup
from PIL import Image
app=QApplication([]);ui.load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(ui.tabular(f));checks=[];examples=[]
def settle():
 for _ in range(5):app.processEvents();QTest.qWait(20)
def check(name,ok):
 checks.append({'name':name,'passed':bool(ok)})
 if not ok:print('FAIL',name)
def scene(code):
 s=ui.Surface();s.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint);s.move(0,0);s.show();s.setFixedSize(1920,1080);s.show_screen(code);settle();return s
def capture(s,name,part=None):
 s.grab().save(str(CAP/(name+'-base.png')));im=Image.open(CAP/(name+'-base.png')).convert('RGB')
 if part:
  part.grab().save(str(CAP/(name+'-part.png')));p=part.mapToGlobal(QPoint())-s.mapToGlobal(QPoint());im.paste(Image.open(CAP/(name+'-part.png')).convert('RGB'),(p.x(),p.y()))
 im.save(CAP/(name+'.png'));examples.append({'name':name,'part_size':list(part.size().toTuple()) if part else None})
def clean(s):
 if s.dialog:s.dialog.reject();settle()
 s.editor_dirty=s.comment_dirty=False;s.close();s.deleteLater();settle()
# Real entry paths to the common date popup, including hidden journal tab.
for code,field in [('N02','day_input'),('N11','closing_dates'),('N12','schedule_date'),('N15','journal_date')]:
 s=scene(code);d=getattr(s,field);d=d[1] if isinstance(d,(tuple,list)) else d
 original=d.date();d.setFocus();QTest.mouseClick(d,Qt.MouseButton.LeftButton,pos=QPoint(d.width()-16,d.height()//2));settle();cal=d.calendarWidget();check(code+' actual popup v14',isinstance(cal,CalendarPopup) and cal.isVisible());capture(s,code+'-date-popup',cal)
 view=cal.findChild(QTableView,'qt_calendar_calendarview');view.setFocus();QTest.keyClick(view,Qt.Key.Key_Left);settle();want=original.addDays(-1);check(code+' native keyboard date candidate',cal.selectedDate()==want)
 QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,pos=view.visualRect(view.currentIndex()).center());settle();check(code+' explicit mouse selection',d.date()==want and not cal.isVisible());check(code+' date format unchanged',d.displayFormat()=='yyyy.MM.dd');d.setDate(original);settle()
 # Check the native year edit remains inside the header after generic restyling.
 s.apply_skin(s.stack.currentWidget());settle();QTest.mouseClick(d,Qt.MouseButton.LeftButton,pos=QPoint(d.width()-16,d.height()//2));settle();year_button=cal.findChild(QToolButton,'qt_calendar_yearbutton');year_button.click();settle();year=cal.findChild(QSpinBox,'qt_calendar_yearedit');e=year.lineEdit();check(code+' year text not clipped',year.isVisible() and e.minimumHeight()==0 and e.y()>=0 and e.y()+e.height()<=year.height());QTest.keyClick(year,Qt.Key.Key_Escape);cal.hide();clean(s)
s=scene('N15');s.pages['일정·업무'].widget(1).setCurrentIndex(1);settle();dates=[d for d in s.findChildren(QDateEdit) if d.isVisibleTo(s)];check('manual journal date adopted',len(dates)==1 and isinstance(dates[0].calendarWidget(),CalendarPopup));clean(s)
# Task edit: same field object, same blank-value and save/cancel rules.
s=scene('N12');task=s.todo_cards[0];original=task['text'];s.edit_task(task);settle();d=s.dialog;field=s.todo_edit_field;capture(s,'todo-edit',d);check('task prompt adopts same input object',hasattr(d,'_content_presentation') and field.parentWidget() is not None and field in d.findChildren(QLineEdit));field.clear();settle();check('task blank blocks save',not d.buttons['save'].isEnabled());field.setText('보존할 합성 할 일');d.buttons['cancel'].click();settle();check('task cancel retains original',task['text']==original)
s.edit_task(task);settle();s.todo_edit_field.setText('수정한 합성 할 일');s.dialog.buttons['save'].click();settle();check('task explicit save updates same task',task['text']=='수정한 합성 할 일');clean(s)
# Event form extra multiline controls keep their values and explicit callback.
s=scene('N12');count=len(s.event_rows);s.new_event();settle();d=s.dialog;title=d.findChildren(QLineEdit)[0];body=d.findChild(QPlainTextEdit);capture(s,'event-form',d);check('event initial empty rule unchanged',not d.buttons['save'].isEnabled());title.setText('합성 새 일정');body.setPlainText('원문 그대로 보존\n둘째 줄');settle();check('event input widgets retained',title.text()=='합성 새 일정' and body.toPlainText()=='원문 그대로 보존\n둘째 줄');check('event form within screen',d.width()<=1920 and d.height()<=1080);d.buttons['save'].click();settle();check('event explicit memory save',len(s.event_rows)==count+1 and s.event_rows[-1]['title']=='합성 새 일정' and s.event_rows[-1]['body']=='원문 그대로 보존\n둘째 줄');clean(s)
# Print scope controls and disabled actual printing remain as before.
s=scene('N11');check('existing print-scope gate initially enabled',s.print_button.isEnabled());s.print_button.click();settle();d=s.dialog;capture(s,'print-scope',d);check('print scope dialog adopts content presentation',hasattr(d,'_content_presentation'));check('printing still disabled',not d.buttons['print'].isEnabled());snapshot=s.last_print_snapshot;both=s.print_summary.toPlainText();s.print_targets[0].setChecked(False);settle();check('print checkbox updates existing summary',s.print_summary.toPlainText()!=both and s.last_print_snapshot==snapshot);check('print scope fits controls',d.width()<=1920 and d.height()<=1080 and s.print_summary.height()>=280);d.buttons['close'].click();settle();check('print scope closes normally',s.dialog is None);clean(s)
# Main entry dialogs and a same-process unsaved journal transition.
s=scene('N09');s.editor_inputs['수량'].setText('13');s.mark_dirty();s.request_save();settle();capture(s,'aj-save-confirm',s.dialog);check('AJ save still requires confirmation',s.dialog is not None and 'save' in s.dialog.buttons);s.dialog.reject();settle();check('AJ cancel retains dirty editor',s.editor_dirty);clean(s)
s=scene('N15');s.journal_comment.setPlainText('보호할 합성 코멘트');s.show_screen('N01');settle();capture(s,'journal-unsaved',s.dialog);check('journal dirty transition is guarded',s.dialog is not None and s.current_nav=='일정·업무');s.dialog.buttons['continue'].click();settle();check('journal continue retains input',s.journal_comment.toPlainText()=='보호할 합성 코멘트' and s.comment_dirty);clean(s)
# Repeat common application does not recreate popups or duplicate behavior.
s=scene('N02');popup=s.day_input.calendarWidget();events=[];s.day_input.dateChanged.connect(lambda value:events.append(value));date=s.day_input.date()
for _ in range(3):s.apply_skin(s.stack.currentWidget());settle()
check('date popup identity stable on re-style',s.day_input.calendarWidget() is popup);check('restyle never changes date or emits change',s.day_input.date()==date and not events)
month=s.month;s.day_input.setDate(QDate(2026,12,2));settle();check('daily month crossing preserves monthly independence',s.month==month and s.sync.isChecked());day=s.day_input.date();s.month_next.click();settle();check('monthly navigation preserves daily date',s.day_input.date()==day);clean(s)
result={'checks':checks,'passed':sum(c['passed'] for c in checks),'failed':sum(not c['passed'] for c in checks),'examples':examples,'platform':app.platformName(),'scale':1,'data':'synthetic in-memory only'};(OUT/'interaction-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:result[k] for k in ('passed','failed')}));raise SystemExit(bool(result['failed']))
