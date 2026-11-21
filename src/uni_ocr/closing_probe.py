"""Explicit synthetic-only source/EXE closing workflow. Never called in normal use."""
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
import hashlib,json,os,sys,time
_native_logs=[]


def seed(store):
    from PIL import Image
    from shipping_store import Shipment,Item
    from uni_data import proof_storage,proof_review,delivery_storage,jl_storage,jl_review
    from proof_files import ProofFile
    from jl_dispatch import Confirmation,seed as request
    image=Image.new('RGB',(24,24),'white');buf=BytesIO();image.save(buf,'PNG');raw=buf.getvalue()
    file=ProofFile('synthetic-slip.png','image/png',raw,hashlib.sha256(raw).hexdigest())
    def record(name,method='unknown',day='2026-11-10'):
        return store.save(Shipment(customer=name,shipping_company='jiwoo',dispatch_method=method,
            loading_date=day,loading_time='11:00',unloading_date=day,unloading_time='15:00',
            loading_place='충북 음성군 합성로 1',unloading_place='가상 하차지 A',
            vehicle='5톤 카고',special='합성 특이사항 <원문>',items=[Item('합성 종이컵','4','박스','합성 규격','합성 비고')]))
    a=record('합성 파레트 A');proof_storage.set_pallet(store,a,'yes',0)
    receipt=proof_storage.add(store,a,'statement',[file])[0]
    proof_review.confirm(store,a,receipt,expected=proof_review.key(store,a,'statement'),run='',revision=1,note='원본 직접 확인 · 합성')
    slip=proof_storage.add(store,a,'pallet_slip',[file])[0]
    run=proof_review.start(store,a,slip)
    words=[]
    for i,s in enumerate(('파레트 전표','파레트 종류: AJ','규격: 1100x1100','수량: 1O')):
        y=i*30;words.append({'text':s,'polygon':[[0,y],[300,y],[300,y+20],[0,y+20]],'line':i,'order':i,'confidence':.4 if i==3 else .99})
    proof_review.finish(store,a.id,slip,run,raw={'pages':[{'index':0,'width':400,'height':150,'words':words}],'engine':'synthetic-only','offline':True})
    proof_review.confirm(store,a,slip,expected=proof_review.key(store,a,'pallet_slip'),run=run,revision=1,note='원본 확인 · 숫자 확정값 저장 아님')
    for task in a.tasks:task.state='done'
    a=store.save(a);delivery_storage.set_completed(store,a,True,0)
    b=record('합성 전표 미첨부 B');proof_storage.set_pallet(store,b,'yes',0);delivery_storage.set_completed(store,b,True,0)
    c=record('합성 파레트 없음 C');proof_storage.set_pallet(store,c,'no',0)
    g=record('합성 고쏙 G','gosok','2026-11-12')
    for t in g.tasks:
        if t.title=='배차 접수':t.state='done'
    g=store.save(g);jl_storage.save_confirmation(store,g,Confirmation('합성 기사','5톤 카고','010-0000-0001','150000','선불',confirmed_at='2026-11-09T10:00:00'),0)
    missing=record('합성 고쏙 금액 미정','gosok','2026-11-13')
    j=record('합성 제이엘 J','jl','2026-11-15')
    draft=request(j);draft.reference_fare='120000';draft.body='합성 생성 초안 <원문>'
    j,_=jl_storage.save_draft(store,j,draft,0)
    manual=request(j);manual.reference_fare='130000';manual.body='합성 수기 요청문 · 참고 999,999원 <원문>'
    jl_review.save(store,j,manual,0,manual=True)
    for t in j.tasks:
        if t.title=='배차 접수':t.state='done'
    j=store.save(j);jl_storage.save_confirmation(store,j,Confirmation('합성 J기사','5톤 카고','010-0000-0002','180000','착불',confirmed_at='2026-11-14T10:00:00'),0)
    j.unloading_place='변경된 가상 하차지';j=store.save(j)
    return {'a':a,'b':b,'c':c,'g':g,'missing':missing,'j':j,'slip':slip,'run':run}


