"""Opt-in isolated EXE QA: real offline OCR, destination assignment, save/reopen."""
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4
import json, os, sys, time
from PySide6.QtCore import QTimer, QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox


def run(app, output, mode, phase='create'):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from request_review import RequestReview, RecognitionDialog
    from destination_picker import DestinationPicker
    from request_document import SourceInput
    from review_workspace_probe import packet_digest
    from shipping_store import Shipment
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'expected.json').is_file():raise ValueError('Missing synthetic QA marker')
    checks=[];errors=[];observations=[];dialogs=[]
    def audit(event,args):
        if event in ('socket.connect','socket.connect_ex','socket.getaddrinfo','socket.bind','socket.sendto'):
            raise PermissionError('Destination QA is offline')
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('Database outside synthetic trial')
    sys.addaudithook(audit)
    def check(ok,name):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def settle():
        end=time.monotonic()+.08
        while time.monotonic()<end:app.processEvents();time.sleep(.005)
    def inside(parent,child):return parent.rect().contains(QRect(child.mapTo(parent,QPoint()),child.size()))
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class MemoryRun:
        value=None
        def read(self):return self.value
        def write(self,value):self.value=value
    def observe(composition,guard):
        def drive():
            try:
                wait_startup_backup(app,composition)
                owner=composition.shipping;store=composition.store;host=composition.host
                composition.reveal_shipping();settle()
                if phase=='create':
                    from PIL import Image,ImageDraw,ImageFont
                    from request_classification import classify
                    from request_storage import RegistrationEvidence
                    image=Image.new('RGB',(1800,1500),'white');draw=ImageDraw.Draw(image)
                    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',40)
                    lines=['출고요청서','거래처: 합성 직접 지정','상차일: 2034-06-21 11:00',
                        '상차지: 충북 음성군 합성로 1','하차일: 2034-06-22',
                        '품목: 합성컵가 수량: 648 단위: 박스','품목: 합성컵나 수량: 216 단위: 박스',
                        '특이사항: 바코드 혼입 방지','참고 장소: 합성 물류센터 사천']
                    for i,text in enumerate(lines):draw.text((60,50+i*145),text,font=font,fill='black')
                    path=root/'synthetic-request.png';image.save(path)
                    job=RecognitionDialog((SourceInput(path=str(path)),),owner);dialogs.append(job)
                    check(bool(job.exec()) and job.packet is not None,'existing offline OCR reads synthetic original')
                    packet=job.packet;job.deleteLater();dialogs.remove(job)
                    draft=classify(packet)
                    check(len(draft.record.items)==2,'real OCR retains two item rows')
                    draft.record.shipping_company='jiwoo'  # Explicit synthetic user selection.
                    draft.record.unloading_place=''  # Deliberate missing-destination review fixture.
                    record=store.register_request(draft.record,RegistrationEvidence(packet,draft.evidence()),automatic=True)
                    other=store.save(Shipment(customer='다른 합성 출고',shipping_company='jiwoo',unloading_place='보존할 다른 하차지'))
                    baseline=dict(packet=packet_digest(packet),other=asdict(other),other_id=other.id)
                else:
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'))
                    check(expected['synthetic_only'] is True,'synthetic marker present')
                    record=store.get(expected['record']['id']);archive=store.request_evidence(record.id);packet=archive['packet']
                    check(asdict(record)==expected['record'],'fresh process preserves complete shipment including completion times')
                    check(packet_digest(packet)==expected['packet'],'fresh process preserves source bytes OCR text coordinates and confidence')
                    latest=json.loads(store.intake(record.id)['assignments_json'])
                    check(latest==expected['assignments'],'fresh process preserves selection and corrected value metadata')
                    check(asdict(store.get(expected['other_id']))==expected['other'],'fresh process preserves other shipment')
                archive=store.request_evidence(record.id)
                themes=('dark','light') if mode=='menu' else ('default',)
                for theme in themes:
                    if mode=='menu':host.theme_choice.setCurrentIndex(host.theme_choice.findData(theme))
                    d=RequestReview(store,packet,owner,record=store.get(record.id),archive=archive);dialogs.append(d)
                    d.show();settle();memo='적용 전 미저장 합성 메모'
                    if phase=='create':d.memo.setPlainText(memo)
                    # Invoke the actual review entry, not a standalone picker constructor.
                    handled=[];callback_errors=[];timer=QTimer();timer.setInterval(20)
                    def inspect():
                        picker=QApplication.activeModalWidget()
                        if not isinstance(picker,DestinationPicker):return
                        timer.stop();handled.append(True)
                        try:
                            area=picker.screen().availableGeometry()
                            if app.platformName()=='windows':
                                frame=picker.frameGeometry();picker.move(area.x()+max(0,(area.width()-frame.width())//2),area.y()+max(0,(area.height()-frame.height())//2));settle()
                                check(area.contains(picker.frameGeometry()),theme+': picker fits native desktop')
                            check(inside(picker,picker.apply_button) and inside(picker,picker.close_button),theme+': fixed actions remain accessible')
                            indices=[i for i,w in enumerate(picker.pane.view.words) if '사천' in w.text]
                            check(bool(indices),theme+': OCR supplies a selectable source word')
                            i=indices[-1];polygon=picker.pane.view.polygons[i]
                            picker.pane.view.ensureVisible(polygon.boundingRect());settle()
                            point=picker.pane.view.mapFromScene(polygon.boundingRect().center())
                            QTest.mouseClick(picker.pane.view.viewport(),Qt.MouseButton.LeftButton,pos=point);settle()
                            check(picker.raw.toPlainText()==picker.pane.view.words[i].text,theme+': actual mouse selects immutable OCR word')
                            if phase=='create':
                                changes=store.connection.total_changes
                                picker.candidate.setPlainText('합성 물류센터 사천')  # Explicit manual correction, not automatic OCR success.
                                picker.apply_button.click();settle()
                                check(d.inputs['unloading_place'].text()=='합성 물류센터 사천',theme+': explicit Apply changes only current review input')
                                check(store.connection.total_changes==changes and store.get(record.id).unloading_place==record.unloading_place,theme+': Apply does not save or register dispatch')
                                check(d.memo.toPlainText()==memo,theme+': opening and applying preserves unsaved memo')
                                check(d.assignments[-1]['text']==picker.raw.toPlainText(),theme+': corrected value remains separate from original OCR')
                                check(len(d.assignments[-1]['scope']['items'])==2,theme+': destination applies to current two items only')
                            else:
                                check(d.inputs['unloading_place'].text()==expected['record']['unloading_place'],theme+': reopened review restores destination')
                                check('지정 당시 적용값' in picker.history_label.text(),theme+': saved manual source information remains readable')
                                picker.cancel_selection()
                            observations.append(dict(theme=theme,logical_size=[picker.width(),picker.height()],dpr=picker.devicePixelRatioF(),source_height=picker.pane.view.viewport().height()))
                            check(picker.grab().save(str(root/(phase+'-'+theme+'-destination.png'))),theme+': native picker capture')
                            if phase=='create':
                                # Applied candidate can close without discarding its parent form.
                                picker.reject();check(not picker.isVisible(),theme+': return to review keeps applied value')
                            else:picker.reject()
                        except Exception as exc:callback_errors.append(type(exc).__name__+': '+str(exc));picker.done(0)
                    timer.timeout.connect(inspect);timer.start()
                    try:d.destination_source_button.click()
                    finally:timer.stop()
                    check(bool(handled) and not callback_errors,theme+': actual destination entry workflow: '+'; '.join(callback_errors))
                    if phase=='create':
                        d.save_button.click();settle();check(d.saved is not None,theme+': existing explicit review save succeeds')
                        record=store.get(record.id)
                        check(record.memo==memo and all(t.state=='pending' for t in record.tasks),theme+': memo saved without auto completion')
                        check(packet_digest(store.request_evidence(record.id)['packet'])==baseline['packet'],theme+': save leaves original and OCR unchanged')
                        check(asdict(store.get(baseline['other_id']))==baseline['other'],theme+': other record untouched')
                    else:d.reject()
                    dialogs.remove(d);d.deleteLater();settle()
                if phase=='create':
                    assignments=json.loads(store.intake(record.id)['assignments_json'])
                    expected=dict(synthetic_only=True,record=asdict(record),assignments=assignments,**baseline)
                    (root/'expected.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf-8')
                check(store.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok','synthetic database integrity ok')
                check(store.connection.execute('PRAGMA user_version').fetchone()[0]==10,'database format remains 9')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
            finally:
                for d in dialogs:d.done(QDialog.DialogCode.Rejected);d.deleteLater()
                app.clipboard().clear();settle();composition.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'test.sqlite3',
        journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='DestinationQA-'+uuid4().hex,
        startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    report=dict(passed=code==0 and not errors,phase=phase,mode=mode,frozen=bool(getattr(sys,'frozen',False)),
        synthetic_only=True,business_database_used=False,qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),
        checks=checks,errors=errors,observations=observations)
    (root/('result.json' if phase=='create' else 'reopen-result.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
