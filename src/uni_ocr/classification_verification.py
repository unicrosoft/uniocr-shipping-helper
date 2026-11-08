"""Synthetic table OCR -> auto-filled fields, manual fallback, and versioned QA."""
from qa_company import synthetic_company
from dataclasses import asdict,replace
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtWidgets import QApplication,QMenu,QMessageBox
from PySide6.QtCore import QTimer,Qt,QRect,QPoint
from PySide6.QtTest import QTest
from request_document import SourceInput
from menu_verification import click_review
from request_verification import window_for,wait,close,drive
from request_storage import RegistrationEvidence
from shipping_store import Shipment
from product_version import VERSION,DISPLAY_NAME


def make_form(root):
    image=Image.new('RGB',(1800,1150),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',38)
    rows=[('거 래 처 명','가상상사','수 신 인','가상담당자'),
          ('상 차 일','2026-11-02','하 차 일','2026-11-03'),
          ('도착 요청시간','오전 중','운송 구분','용차'),
          ('상차지','합성 상차장','하차지','합성 하차장'),
          ('특이사항','파손 주의','','')]
    draw.text((60,40),'합성 출고 요청서',font=font,fill='black')
    for row,values in enumerate(rows):
        top=150+row*175
        draw.line((40,top-20,1760,top-20),fill='#999999',width=2)
        for x,text in zip((60,420,970,1290),values):
            if text:draw.text((x,top),text,font=font,fill='black')
    path=root/'synthetic-table.png';image.save(path)
    return path


def make_column_form(root):
    image=Image.new('RGB',(1800,1300),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',38)
    blocks=[('출고요청',650,30),('수신: 가상담당',70,130),('2030-06-01',1320,130),
        ('상호',100,260),('품목/제품/규격',450,260),('수량',1080,260),('내용',1450,260),
        ('합성컵',450,370),('3',1080,370),('박스',1190,370),
        ('가상테스트회사',50,440),('합성뚜껑',450,500),('5박스',1080,500),
        ('1. 배송일: 6/4 화요일 11시 도착',450,720),
        ('2. 차량: 1톤 수작업',450,820),('3. 배송지: 합성시 가상로 99',450,920),
        ('* 출발시 전화 요청',450,1020)]
    for content,x,y in blocks:draw.text((x,y),content,font=font,fill='black')
    path=root/'synthetic-columns.png';image.save(path);return path


def context_move(app,workspace,approve):
    errors=[];listing=workspace.daily_list;app.processEvents()
    def answer():
        try:
            dialog=app.activeModalWidget()
            assert isinstance(dialog,QMessageBox) and '복원' in dialog.text()
            assert dialog.textFormat()==Qt.TextFormat.PlainText
            dialog.button(QMessageBox.StandardButton.Yes if approve else QMessageBox.StandardButton.No).click()
        except Exception as exc:
            errors.append(exc)
            if app.activeModalWidget():app.activeModalWidget().reject()
    def choose():
        menu=next((m for m in listing.findChildren(QMenu) if m.isVisible()),None)
        try:
            assert menu is not None and '휴지통' in menu.actions()[0].text()
            QTimer.singleShot(20,answer);menu.actions()[0].trigger()
        except Exception as exc:errors.append(exc)
        finally:
            if menu:menu.close()
    QTimer.singleShot(20,choose)
    listing.customContextMenuRequested.emit(listing.visualItemRect(listing.currentItem()).center())
    if errors:raise errors[0]


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[],'synthetic_only':True}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        path=make_form(root);original=path.read_bytes();window=window_for(root);window.show()
        check(DISPLAY_NAME in window.windowTitle(),'visible product version')
        window.import_requests((SourceInput(path=str(path)),));w=window.workspace;record=w.current
        check(record is not None and window.request_dialog is None,'table OCR auto registers without mandatory pre-review')
        check(record.customer=='가상상사' and record.recipient=='가상담당자','table customer and recipient auto fill')
        check(record.loading_date=='2026-11-02' and record.unloading_date=='2026-11-03','table loading unloading dates auto fill')
        check(record.arrival_request=='오전 중' and record.transport=='hired','table arrival request and transport auto fill')
        check(record.loading_place=='합성 상차장' and record.unloading_place=='합성 하차장','table places auto fill')
        check(record.special=='파손 주의','table special instructions auto fill')
        archive=window.store.request_evidence(record.id);source=archive['packet']
        check(source.sources[0].data==original and path.read_bytes()==original,'original bytes remain unchanged')
        check(all(c['words'] for items in archive['classification']['candidates'].values() for c in items),'all candidates preserve original source indices')
        QTest.qWait(60);window.grab().save(str(root/'daily.png'))
        def review(dialog):
            check(dialog.inputs['customer'].text()==record.customer and dialog.inputs['recipient'].text()==record.recipient,'right fields populated on review open')
            check(dialog.loading.value()==record.loading_date and dialog.unloading.value()==record.unloading_date,'right date controls populated on review open')
            dialog.evidence.view.select([0]);text=dialog.evidence.view.selected_text()
            dialog.target.setCurrentIndex(dialog.target.findData('recipient'));dialog.assign_button.click()
            check(dialog.inputs['recipient'].text()==text,'manual source selection remains available as fallback')
            dialog.inputs['recipient'].setText(record.recipient)
            dialog.grab().save(str(root/'review.png'));dialog.save()
            check(dialog.saved is not None,'review save succeeds')
        drive(app,window,lambda:click_review(app,w),'review',review)
        check(window.store.request_evidence(record.id)==archive,'manual fallback and review never overwrite original extraction')
        # Reproduce a record registered by an older classifier, then fill only empty current fields.
        old=Shipment(customer='수동 보호 거래처')
        evidence={'candidates':{},'warnings':[],'dictionary':[],'proposed':asdict(Shipment())}
        second_source=replace(source,sources=tuple(replace(item,id=uuid4().hex) for item in source.sources))
        old=window.store.register_request(synthetic_company(old),RegistrationEvidence(second_source,evidence),automatic=True)
        old_archive=window.store.request_evidence(old.id);window.reveal_intake(old)
        def refill(dialog):
            dialog.inputs['recipient'].setText('수동 보호 수신인');dialog.autofill_button.click()
            check(dialog.inputs['customer'].text()==old.customer and dialog.inputs['recipient'].text()=='수동 보호 수신인','refill preserves nonempty user fields')
            check(dialog.loading.value()==record.loading_date and dialog.special.toPlainText()==record.special,'refill populates old empty date and notes')
            check(window.store.get(old.id).loading_date=='','refill preview does not write before save')
            dialog.save();check(dialog.saved is not None,'refill saved explicitly')
        drive(app,window,lambda:click_review(app,w),'review',refill)
        check(window.store.request_evidence(old.id)==old_archive,'old first OCR and failed extraction snapshot preserved')
        columns=make_column_form(root);column_bytes=columns.read_bytes()
        window.import_requests((SourceInput(path=str(columns)),));table=w.current
        check(table is not None and table.id!=old.id,'column form auto registers on daily screen')
        check(table.customer=='가상테스트회사' and table.recipient=='가상담당','column captions fill customer and recipient')
        check([(i.name,i.quantity,i.unit) for i in table.items]==[('합성컵','3','박스'),('합성뚜껑','5','박스')],
              'column rows pair products and quantities without headers')
        check(table.arrival_request=='11시 도착' and table.unloading_place=='합성시 가상로 99','delivery context fills literal arrival and destination')
        check(not table.loading_date and table.unloading_date=='2030-06-04' and table.transport=='unknown','same document explicit year fills only the known delivery date')
        check('1톤 수작업' in table.special and '출발시 전화' in table.special,'multiline footer instructions retained')
        check(window.store.request_evidence(table.id)['packet'].sources[0].data==column_bytes and columns.read_bytes()==column_bytes,'column source bytes preserved')
        def table_review(dialog):
            check(dialog.inputs['customer'].text()==table.customer and dialog.special.toPlainText()==table.special,'column review fields populated from automatic registration')
            check('자동 입력' in dialog.review_labels['unloading_date'].text() and '확인' in dialog.review_summary.text(),'automatic and required review states are visible')
            check(dialog.loading.day.isHidden() and dialog.loading.time.isHidden(),'unknown date and clock do not display confirmed defaults')
            dialog.grab().save(str(root/'column-review.png'))
            dialog.reject()
        drive(app,window,lambda:click_review(app,w),'review',table_review)
        from shipping_summary import next_work,work_signals
        row=next(r for r in w.rows if r['id']==table.id)
        check(table.tasks[0].title in next_work(row) and '배차 확인 필요' in work_signals(row),'daily cards expose actual pending work and independent attention flags')
        app.processEvents()
        check(w.detail.task_page.isVisible() and not w.detail.dispatch_edit.isVisible(),'checklist precedes folded secondary dispatch controls')
        table_archive=window.store.request_evidence(table.id);pending=window.store.pending_intake_count()
        context_move(app,w,False)
        check(any(r['id']==table.id for r in w.rows) and not window.store.trash_entries(),'context cancellation preserves the case')
        context_move(app,w,True)
        check(all(r['id']!=table.id for r in w.rows) and window.store.pending_intake_count()==pending-1,'trash hides the case from list and unreviewed counts')
        check(window.store.request_evidence(table.id)==table_archive and window.store.get(table.id).tasks==table.tasks,'trash preserves original evidence and checklist')
        errors=[]
        def restore_trash():
            dialog=w.trash_dialog
            try:
                assert dialog is not None and dialog.list.count()==1
                dialog.list.setCurrentRow(0);dialog.restore_button.click()
            except Exception as exc:errors.append(exc)
            finally:
                if dialog:dialog.accept()
        from menu_verification import choose_action
        QTimer.singleShot(50,restore_trash);choose_action(app,w.tools_button,w.trash_action)
        if errors:raise errors[0]
        w.selected_id=table.id;w.refresh();app.processEvents()
        check(any(r['id']==table.id for r in w.rows) and not window.store.trash_entries(),'trash dialog restores the case to daily work')
        check(window.store.request_evidence(table.id)==table_archive and window.store.get(table.id).unloading_date=='2030-06-04','restoration preserves source and resolved date')
        window.grab().save(str(root/'workflow-daily.png'))
        window.resize(640,480);QTest.qWait(60)
        check(window.width()==640 and window.height()==480,'versioned navigation fits narrow window')
        check(w.detail.basic_info.isVisible() and w.detail.special_text.isVisible(),
              'shipping information and original instructions precede the checklist without folding')
        w.detail.show_section('tasks');app.processEvents()
        first=next(iter(w.detail.task_toggles.values()))
        check(w.detail.viewport().rect().contains(QRect(first.mapTo(w.detail.viewport(),QPoint()),first.size())),
              'first checklist control is reachable by scrolling in a narrow viewport')
        window.grab().save(str(root/'narrow.png'))
        from readability_verification import exercise as check_readability
        report['readability']=check_readability(window,app,root/'readability')
        check(report['readability']['passed'],'1/10/20 synthetic cases fit three sizes without record changes')
        config={'synthetic_only':True,'records':{row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()}}
        (root/'reopen-config.json').write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        close(app,window);window=None
        command=([sys.executable,'--verify-classification-reopen',str(root)] if getattr(sys,'frozen',False) else
            [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-classification-reopen',str(root)])
        result=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(result.returncode==0 and reopened['passed'],'fresh process preserves filled fields and version')
        report.update(passed=True,reopen=reopened,screen_ratio=app.primaryScreen().devicePixelRatio(),product_version=VERSION)
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'classification-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve();config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show()
        check(DISPLAY_NAME in window.windowTitle(),'restart shows version')
        check(window.pages.currentIndex()==0,'restart opens daily main')
        check({row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()}==config['records'],'restart keeps filled and manual fields')
        check(window.worker.ocr is None,'restart does not rerun OCR')
        check(not window.store.trash_entries(),'restart preserves restored trash state')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
