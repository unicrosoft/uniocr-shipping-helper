"""Opt-in synthetic visit OCR/UI/restart QA. Never opens the default business database."""
from qa_company import synthetic_company,selected_review
from dataclasses import asdict
import hashlib,json,subprocess,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import Qt,QDate,QTimer
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from request_verification import window_for,close
from information_verification import select
from request_review import RecognitionDialog,RequestReview
from request_document import SourceInput
from request_split import classify_many,registration_evidence
from shipping_store import Shipment
from shipping_ui import ShipmentEditor
from shipping_summary import missing_information


def dispatch(r):return next(t for t in r.tasks if t.title=='배차 접수')


def make_document(root):
    image=Image.new('RGB',(2200,1000),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',40)
    lines=['출고요청서','요청일: 2026-11-06','거래처: 가상 방문상사','품목: 합성 컵 수량: 144 단위: 박스',
           '특이사항: 가상창고에서 2026-11-10(화) 오후 1시~2시 사이 방문출고 입니다.']
    for i,line in enumerate(lines):draw.text((50,40+i*150),line,font=font,fill='black')
    path=root/'synthetic-visit.png';image.save(path);return path


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);win=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[]}
    def check(condition,text):
        if not condition:raise AssertionError(text)
        report['checks'].append(text)
    try:
        win=window_for(root);win.show();path=make_document(root);original=path.read_bytes()
        recognition=RecognitionDialog((SourceInput(path=str(path)),),win)
        check(bool(recognition.exec()),'real local OCR worker completes synthetic request')
        p=recognition.packet;drafts=classify_many(p);check(len(drafts)==1,'one request becomes one shipment')
        d=drafts[0];r=d.record
        check((r.shipment_type,r.visit_date,r.visit_start,r.visit_end,r.visit_place)==('visit','2026-11-10','13:00','14:00','가상창고'),'OCR visit type date range and place connected without invented values')
        check(r.loading_date==r.unloading_date=='' and r.transport=='unknown','visit does not overwrite general schedules or transport')
        r=win.store.register_request(synthetic_company(r),registration_evidence(p,d),automatic=True)
        check(dispatch(r).state=='na' and len(r.tasks)==5,'registration applies NA to dispatch without adding tasks')
        w=win.workspace;w.day.setDate(QDate(2026,11,10));w.refresh();select(w,r.id)
        for size in ((1120,820),(720,500),(640,480)):
            win.resize(*size);QTest.qWait(25)
            check(w.daily_list.count()==1 and not missing_information(w.rows[0]),f'{size}: one visit in calendar without irrelevant missing schedule warnings')
            check(w.detail.basic_values['방문 장소'].text()=='가상창고',f'{size}: visit schedule and place in primary information')
            check(not w.detail.task_toggles[dispatch(r).id].isEnabled() and '0/4' in w.detail.task_progress.text(),f'{size}: dispatch NA excluded from completion denominator and quick toggles')
            check(w.detail.horizontalScrollBar().maximum()==0,f'{size}: no horizontal clipping')
            if size==(1120,820):win.grab().save(str(root/'visit-ui.png'))
        review=selected_review(RequestReview(win.store,p,win,record=r,archive=win.store.request_evidence(r.id)));review.show();QTest.qWait(20)
        check(review.shipment_type.currentData()=='visit' and review.visit_date.value()=='2026-11-10','review reopens archived automatic visit fields')
        review.apply_value('visit_place','가상 수정 창고');review.apply_value('visit_end','오후 3시');review.save()
        r=win.store.get(r.id);check(r.visit_place=='가상 수정 창고' and r.visit_end=='15:00','review edits save without changing source')
        check(win.store.request_evidence(r.id)['packet']==p and path.read_bytes()==original,'document bytes original OCR and registration archive remain unchanged')
        review.deleteLater();w.refresh();select(w,r.id)
        trial=selected_review(RequestReview(win.store,p,win));trial.show();app.processEvents()
        trial.shipment_type.setCurrentIndex(trial.shipment_type.findData('general'));trial.fill_empty_fields()
        check(trial.value().shipment_type=='general','refill preserves a manually chosen general type in a new review')
        trial.done(0);trial.deleteLater()
        task=r.tasks[0];w.detail.show_section('tasks');w.detail.ensureWidgetVisible(w.detail.task_toggles[task.id]);app.processEvents()
        QTest.mouseClick(w.detail.task_toggles[task.id],Qt.MouseButton.LeftButton);app.processEvents()
        check(win.store.get(r.id).tasks[0].state=='done','ordinary checklist row still saves immediately')
        general=win.store.save(synthetic_company(Shipment(customer='합성 일반 출고',transport='hired',loading_date='2026-11-11',loading_time='09:00')))
        dispatch(general).state='done';general=win.store.save(synthetic_company(general));timestamp=dispatch(general).completed_at
        plan=win.store.save_dispatch_plan(general.id,'2026-11-09','16:00',shipment_version=general.version)
        editor=selected_review(ShipmentEditor(win.store,general,win));editor.show();editor.shipment_type.setCurrentIndex(editor.shipment_type.findData('visit'))
        def choose(approve):
            box=QApplication.activeModalWidget()
            if isinstance(box,QMessageBox):next(b for b in box.buttons() if ('방문출고로 변경' in b.text())==approve).click()
        QTimer.singleShot(50,lambda:choose(False));editor.save()
        check(win.store.get(general.id)==general,'cancel of processed dispatch conversion preserves all fields')
        abandoned=[]
        def abandon():
            def discard():
                # Hold the Python wrapper until the native button finishes its click.
                box=QApplication.activeModalWidget()
                choice=box.button(QMessageBox.StandardButton.Discard)
                choice.click()
            QTimer.singleShot(30,discard)
            editor.reject()
            boxes=[b for b in editor.findChildren(QMessageBox) if b.objectName()=='visitTypeConfirmation' and b.isVisible()]
            abandoned.append(not boxes)
            for box in boxes:box.reject()
        QTimer.singleShot(30,abandon);editor.save()
        check(abandoned==[True] and win.store.get(general.id)==general,'abandoning editor while confirmation is open closes child and preserves data')
        editor.deleteLater();editor=selected_review(ShipmentEditor(win.store,general,win));editor.show();editor.shipment_type.setCurrentIndex(editor.shipment_type.findData('visit'))
        QTimer.singleShot(50,lambda:choose(True));editor.save();converted=win.store.get(general.id)
        check(dispatch(converted).state=='na' and win.store.dispatch_plan(general.id)==plan,'approved conversion preserves manual plan and applies NA')
        converted.shipment_type='general';restored=win.store.save(synthetic_company(converted))
        check(dispatch(restored).completed_at==timestamp and restored.transport=='hired','return to general restores exact dispatch completion timestamp and own hired setting')
        editor.deleteLater()
        expected={row['id']:asdict(win.store.get(row['id'])) for row in win.store.list()}
        (root/'visit-reopen-config.json').write_text(json.dumps({'synthetic_only':True,'records':expected,'selected':r.id},ensure_ascii=False),encoding='utf-8')
        report['screen_ratio']=win.devicePixelRatioF();close(app,win);win=None
        command=[sys.executable]+([] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))])+['--verify-visit-reopen',str(root)]
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        result=json.loads((root/'visit-reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and result['passed'],'separate process restores visit fields original archive and checklist')
        report['reopen']=result;report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if win is not None:close(app,win)
        (root/'visit-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);data=json.loads((root/'visit-reopen-config.json').read_text(encoding='utf-8'))
    if not data.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);win=None;result={'passed':False,'checks':[]}
    try:
        win=window_for(root);win.show();app.processEvents()
        assert {row['id']:asdict(win.store.get(row['id'])) for row in win.store.list()}==data['records']
        result['checks'].append('all persisted visit and general records exact after process restart')
        r=win.store.get(data['selected']);assert dispatch(r).state=='na' and r.visit_place=='가상 수정 창고'
        assert win.store.request_evidence(r.id)['packet'].sources[0].data==(root/'synthetic-visit.png').read_bytes()
        win.workspace.day.setDate(QDate(2026,11,10));win.workspace.refresh();select(win.workspace,r.id)
        assert not missing_information(next(row for row in win.workspace.rows if row['id']==r.id))
        result['checks'].append('visit date selection original bytes and NA state reconnect after restart');result['passed']=True
    except Exception as exc:result['error']=type(exc).__name__+': '+str(exc)
    finally:
        if win is not None:close(app,win)
        (root/'visit-reopen-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
