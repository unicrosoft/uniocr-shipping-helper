"""Native Windows 1920x1080/100% prompt-only checks and screenshots."""
from pathlib import Path
import sys,json,hashlib,ctypes
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-prompt-compact-20261120';CAP=OUT/'captures';CAP.mkdir(exist_ok=True)
sys.path.insert(0,str(ROOT/'prototypes'));sys.path.insert(0,str(ROOT/'scripts'))
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('Prompt-only checks')
sys.addaudithook(audit)
from workdori_prompt_compact import Prompt
from workdori_ui_v14 import Prompt as BeforePrompt
from workdori_ui.assets import load_fonts,tabular
from module_manifest import manifest
from fixtures import TITLE,ACTIONS,SHORT,LONG
from PySide6.QtCore import Qt,QPoint,qVersion
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QPushButton
from PySide6.QtTest import QTest
app=QApplication([]);load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(tabular(f));host=QWidget();host.resize(1000,800);host.move(100,100);host.show();checks=[];measures=[]
def settle():
    for _ in range(5):app.processEvents();QTest.qWait(20)
def check(name,ok):
    checks.append({'name':name,'passed':bool(ok)})
    if not ok:print('FAIL',name)
def open_prompt(cls,body,*,focus=False,disabled=False):
    p=cls(host,TITLE,body,ACTIONS);p.buttons['save'].setEnabled(not disabled);p.open();settle();p.activateWindow()
    if focus:p.buttons['save'].setFocus(Qt.FocusReason.TabFocusReason)
    else:p.setFocus()
    settle();return p
def measure(p,case):
    title=next(x for x in p.findChildren(QLabel) if x.property('role')=='section')
    return {'case':case,'size':list(p.size().toTuple()),'title_px':title.font().pixelSize(),'title_weight':title.font().weight(),'body_px':p.message.font().pixelSize(),'body_weight':p.message.font().weight(),'body_line_height':p.message.fontMetrics().lineSpacing(),'body_size':list(p.message.size().toTuple()),'body_required_height':p.message.heightForWidth(p.message.width()),'layout_height':p.layout().totalHeightForWidth(p.width()),'buttons':{k:{'caption':b.text(),'size':list(b.size().toTuple()),'font_px':b.font().pixelSize(),'weight':b.font().weight()} for k,b in p.buttons.items()}}
for name,body in [('short',SHORT),('long',LONG)]:
    for suffix,cls in [('before',BeforePrompt),('after',Prompt)]:
        p=open_prompt(cls,body);p.grab().save(str(CAP/(name+'-'+suffix+'.png')));m=measure(p,name+'-'+suffix);measures.append(m);print(m['case'],m['size'],'body',m['body_size'],m['body_required_height'],'layout',m['layout_height'])
        check(name+' '+suffix+' exact wording',p.message.text()==body and p.windowTitle()==TITLE and list(p.buttons)==[a[1] for a in ACTIONS] and [b.text() for b in p.buttons.values()]==[a[0] for a in ACTIONS])
        if suffix=='after':
            check(name+' content height fits',p.message.height()>=p.message.heightForWidth(p.message.width()))
            check(name+' root is content sized',0<=p.height()-p.layout().totalHeightForWidth(p.width())<8)
            check(name+' no fixed dialog height',p.maximumHeight()>p.height() and p.minimumHeight()<p.maximumHeight())
            check(name+' title 24 Bold700',m['title_px']==24 and m['title_weight']==700)
            check(name+' body 20 Regular400',m['body_px']==20 and m['body_weight']==400)
            check(name+' buttons 18 Semibold600 min48',all(b.font().pixelSize()==18 and b.font().weight()==600 and b.height()>=48 for b in p.buttons.values()))
            close=p.findChild(QPushButton,'closeDialog');controls=[close,*p.buttons.values()];positions=[b.mapTo(p,QPoint()) for b in controls]
            check(name+' buttons contained',all(x.x()>=0 and x.y()>=0 and x.x()+b.width()<=p.width() and x.y()+b.height()<=p.height() for b,x in zip(controls,positions)))
            check(name+' no button overlap',not p.buttons['continue'].geometry().intersects(p.buttons['save'].geometry()) and positions[0].y()+close.height()<=positions[1].y())
            check(name+' captions not clipped',all(b.width()>=b.fontMetrics().horizontalAdvance(b.text())+32+(24 if not b.icon().isNull() else 0) for b in p.buttons.values()))
            check(name+' no vertical filler',all(p.layout().itemAt(i).spacerItem() is None for i in range(p.layout().count())))
        p.reject();settle()
