"""Opt-in native balanced review QA using real offline OCR and an isolated DB."""
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4
import hashlib,json,os,sys,time
from PySide6.QtCore import QTimer,Qt,QRect,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog,QMessageBox


def packet_digest(packet):
    return hashlib.sha256(json.dumps(asdict(packet),sort_keys=True,default=lambda b:b.hex(),ensure_ascii=False).encode()).hexdigest()


def run(app,output,mode,phase='create'):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from request_review import RequestReview,RecognitionDialog
    from request_document import SourceInput
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    else:
        if not (root/'expected.json').is_file():raise ValueError('Missing synthetic QA marker')
    checks=[];errors=[];dialogs=[];observations={}
    def check(ok,name):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def settle():
        end=time.monotonic()+.10
        while time.monotonic()<end:app.processEvents();time.sleep(.005)
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('QA database outside isolated folder')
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
                wait_startup_backup(app,composition)
                store=composition.store;owner=composition.shipping
                check(store.connection.execute('PRAGMA user_version').fetchone()[0]==11,'shipping DB remains format 11')
                composition.reveal_shipping();settle()
                if phase=='reopen':
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'))
                    check(expected['synthetic_only'] is True,'synthetic QA marker verified')
                    record=store.get(expected['record']['id']);archive=store.request_evidence(record.id)
                    check(asdict(record)==expected['record'],'fresh process restores all saved fields items tasks and timestamps')
                    check(packet_digest(archive['packet'])==expected['packet_digest'],'fresh process preserves original bytes OCR words coordinates and confidence')
                    check(archive['packet'].sources[0].data==(root/'synthetic-request.png').read_bytes(),'original file accessible after restart')
                    d=RequestReview(store,archive['packet'],owner,record=record,archive=archive);dialogs.append(d);d.show();settle()
                    check(asdict(d.value())==asdict(record),'reopened review restores saved user input')
                    check(d.review_date_provenance==archive['classification']['date_provenance'],'date provenance restored without new interpretation')
                    check(d.grab().save(str(root/'reopened-review.png')),'reopened EXE review screenshot captured')
                    return
                from PIL import Image,ImageDraw,ImageFont
                lines=['출고요청서','거래처: 합성 검수 거래처','수신인: 합성 수신인','상차일: 2034-06-21 11:00',
                    '상차지: 충북 음성군 합성로 1','하차일: 2034-06-22','하차지: 서울 합성로 2','도착요청시간: 오전 중',
                    '품목: 합성컵가 수량: 12 단위: 박스','품목: 합성컵나 수량: 7 단위: 박스','특이사항: 원문 그대로 보관']
                image=Image.new('RGB',(1800,1400),'white');draw=ImageDraw.Draw(image)
                font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',38)
                for i,text in enumerate(lines):draw.text((60,45+i*110),text,fill='black',font=font)
                path=root/'synthetic-request.png';image.save(path)
                recognition=RecognitionDialog((SourceInput(path=str(path)),),owner);dialogs.append(recognition)
                check(bool(recognition.exec()) and recognition.packet is not None,'real existing mobile OCR worker reads synthetic request offline')
                packet=recognition.packet;dialogs.remove(recognition);recognition.deleteLater();settle()
                d=RequestReview(store,packet,owner);dialogs.append(d);d.show();settle()
                check([(''.join(i.name.split()),i.quantity,i.unit) for i in d.value().items]==[('합성컵가','12','박스'),('합성컵나','7','박스')],
                      'actual OCR item quantity unit linkage correct without manual correction')
                check(d.loading.value()=='2034-06-21' and d.loading.time_value()=='11:00' and d.unloading.value()=='2034-06-22',
                      'actual OCR explicit dates and loading time linked without manual correction')
                initial=asdict(d.value());changes=store.connection.total_changes
                area=d.screen().availableGeometry();d.resize(min(1000,area.width()-24),min(680,area.height()-48));settle()
                for theme in (('dark','light') if mode=='menu' else ('light',)):
                    if mode=='menu':composition.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1);settle()
                    d.tabs.setCurrentIndex(1);settle()
                    check(area.contains(d.frameGeometry()),theme+': review frame fits available desktop')
                    height=d.evidence.view.viewport().height();observations[theme+'_source_height']=height
                    check(height>=200,theme+': source viewport at least 200 logical px')
                    check(d.rect().contains(QRect(d.save_button.mapTo(d,QPoint()),d.save_button.size())),theme+': save button remains inside review')
                    check(d.editor_layout.scroll.horizontalScrollBar().maximum()==0,theme+': input form has no horizontal clipping')
                    check(d.grab().save(str(root/(theme+'-balanced.png'))),theme+': balanced screenshot captured')
                    d.review_workspace.focus_button.click();settle()
                    check(d.review_workspace.source_only and d.evidence.isVisible(),theme+': larger source mode works')
                    check(d.grab().save(str(root/(theme+'-source-focus.png'))),theme+': larger source screenshot captured')
                    d.review_workspace.focus_button.click();settle()
                    compact=(min(936,area.width()-24),min(468,area.height()-48))
                    d.resize(*compact);d.move(area.topLeft()+QPoint(12,12));settle()
                    check((d.width(),d.height())==compact,theme+': compact native window keeps requested size')
                    for index in range(d.tabs.count()):
                        d.tabs.setCurrentIndex(index);settle()
                        check((d.width(),d.height())==compact,theme+': section '+str(index)+' never enlarges compact window')
                        check(d.rect().contains(QRect(d.save_button.mapTo(d,QPoint()),d.save_button.size())) and d.save_button.height()>=48,
                              theme+': section '+str(index)+' keeps full fixed Save accessible')
                    panel=d.calculation_panel
                    d.tabs.setCurrentIndex(1);settle()
                    check(panel.compact_scroll is not None and panel.compact_scroll.verticalScrollBar().maximum()>0,
                          theme+': item page scrolls rather than imposing its hidden minimum')
                    panel.compact_scroll.ensureWidgetVisible(panel.plan_button);settle()
                    check(d.rect().contains(QRect(panel.plan_button.mapTo(d,QPoint()),panel.plan_button.size())),
                          theme+': bottom item action scrolls into compact window')
                    check(d.grab().save(str(root/(theme+'-compact-items.png'))),theme+': compact items screenshot captured')
                    d.tabs.setCurrentIndex(3);settle()
                    for field in (d.special,d.memo):
                        line=field.fontMetrics().height()+2*field.document().documentMargin()
                        check(field.viewport().height()>=line and d.rect().contains(QRect(field.mapTo(d,QPoint()),field.size())),
                              theme+': compact notes retain one full readable line')
                    check(d.evidence.view.viewport().height()>=200 and area.contains(d.frameGeometry()),
                          theme+': compact source and window frame fit available desktop')
                    check(d.grab().save(str(root/(theme+'-compact-notes.png'))),theme+': compact notes screenshot captured')
                    d.resize(min(1000,area.width()-24),min(680,area.height()-48));settle()
                check(asdict(d.value())==initial and store.connection.total_changes==changes,'view theme and layout switching never alter data or save')
                d.tabs.setCurrentIndex(3);d.memo.setPlainText('합성 미저장 메모');settle();memo=d.memo
                view=d.evidence.view;view.select([0]);view.zoom(1.2);transform=view.transform();scroll=view.verticalScrollBar().value()
                d.review_tools.open();settle()
                check(d.assign_button.isVisible() and d.dictionary_manage_button.isVisible(),'existing source assignment and approved dictionary remain reachable')
                check(view.transform()==transform and view.verticalScrollBar().value()==scroll,'opening tools preserves original zoom and scroll')
                d.review_workspace.back.click();d.review_workspace.focus_button.click();settle()
                d.review_tools.open();settle()
                check(not d.review_workspace.source_only and d.memo is memo and d.memo.toPlainText()=='합성 미저장 메모','tools from larger source restore same unsaved editor')
                d.review_workspace.back.click();d.review_workspace.focus_button.click();settle()
                d.assistance.tab(1,d.items);settle()
                check(not d.review_workspace.source_only and d.items.isVisible() and d.memo.toPlainText()=='합성 미저장 메모','existing item navigation restores input from larger source without losing memo')
                def cancel_close():
                    box=app.activeModalWidget()
                    if isinstance(box,QMessageBox):box.done(QMessageBox.StandardButton.Cancel)
                timer=QTimer();timer.setInterval(10);timer.timeout.connect(cancel_close);timer.start()
                try:d.reject()
                finally:timer.stop()
                check(d.isVisible() and d.memo.toPlainText()=='합성 미저장 메모','cancel close protects unsaved memo')
                d.review_workspace.show_input();d.inputs['recipient'].setText('검수 후 합성 수신인')
                d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'))
                d.save_button.click();settle();saved=d.saved
                check(saved is not None and saved.recipient=='검수 후 합성 수신인' and saved.memo=='합성 미저장 메모','explicit existing Save persists reviewed input')
                archive=store.request_evidence(saved.id)
                check(archive['packet']==packet,'Save retains complete original packet and initial OCR')
                check(all(t.state=='pending' for t in saved.tasks),'review Save never completes checklist automatically')
                check(not saved.unloading_time,'arrival request never invents unloading time')
                expected=dict(synthetic_only=True,record=asdict(store.get(saved.id)),packet_digest=packet_digest(packet))
                (root/'expected.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf-8')
                owner.workspace.focus_registered(saved);settle()
                check(owner.workspace.selected_id==saved.id,'saved request remains reachable in calendar')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
            finally:
                for d in dialogs:d.done(QDialog.DialogCode.Rejected);d.deleteLater()
                app.clipboard().clear();settle();composition.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'test.sqlite3',
        journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='ReviewSpaceQA-'+uuid4().hex,
        startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    report=dict(passed=code==0 and not errors,phase=phase,mode=mode,frozen=bool(getattr(sys,'frozen',False)),
        business_database_used=False,synthetic_only=True,offline=True,qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,observations=observations)
    (root/('result.json' if phase=='create' else 'reopen-result.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
