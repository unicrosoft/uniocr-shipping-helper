"""Opt-in synthetic row intake, review and restart QA, for source and frozen EXE."""
from qa_company import synthetic_company
from dataclasses import asdict
import json,sys,subprocess
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtWidgets import QApplication,QFileDialog
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from request_verification import window_for,close,wait
from menu_verification import click_review
from dictionary_verification import drive


def make_document(path,quantities=('21','21','18','12')):
    image=Image.new('RGB',(1850,1000),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',38)
    draw.text((60,40),'2030-06-01',font=font,fill='black')
    xs=(60,600,850,1220,1800);centres=[(a+b)//2 for a,b in zip(xs,xs[1:])]
    for x,title in zip(centres,('품명','수량(BOX)','출고일','기타')):
        draw.text((x,190),title,font=font,fill='black',anchor='mm')
    for x in xs:draw.line((x,150,x,800),fill='black',width=3)
    for y in (150,230,710,800):draw.line((60,y,1800,y),fill='black',width=3)
    for y in (350,470,590):draw.line((600,y,1800,y),fill='black',width=3)
    draw.text((centres[0],475),'가상컵',font=font,fill='black',anchor='mm')
    for j,(q,date) in enumerate(zip(quantities,('6/3(월)오후','6/4(화)오후','6/5(수)오후','6/5(수)오후'))):
        y=290+j*120
        draw.text((centres[1],y),q,font=font,fill='black',anchor='mm')
        draw.text((centres[2],y),date,font=font,fill='black',anchor='mm')
        draw.text((1270,y-35),f'가상{j+1}시',font=font,fill='black')
        draw.text((1270,y+10),'가상기사님',font=font,fill='black')
    draw.text((centres[2],755),'계',font=font,fill='black',anchor='mm')
    draw.text((centres[1],755),str(sum(map(int,quantities))),font=font,fill='black',anchor='mm')
    image.save(path)


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);report={'passed':False,'synthetic_only':True,'checks':[]};window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        path=root/'synthetic-dispatch.png';make_document(path)
        window=window_for(root);window.show();app.processEvents();w=window.workspace
        original=QFileDialog.getOpenFileNames
        try:
            QFileDialog.getOpenFileNames=lambda *a:([str(path)],'')
            QTest.mouseClick(w.request_button,Qt.MouseButton.LeftButton)
        finally:QFileDialog.getOpenFileNames=original
        check(window.request_dialog is None and len(w.rows)==4,'native primary registration performs real local OCR and automatically creates four cases')
        records=sorted((window.store.get(row['id']) for row in w.rows),key=lambda r:window.store.request_evidence(r.id)['classification']['row_scope']['row'])
        check([r.items[0].quantity for r in records]==['21','21','18','12'],'rows preserve quantities and exclude the total')
        check([r.loading_date for r in records]==['2030-06-03','2030-06-04','2030-06-05','2030-06-05'],'explicit source year and row dates fill loading dates')
        check(all(not r.loading_time for r in records),'afternoon does not invent an exact clock')
        check(len({t.id for r in records for t in r.tasks})==20,'each case has an independent five-task checklist')
        check(all(window.store.intake(r.id)['state']=='unreviewed' for r in records),'all rows begin unreviewed')
        archives=[window.store.request_evidence(r.id) for r in records]
        check(all(a['packet'].sources[0].data==path.read_bytes() for a in archives),'every case can open the complete original bytes')
        check(len({a['packet'].sources[0].id for a in archives})==4,'archive identities do not collide')
        check(all(a['packet'].sources[0].pages[0].words==archives[0]['packet'].sources[0].pages[0].words for a in archives),'all original OCR words remain identical')
        check(all('표 ' in w.daily_list.item(i).toolTip() for i in range(4)),'daily list identifies each table row')
        window.grab().save(str(root/'four-cases.png'))
        target=window.store.get(records[2].id);target.items=[];target=window.store.save(synthetic_company(target))
        window.reveal_intake(target);app.processEvents();archive=window.store.request_evidence(target.id)
        def review(dialog):
            check('3/4행' in dialog.intro.text(),'review identifies the selected row')
            dialog.fill_empty_fields();check([i.quantity for i in dialog.value().items]==['18'],'autofill only restores this row')
            dialog.evidence.view.select(archive['classification']['row_scope']['quantity_words'])
            dialog.evidence.copy_selection();expected=' '.join(archive['packet'].sources[0].pages[0].words[i].text for i in archive['classification']['row_scope']['quantity_words'])
            wait(app,lambda:app.clipboard().text()==expected)
            check(True,'original OCR selection copy is unchanged')
            dialog.grab().save(str(root/'row-review.png'));dialog.save_button.click()
            check(dialog.saved is not None,'row review saves through the existing form')
        drive(app,lambda:click_review(app,w),lambda:window.request_dialog,review)
        check(window.store.intake(target.id)['state']=='reviewed','review status is per shipment')
        check(window.store.request_evidence(target.id)==archive,'review never overwrites original archive or initial classification')
        window.reveal_intake(window.store.get(records[0].id));app.processEvents()
        first=w.current;QTest.mouseClick(w.detail.task_toggles[first.tasks[0].id],Qt.MouseButton.LeftButton)
        check(window.store.get(first.id).tasks[0].state=='done','native checklist click immediately persists')
        check(all(t.state=='pending' for t in window.store.get(records[1].id).tasks),'sibling checklist stays pending')
        backup=root/'backup.sqlite3';window.store.backup(backup)
        r=window.store.get(first.id);r.memo='합성 임시 수정';window.store.save(synthetic_company(r))
        window.store.restore(backup);w.refresh()
        check(window.store.get(first.id).memo=='','backup restore includes the whole batch')
        check(len(window.store.list())==4,'restore keeps shipment-based counts')
        config={'synthetic_only':True,'records':{row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()},
                'archives':{r.id:window.store.request_evidence(r.id)['classification'] for r in records}}
        (root/'reopen-config.json').write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        report['screen_ratio']=app.primaryScreen().devicePixelRatio();close(app,window);window=None
        command=([sys.executable,'--verify-rows-reopen',str(root)] if getattr(sys,'frozen',False) else
                 [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-rows-reopen',str(root)])
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'fresh process restores the four cases and scoped originals')
        report['reopen']=reopened;report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear();(root/'rows-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if not config.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents()
        check({r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}==config['records'],'all fields and independent task states survive restart')
        check(all(window.store.request_evidence(i)['classification']==v for i,v in config['archives'].items()),'row scope and initial extraction survive restart')
        check(len(window.store.list())==4,'restart counts four shipments')
        check(window.worker.ocr is None,'restart does not rerun OCR')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