a={m['case']:m for m in measures};check('short shrinks from v14',a['short-after']['size'][0]<a['short-before']['size'][0] and a['short-after']['size'][1]<a['short-before']['size'][1]);check('long grows with content',a['long-after']['size'][1]>a['short-after']['size'][1]);check('long paragraph wraps naturally',a['long-after']['body_required_height']>len(LONG.splitlines())*a['long-after']['body_line_height'] and a['long-after']['body_size'][0]<=720)
# Text updates must shrink as well as grow; no retained old minimum height.
p=open_prompt(Prompt,LONG);long_size=p.size();p.message.setText(SHORT);settle();check('long to short shrinks',p.height()<long_size.height() and p.size().toTuple()==tuple(a['short-after']['size']));p.message.setText(LONG);settle();check('short to long refits',p.size()==long_size and p.message.height()>=p.message.heightForWidth(p.message.width()));p.reject();settle()
for key in ('continue','save'):
    p=open_prompt(Prompt,SHORT);p.buttons[key].click();settle();check(key+' preserves result',p.choice==key and p.result()==p.DialogCode.Accepted)
p=open_prompt(Prompt,SHORT);p.findChild(QPushButton,'closeDialog').click();settle();check('x unchanged',p.choice is None and p.result()==p.DialogCode.Rejected)
p=open_prompt(Prompt,SHORT);QTest.keyClick(p,Qt.Key.Key_Escape);settle();check('Esc unchanged',p.choice is None and not p.isVisible())
results=[];orders=[]
for cls in (BeforePrompt,Prompt):
    p=open_prompt(cls,SHORT,focus=True);QTest.keyClick(p.buttons['save'],Qt.Key.Key_Return);settle();results.append((p.choice,p.result()));p.reject();settle()
    p=open_prompt(cls,SHORT);p.findChild(QPushButton,'closeDialog').setFocus();order=[]
    for _ in range(3):
        w=app.focusWidget();order.append(w.text() if isinstance(w,QPushButton) else type(w).__name__);QTest.keyClick(w,Qt.Key.Key_Tab);settle()
    orders.append(order);p.reject();settle()
check('Enter matches v14',results[0]==results[1] and results[1][0]=='save');check('Tab order matches v14',orders[0]==orders[1]==['×','계속 편집','저장하고 이동'])
for state in ('focus','disabled','error'):
    body=LONG if state=='error' else SHORT;p=open_prompt(Prompt,body,focus=state=='focus',disabled=state=='disabled');p.grab().save(str(CAP/('state-'+state+'.png')))
    check(state+' body visible',p.message.height()>=p.message.heightForWidth(p.message.width()))
    if state=='disabled':p.buttons['save'].click();check('disabled does not choose or close',p.choice is None and p.isVisible())
    if state=='focus':check('focus button not clipped',p.buttons['save'].hasFocus() and p.buttons['save'].height()>=48)
    p.reject();settle()
# An existing single line and a long unbroken identifier exercise text boundaries.
for name,body in [('one-line',SHORT.splitlines()[0]),('unbroken','합성자료ABC0123456789'*18)]:
    p=open_prompt(Prompt,body);check(name+' content retained and visible',p.message.text()==body and p.message.height()>=p.message.heightForWidth(p.message.width()));check(name+' fits desktop',p.width()<=host.screen().availableGeometry().width() and p.height()<=host.screen().availableGeometry().height());p.reject();settle()
dpi=ctypes.windll.user32.GetDpiForWindow;dpi.argtypes=[ctypes.c_void_p];dpi.restype=ctypes.c_uint
check('Windows 1920x1080 100percent',app.platformName()=='windows' and dpi(int(host.winId()))==96 and host.screen().devicePixelRatio()==1 and host.screen().size().toTuple()==(1920,1080))
before=json.loads((OUT/'before.json').read_text(encoding='utf-8'));check('product unchanged',manifest(ROOT)==before['product']);check('v14 and other parts unchanged',all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in before['previous'].items()))
report={'checks':checks,'passed':sum(x['passed'] for x in checks),'failed':sum(not x['passed'] for x in checks),'measurements':measures,'qt':qVersion(),'platform':app.platformName(),'dpi':dpi(int(host.winId())),'not_verified':['other scales','responsive layouts','other PC','product EXE','real data']}
(OUT/'test-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');host.close();print(json.dumps({k:report[k] for k in ('passed','failed')}));raise SystemExit(bool(report['failed']))
