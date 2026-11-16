"""Opt-in isolated request-item regression in source or packaged modules."""
from dataclasses import asdict
from pathlib import Path
import hashlib,json,os,sys
from uuid import uuid4
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog


def synthetic_packet(ocr=None):
    from core import Word
    from request_document import PageEvidence,SourceEvidence,RequestPacket,png_bytes
    table=ocr is not None
    rows=[('출고요청서',50,40),('거래처: 합성 연결 시험',50,110),('요청일: 2034-06-21',50,180),('상차일: 2034-06-21',50,250)]
    if table:
        rows += [('품명',50,350),('수량(박스)',650,350),('비고',1150,350),
                 ('합성컵 가',50,430),('12',650,430),('포장 유지',1150,430),
                 ('합성컵 나',50,490),('144',650,490),('적재 주의',1150,490)]
    else:
        rows += [('품목:합성컵가수량:8단위:박스',50,350),('품목:합성컵나수량:40단위:박스',50,430),
                 ('품목:합성컵다수량:12 단위:박스',50,510)]
    image=Image.new('RGB',(1600,1200),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',30);words=[]
    for line,(text,x,y) in enumerate(rows):
        for order,token in enumerate(text.split()):
            width=draw.textlength(token,font=font);draw.text((x,y),token,font=font,fill='black')
            words.append(Word(token,((x,y),(x+width,y),(x+width,y+38),(x,y+38)),line,order,.98));x+=width+12
    if table:words=ocr.recognize(image)
    raw=png_bytes(image);page=PageEvidence(0,image.width,image.height,0,raw,tuple(words),tuple(words))
    source=SourceEvidence(uuid4().hex,'synthetic-items.png','image/png',raw,hashlib.sha256(raw).hexdigest(),(page,))
    return RequestPacket((source,),{'offline':True,'year_reference_date':'2034-06-21','engine':'actual mobile OCR' if table else 'explicit joined-word fixture'})


def run(app,output,mode):
    from core import LocalOCR
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from request_review import RequestReview
    from shipping_store import ShippingStore
    root=Path(output).resolve();root.mkdir(parents=True,exist_ok=False)
    checks=[];errors=[];saved_cases=[];dialogs=[]
    def check(ok,name):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def item_keys(items):
        # Same comparison convention as the frozen OCR benchmark; stored text stays literal.
        return [(''.join(i.name.split()),i.quantity,i.unit) for i in items]
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('Only synthetic QA databases may be opened')
    sys.addaudithook(audit)
    class Guard:
        accepting=True
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):self.accepting=False
        def close(self):pass
    class MemoryRun:
        value=None
        def read(self):return self.value
        def write(self,value):self.value=value
    def observe(composition,guard):
        def drive():
            try:
                owner=composition.shipping;store=composition.store;composition.reveal_shipping()
                engine=LocalOCR()
                scenarios=[('joined',synthetic_packet(),[('합성컵가','8','박스'),('합성컵나','40','박스'),('합성컵다','12','박스')]),
                           ('table',synthetic_packet(engine),[('합성컵가','12','박스'),('합성컵나','144','박스')])]
                for name,packet,expected in scenarios:
                    d=RequestReview(store,packet,owner);dialogs.append(d);d.show();app.processEvents()
                    check(d.isVisible(),'review visible: '+name)
                    check(item_keys(d.value().items)==expected,'proposed item rows match, ignoring name whitespace only: '+name)
                    before=store.connection.total_changes;d.tabs.setCurrentIndex(1);app.processEvents()
                    check(store.connection.total_changes==before and d.packet==packet,'view leaves database and OCR unchanged: '+name)
                    check(d.grab().save(str(root/(name+'-review.png'))),'review screenshot saved: '+name)
                    d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'))
                    d.save_button.click();app.processEvents();saved=d.saved
                    check(saved is not None and item_keys(saved.items)==expected,'explicit Save persists items: '+name)
                    archive=store.request_evidence(saved.id)
                    check(archive['packet']==packet,'stored original bytes words geometry confidence unchanged: '+name)
                    check(not saved.unloading_date and not saved.loading_time,'unknown schedule fields stay unspecified: '+name)
                    check(all(t.state=='pending' for t in saved.tasks),'classification does not complete checklist: '+name)
                    saved_cases.append(dict(id=saved.id,expected=expected,record=asdict(saved)))
                    d.done(QDialog.DialogCode.Rejected);d.deleteLater();dialogs.remove(d);app.processEvents()
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
            finally:
                for d in dialogs:d.done(QDialog.DialogCode.Rejected);d.deleteLater()
                composition.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'synthetic.sqlite3',
        journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='RequestItemsQA-'+uuid4().hex,
        startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    store=ShippingStore(root/'synthetic.sqlite3')
    try:
        for item in saved_cases:
            check(asdict(store.get(item['id']))==item['record'] and store.has_request(item['id']),'database reopen preserves full record and archive: '+item['id'])
        check(len(saved_cases)==2,'both independent request forms saved')
    except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    finally:store.close()
    result=dict(passed=code==0 and not errors,checks=checks,errors=errors,mode=mode,qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),
                frozen=bool(getattr(sys,'frozen',False)),business_database_used=False,offline=True,synthetic_only=True)
    (root/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
