"""Qt scale simulation only; does not claim physical Windows display validation."""
import sys,os,json
from pathlib import Path
from PySide6.QtCore import Qt,QPoint,QSize
from PySide6.QtGui import QFont,QFontInfo,QFontMetricsF
from PySide6.QtWidgets import QApplication,QPushButton,QTableWidget,QScrollArea,QLineEdit,QStyleOptionViewItem,QStyle
from PySide6.QtTest import QTest
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('No DB or network access in this design review')
sys.addaudithook(audit)
from app import Surface,Window,SCREENS,load_fonts,tabular,font_plan
scale=float(os.environ.get('QT_SCALE_FACTOR','1'));percent=round(scale*100)
root=Path(__file__).resolve().parents[2]
out=root/'output/design/workdori-readable-light-v12-20261119/scales'/str(percent);out.mkdir(parents=True,exist_ok=False)
app=QApplication([]);load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(tabular(font))
window=Window();window.resize(round(1920/scale),round(1080/scale));window.show();s=window.surface
checks=[];records=[]
def settle():app.processEvents();QTest.qWait(45);app.processEvents()
def check(name,yes):
    checks.append(dict(name=name,passed=bool(yes)))
    if not yes:print('FAIL',name)
for code in SCREENS:
    index=list(SCREENS).index(code)
    window.preview_selector.setCurrentIndex(index)
    if index==0:s.show_screen(code)
    settle()
    check(code+' design size retained',s.width()==1920 and s.height()==1080)
    check(code+' title font retained',s.page_title.font().pixelSize()==28 and QFontInfo(s.page_title.font()).family()=='Pretendard')
    plans=[]
    for t in s.stack.currentWidget().findChildren(QTableWidget):
        if not t.isVisibleTo(s) or not t.rowCount():continue
        d=t.itemDelegate();idx=t.model().index(0,0);op=QStyleOptionViewItem();d.initStyleOption(op,idx);op.rect=t.visualRect(idx)
        p1=d.plan(idx,op);op.state|=QStyle.StateFlag.State_Selected;p2=d.plan(idx,op)
        check(code+' selection does not reflow',p1==p2)
        check(code+' painted baselines fit cell',all(0<=x<max(1,op.rect.width()-32) and 0<y<=op.rect.height()-16 for x,y,_ in p1))
        plans.append(p1)
    original='주식회사 Long Customer 대한민국 합성 거래처 · 물류센터 제2동 2026-11-19 12,345박스'
    p=font_plan(original,font.toString(),360,64,int(Qt.AlignmentFlag.AlignLeft))
    check(code+' long mixed text constrained and original intact',original.endswith('12,345박스') and len(p)<=3 and all(y<=64 for _,y,_ in p))
    pic=s.grab();pic.save(str(out/f'{code}-full.png'))
    check(code+' physical capture matches Qt scale',pic.width()==round(1920*scale) and pic.height()==round(1080*scale))
    records.append(dict(code=code,dpr=s.devicePixelRatioF(),physical=[pic.width(),pic.height()],long_text_lines=p,table_plans=plans))
    if code=='N05':
        for edit in s.findChildren(QLineEdit):edit.deselect()
        window.grab().save(str(out/'N05-viewport-start.png'))
        area=next(w for w in window.findChildren(QScrollArea) if w.widget() is s)
        space_limited=area.horizontalScrollBar().maximum()>0 or area.verticalScrollBar().maximum()>0
        area.horizontalScrollBar().setValue(area.horizontalScrollBar().maximum());area.verticalScrollBar().setValue(area.verticalScrollBar().maximum());settle()
        window.grab().save(str(out/'N05-viewport-actions.png'))
        pos=s.editor_save.mapTo(area.viewport(),QPoint())
        check('save accessible by viewport scrolling',pos.x()>=0 and pos.y()>=0 and pos.x()+s.editor_save.width()<=area.viewport().width()+1 and pos.y()+s.editor_save.height()<=area.viewport().height()+1)
        area.horizontalScrollBar().setValue(0);area.verticalScrollBar().setValue(0)
for weight in (400,600,700):
    f=QFont(font);f.setWeight(QFont.Weight(weight));f=tabular(f)
    widths=[QFontMetricsF(f).horizontalAdvance(ch) for ch in '0123456789']
    check(str(weight)+' tabular digits at '+str(percent)+' percent',max(widths)-min(widths)<.01)
result={'scale':scale,'percent':percent,'physical_display_simulated':[1920,1080],'logical_window':[window.width(),window.height()],
    'physical_windows_verified':False,'responsive_layout_verified':False,'space_limited_reference_canvas':space_limited,
    'checks':checks,'passed':sum(x['passed'] for x in checks),'failed':sum(not x['passed'] for x in checks),'screens':records}
(out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:result[k] for k in ('percent','passed','failed','space_limited_reference_canvas')},ensure_ascii=False))
window.close();app.processEvents();raise SystemExit(1 if result['failed'] else 0)