def run(app,output,mode,phase='create'):
    from PySide6.QtCore import QTimer,QDate
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from closing_data import opened
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif phase!='reopen' or not (root/'expected.json').is_file():raise ValueError('Closing reopen requires a completed synthetic create run')
    import faulthandler
    native=(root/(phase+'-native.log')).open('w',encoding='utf-8');_native_logs.append(native)
    # Keep raw exception codes/current-thread frames. Walking other live Python
    # frames during native RPC dispatch can itself fail in the diagnostic path;
    # collect those frames at ordinary Python checkpoints, as the journal probe
    # already does. No exception-code filter, timing delay or product change.
    faulthandler.enable(file=native,all_threads=False)
    def native_checkpoint(stage):
        native.write('\nQA all-thread checkpoint: '+stage+'\n');native.flush()
        faulthandler.dump_traceback(file=native,all_threads=True)
    native_checkpoint('before launch')
    faulthandler.dump_traceback_later(30,repeat=True,file=native)
    print('Closing QA: isolated synthetic workspace prepared',flush=True)
    report={'passed':False,'frozen':bool(getattr(sys,'frozen',False)),'mode':mode,'phase':phase,'scale':os.environ.get('QT_SCALE_FACTOR','1'),
            'business_database_used':False,'checks':[],'errors':[]}
    report['native_diagnostic_mode']='current exception thread plus all-thread Python checkpoints; no code filtering'
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('Closing QA outside synthetic folder')
    sys.addaudithook(audit)
    def check(ok,name):
        report['checks'].append({'name':name,'passed':bool(ok)})
        (root/(phase+'-progress.json')).write_text(json.dumps({'check':name,'passed':bool(ok)}),encoding='utf-8')
        if not ok:raise AssertionError(name)
    def wait(predicate):
        end=time.monotonic()+45
        while time.monotonic()<end:
            app.processEvents()
            if predicate():return
            # Keep the same 10ms cadence and deadline as the existing workspace
            # probe. Do not create a nested native QTest wait inside a modal
            # timer callback while a worker's QObject is being retired.
            time.sleep(.01)
        raise AssertionError('Closing read job timeout')
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class Startup:
        def read(self):return None
        def write(self,_):raise AssertionError('No startup writes in QA')
    saved={}
    def observe(c,_):
        def drive():
            w=c.shipping.workspace;dialog=None
            native_checkpoint('drive')
            try:
                wait(lambda:c.backups is None or (not c.backups.busy and not c.backups.start_timer.isActive()))
                if phase=='create':values=seed(c.store)
                else:
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'))
                    check(expected['mode']==mode,'fresh process uses the same explicit synthetic module')
                    values={k:c.store.get(value['id']) for k,value in expected['values'].items()}
                    check(all(asdict(values[k])==v for k,v in expected['values'].items()),'fresh process retains original records and task history')
                    check(hashlib.sha256(c.store.connection.serialize()).hexdigest()==expected['digest'],'fresh process preserves all DB bytes')
                saved['values']={k:asdict(v) for k,v in values.items() if k not in ('slip','run')}
                before=hashlib.sha256(c.store.connection.serialize()).hexdigest();saved['digest']=before
                w.day.setDate(QDate(2026,11,15))
                def visit():
                    nonlocal dialog
                    try:
                        dialog=w.closing_dialog;check(dialog is not None,'actual tools action opens closing dialog')
                        wait(lambda:not dialog.busy and dialog.snapshot is not None)
                        check(len(dialog.snapshot['rows'])==6,'all synthetic shipments appear once')
                        a=next(r for r in dialog.snapshot['rows'] if r['id']==values['a'].id)
                        check(a['complete'] and not a['proof_status']['warning'],'existing gray completion reused')
                        dialog.show_preview();wait(lambda:not dialog.busy)
                        check('1O' in dialog.preview.toPlainText() and 'OCR 후보' in dialog.preview.toPlainText(),'preview keeps literal uncertain pallet candidate')
                        check('수량 합계 미산출' in dialog.preview.toPlainText(),'pallet quantity not totaled')
                        check(not dialog.print_button.isEnabled() and not dialog.save_button.isEnabled(),'actual printing and file writes remain disconnected')
                        dialog.grab().save(str(root/(phase+'-pallet-preview.png')));dialog.show_list()
                        dialog.choose('gosok');wait(lambda:not dialog.busy)
                        check(len(dialog.snapshot['rows'])==2 and '150,000원' in dialog.sum_label.text(),'gosok confirmed-only sum with missing amount retained')
                        dialog.grab().save(str(root/(phase+'-gosok.png')))
                        dialog.choose('jl');wait(lambda:not dialog.busy)
                        check('180,000원' in dialog.sum_label.text(),'jl does not sum reference or handwritten body')
                        check('120000' in dialog.detail.toPlainText() and '130000' in dialog.detail.toPlainText(),'separate generated and manual reference amounts')
                        check('출고 조건 변경' in dialog.detail.toPlainText(),'changed conditions shown without overwriting confirmation')
                        from uni_ui.workspace import THEMES
                        for name in ('dark','light'):
                            if dialog.property('commonAuxDesign'):
                                c.host.theme_choice.setCurrentIndex(c.host.theme_choice.findData(name))
                                from uni_ui.design import COLORS
                                check(dialog.palette().color(dialog.backgroundRole()).name()==COLORS['canvas'].lower(),'common light under '+name+' host')
                            else:
                                theme=THEMES[name];dialog.setPalette(theme.palette());dialog.setStyleSheet(theme.dialog_style())
                            dialog.render();dialog.select_row();wait(lambda:not dialog.busy)
                            for size in ((1200,800),(640,480)):
                                dialog.resize(*size);app.processEvents()
                                check(dialog.rect().contains(dialog.close_button.mapTo(dialog,dialog.close_button.rect().bottomRight())),'footer fits '+name+' '+str(size))
                                check(dialog.grab().save(str(root/(phase+'-'+name+'-'+str(size[0])+'.png'))),'capture '+name+' '+str(size))
                        dialog.show_preview();wait(lambda:not dialog.busy)
                        check('회사 양식' in dialog.preview.toPlainText() and '미정' in dialog.preview.toPlainText(),'preview does not invent a company form')
                        dialog.start.setDate(QDate(2027,1,1));dialog.reload()
                        check('시작일' in dialog.status.text() and not dialog.preview_button.isEnabled(),'invalid range disables preview and preserves prior snapshot')
                        dialog.start.setDate(QDate(2026,11,1));dialog.reload();wait(lambda:not dialog.busy)
                        check(hashlib.sha256(c.store.connection.serialize()).hexdigest()==before,'closing inquiry/detail/preview never changes DB bytes')
                    except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
                    finally:
                        if dialog is not None:
                            wait(lambda:not dialog.busy);dialog.reject()
                QTimer.singleShot(30,visit);w.closing_action.trigger()
                check(w.closing_dialog is None,'owned closing dialog cleaned up')
            except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
            finally:
                native_checkpoint('before owned exit')
                from work_calendar.probe import finish_verification
                finish_verification(app,c,report)
        QTimer.singleShot(150,drive)
    try:
        code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'synthetic.sqlite3',
            journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',enable_tray=False,
            guard_factory=Guard,show_errors=False,observer=observe,startup_manager=WindowsStartup(backend=Startup()))
        check(code==0,'actual executable exits cleanly')
        with opened(root/'synthetic.sqlite3') as reader:
            check(hashlib.sha256(reader.connection.serialize()).hexdigest()==saved['digest'],'read-only reopen preserves whole DB')
            for key,value in saved['values'].items():check(asdict(reader.get(value['id']))==value,'reopen record '+key)
    except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
    report['passed']=not report['errors'] and bool(report['checks'])
    faulthandler.cancel_dump_traceback_later()
    if report['passed'] and phase=='create':(root/'expected.json').write_text(json.dumps({'mode':mode,**saved},ensure_ascii=False,indent=2),encoding='utf-8')
    (root/(phase+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'checks':len(report['checks']),'errors':report['errors']},ensure_ascii=True),flush=True)
    return 0 if report['passed'] else 1
