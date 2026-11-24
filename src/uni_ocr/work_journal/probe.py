"""Opt-in synthetic notebook lifecycle, for source and frozen process restarts."""
import hashlib,json,os,sys,time
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import Qt,QTimer,QDate,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox,QFileDialog,QLabel
from PySide6.QtGui import QPalette

_native_logs=[]  # Keep the diagnostic descriptor alive for the whole QA process.


def run(app,output,phase):
    from core import install_offline_guard
    install_offline_guard()
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'create.json').is_file():raise ValueError('Reopen requires a completed synthetic run')
    import faulthandler
    native_log=(root/(phase+'-native.log')).open('w',encoding='utf8')
    _native_logs.append(native_log)
    # This QA process reproduced a native diagnostic-handler failure while
    # walking all thread frames during Windows RPC exception dispatch. Keep the
    # current exception thread visible; collect all-thread context at ordinary
    # Python checkpoints instead. Do not filter exception codes or alter Qt.
    faulthandler.enable(file=native_log,all_threads=False)
    def native_checkpoint(stage):
        native_log.write('\nQA all-thread checkpoint: '+stage+'\n');native_log.flush()
        faulthandler.dump_traceback(file=native_log,all_threads=True)
    native_checkpoint('before launch')
    (root/(phase+'-progress.json')).write_text(json.dumps({'stage':'before launch'}),encoding='utf8')
    report={'tag':'work-journal-synthetic-qa-v1','phase':phase,'frozen':bool(getattr(sys,'frozen',False)),
        'scale':os.environ.get('QT_SCALE_FACTOR','1'),'passed':False,'checks':[],'errors':[],
        'business_database_used':False,'file_picker':'test path supplied at picker boundary','ime_tested':False,
        'native_diagnostic_mode':'current exception thread plus all-thread normal checkpoints; exception codes unfiltered'}
    if phase=='reopen':
        original=json.loads((root/'create.json').read_text(encoding='utf8'))
        if original.get('tag')!=report['tag'] or not original.get('passed'):raise ValueError('Invalid synthetic run')

    def audit(event,args):
        if event!='sqlite3.connect' or str(args[0])==':memory:':return
        value=str(args[0])
        if value.startswith('file:'):
            from urllib.parse import urlsplit,unquote
            value=unquote(urlsplit(value).path).lstrip('/')
        if not Path(value).resolve().is_relative_to(root):raise PermissionError('SQLite outside synthetic directory')
    sys.addaudithook(audit)
    def check(ok,name):
        report['checks'].append({'name':name,'passed':bool(ok)})
        (root/(phase+'-progress.json')).write_text(json.dumps({'stage':name,'passed':bool(ok)}),encoding='utf8')
        if not ok:raise AssertionError(name)
    def settle():
        app.processEvents();QTest.qWait(70);app.processEvents()
    def shot(widget,name):
        settle();check(widget.grab().save(str(root/(name+'.png'))),'screen '+name)
    def click(button):
        check(button.isEnabled() and button.isVisible() and not button.visibleRegion().isEmpty(),'reachable '+button.text())
        QTest.mouseClick(button,Qt.MouseButton.LeftButton);settle()
    def select_list(widget,index):
        item=widget.item(index);widget.scrollToItem(item);settle()
        QTest.mouseClick(widget.viewport(),Qt.MouseButton.LeftButton,pos=widget.visualItemRect(item).center());settle()
    def todo_action(pane,index,action):
        item=pane.list.item(index);pane.list.scrollToItem(item);settle()
        rect=pane.list.visualItemRect(item)
        button=pane.delegate.action_rects(rect)[0 if action=='edit' else 1]
        check(pane.list.viewport().rect().contains(button),'reachable todo row '+action)
        QTest.mouseClick(pane.list.viewport(),Qt.MouseButton.LeftButton,pos=button.center());settle()
    def modal_answer(answer,action):
        seen=[];problems=[];timer=QTimer();timer.setInterval(15)
        def tick():
            box=QApplication.activeModalWidget()
            from uni_ui.design import Prompt
            from uni_ui.design.theme import COLORS
            common=isinstance(box,Prompt)
            if not common and not isinstance(box,QMessageBox):return
            choices=box.buttons.values() if common else box.buttons()
            button=next((b for b in choices if b.text()==answer),None)
            if button is None:return
            timer.stop();seen.append(answer)
            try:
                theme=keep['host'].workspace_theme
                label=box.message if common else box.findChild(QLabel,'qt_msgbox_label')
                check(label is not None and label.isVisible() and bool(label.text()),'confirmation text is present and visible')
                rendered=box.grab().toImage()
                check(rendered.pixelColor(10,10).name().lower()==(COLORS['surface'] if common else theme.background).lower(),
                      'rendered confirmation follows explicit common light' if common else 'rendered confirmation background follows '+theme.name)
                check(label.palette().color(QPalette.ColorRole.WindowText).name().lower()==(COLORS['text'] if common else theme.text).lower(),
                      'common confirmation text color' if common else 'confirmation text color follows '+theme.name)
                kind='delete' if box.windowTitle()=='삭제 확인' else 'discard'
                check(box.grab().save(str(root/('confirmation-'+kind+'-'+theme.name+'.png'))),'confirmation screenshot '+kind+' '+theme.name)
            except Exception as exc:problems.append(exc)
            finally:QTest.mouseClick(button,Qt.MouseButton.LeftButton)
        timer.timeout.connect(tick);timer.start()
        try:result=action()
        finally:timer.stop()
        if problems:raise problems[0]
        check(bool(seen),'explicit dialog choice '+answer);return result
    def wait_for(predicate):
        until=time.monotonic()+60
        while time.monotonic()<until:
            app.processEvents()
            if predicate():return
            QTest.qWait(10)
        raise AssertionError('OCR did not finish')
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class Startup:
        def read(self):return None
        def write(self,_):raise AssertionError('Personal startup settings write')

    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from shipping_store import Shipment
    from input_probe import wait_startup_backup
    from work_calendar.probe import finish_verification
    keep={}
    def observe(c,_):
        def drive():
            try:
                native_checkpoint('drive')
                host=c.host;keep['host']=host;check(c.journal is None,'notebook is lazy before opening')
                wait_startup_backup(app,c)
                check([s.key for s in host.menu.specs]==['home','shipping','ocr','journal','calendar','reference','pallets','sales'],
                      'eight unique tabs; existing seven shortcut positions retained')
                if phase=='create':
                    saved=c.store.save(Shipment(customer='업무일지 검증용 합성 출고',shipping_company='jiwoo',request_date='2026-11-12'))
                    c.shipping.workspace.focus_registered(saved)
                    keep['shipping']=asdict(saved)
                else:keep['shipping']=original['shipping']
                before=hashlib.sha256(c.store.connection.serialize()).hexdigest()
                index=next(i for i,s in enumerate(host.menu.specs) if s.key=='journal')
                control=host.menu.navigation.button(index)
                host.menu.sidebar_area.ensureWidgetVisible(control);settle()
                check(control.isVisible() and not control.visibleRegion().isEmpty(),'journal sidebar button reachable')
                QTest.mouseClick(control,Qt.MouseButton.LeftButton);settle()
                check(host.menu.current_key=='journal','open notebook by actual sidebar click')
                p=c.journal;t=p.todo;n=p.entries
                check(p.store.path==root/'notebook.sqlite3','explicit separate notebook path')
                if phase=='reopen':
                    check([(r['text'],r['done']) for r in p.store.todos()]==[('합성 할 일 수정',1),('탭 이동 중 보존한 할 일',0)],'todos and completion survive a separate process')
                    past=p.store.entries('2020-02-29')
                    check([r['text'] for r in past]==['합성 첫 기록 수정\n두 번째 줄 보존','합성 세 번째 기록'],'multiple past-day notes survive process restart')
                    check(len(p.store.entries(original['today']))==1,'today record survives process restart')
                    n.day.setDate(QDate(2020,2,29));p.tabs.setCurrentIndex(1);select_list(n.list,0)
                    shot(host,'reopen-past-records')
                else:
                    check(n.current_day==QDate.currentDate().toString('yyyy-MM-dd'),'default date is actual local today')
                    report['today']=n.current_day
                    check(not t.add_button.isEnabled(),'blank todo disabled')
                    for text in ('합성 할 일','삭제할 합성 할 일'):
                        t.new_text.setText(text);t.new_text.setFocus();QTest.keyClick(t.new_text,Qt.Key.Key_Return);settle()
                    check(t.list.count()==2 and [r['done'] for r in p.store.todos()]==[0,0],'Enter adds uncompleted stable-order todos')
                    select_list(t.list,0)
                    for expected in (1,0,1):
                        rect=t.list.visualItemRect(t.list.item(0))
                        QTest.mouseClick(t.list.viewport(),Qt.MouseButton.LeftButton,pos=QPoint(rect.left()+15,rect.center().y()));settle()
                        check(p.store.todos()[0]['done']==expected,'mouse checkbox immediately saves '+str(expected))
                    todo_action(t,0,'edit');check(t.inline.isVisible(),'edit is inside selected todo row')
                    t.edit_text.setText('합성 할 일 수정');click(t.save_button)
                    check(not t.inline.isVisible(),'saved todo returns to reading row')
                    check(t.list.count()==2 and p.store.todos()[0]['text']=='합성 할 일 수정','edit keeps done item and order')
                    select_list(t.list,1)
                    modal_answer('취소',lambda:todo_action(t,1,'delete'));check(t.list.count()==2,'cancel todo deletion')
                    modal_answer('삭제',lambda:todo_action(t,1,'delete'));check(t.list.count()==1,'only confirmed todo deleted')
                    p.tabs.setCurrentIndex(1);settle();n.day.setDate(QDate(2020,2,29))
                    check(n.save_button.isEnabled() and n.save_button.property('uniSaveRoute')=='draft'
                          and n.save_button.text()=='임시 저장','date-only input offers draft, never empty posted note')
                    click(n.save_button)
                    check(n.draft_session.current is not None and not p.store.entries('2020-02-29'),
                          'date-only draft is durable without posting an empty note')
                    n.body.setPlainText('합성 첫 기록\n두 번째 줄 보존');click(n.save_button)
                    click(n.new_button);n.body.setPlainText('삭제할 별도 기록');click(n.save_button)
                    check(len(p.store.entries('2020-02-29'))==2,'same date creates two independent notes')
                    select_list(n.list,0);n.body.setPlainText('합성 첫 기록 수정\n두 번째 줄 보존');click(n.save_button)
                    check(p.store.entries('2020-02-29')[1]['text']=='삭제할 별도 기록','note edit does not overwrite another entry')
                    select_list(n.list,1);modal_answer('취소',lambda:click(n.delete_button));check(n.list.count()==2,'cancel note deletion')
                    modal_answer('삭제',lambda:click(n.delete_button));check(n.list.count()==1,'only confirmed note deleted')
                    click(n.new_button);n.body.setPlainText('합성 세 번째 기록');click(n.save_button)
                    n.day.setDate(QDate.currentDate());n.body.setPlainText('합성 오늘 기록');click(n.save_button)
                    n.day.setDate(QDate(2020,2,29));select_list(n.list,0)
                    n.body.setPlainText('날짜 이동 취소용 미저장 입력')
                    modal_answer('계속 작성',lambda:n.day.setDate(QDate.currentDate()))
                    check(n.current_day=='2020-02-29' and n.body.toPlainText()=='날짜 이동 취소용 미저장 입력','cancel date move protects note')
                    n.body.setPlainText(n.original)
                    t.new_text.setText('탭 이동 중 보존한 할 일')
                    n.body.setPlainText(n.original+'\n임시 입력')
                    identity=id(p)
                    for key in ('home','shipping','ocr','calendar','reference','pallets','sales','journal'):check(host.menu.select(key),'switch tab '+key)
                    check(id(c.journal)==identity and t.new_text.text()=='탭 이동 중 보존한 할 일' and n.body.toPlainText().endswith('임시 입력'),'tab transitions preserve the same page and both drafts')
                    check(modal_answer('계속 작성',c.prepare_exit) is False and c.ocr.thread.isRunning(),'cancel final exit protects drafts and existing worker')
                    for theme,index in (('dark',0),('light',1)):
                        host.theme_choice.setCurrentIndex(index);settle()
                        p.tabs.setCurrentIndex(0);shot(host,'todos-'+theme)
                        p.tabs.setCurrentIndex(1);shot(host,'notes-'+theme)
                        edit=n.day.lineEdit()
                        check(edit.contentsRect().width()>=edit.fontMetrics().horizontalAdvance(n.day.date().toString('yyyy.MM.dd'))+10,'complete date visible in '+theme)
                    check(n.body.toPlainText().endswith('임시 입력'),'theme changes keep note draft')
                    check(n.changed.text()=='저장하지 않은 변경','note dirty state is visible')
                    p.tabs.setCurrentIndex(0);settle()
                    modal_answer('취소',lambda:todo_action(t,0,'delete'))
                    check(t.list.count()==1,'light confirmation cancel keeps the todo')
                    n.body.setPlainText(n.original);p.tabs.setCurrentIndex(0);click(t.add_button)
                    p.store.connection.execute('PRAGMA query_only=ON');t.new_text.setText('저장 실패 시험 입력');click(t.add_button)
                    check(t.list.count()==2 and t.new_text.text()=='저장 실패 시험 입력' and '저장하지 못했습니다' in t.status.text(),'failed save never reports success or clears input')
                    p.store.connection.execute('PRAGMA query_only=OFF');t.new_text.clear();t.status.clear()
                    p.tabs.setCurrentIndex(1)
                    area=host.screen().availableGeometry();host.resize(640,max(480,min(600,area.height()-60)));settle()
                    host.move(area.topLeft());settle()
                    check(area.contains(host.frameGeometry()),'small window fits actual available display')
                    check(n.save_button.isVisible() and not n.save_button.visibleRegion().isEmpty(),'small-window save remains accessible')
                    check(host.width()==640,'actual minimum-width window remains 640 logical pixels')
                    check(n.day.lineEdit().contentsRect().width()>=n.day.lineEdit().fontMetrics().horizontalAdvance(n.day.date().toString('yyyy.MM.dd'))+10,'complete date visible at minimum width')
                    check(n.list.height()>=74,'small window keeps a complete record preview')
                    shot(host,'notes-small')
                    p.tabs.setCurrentIndex(0);todo_action(t,0,'edit')
                    t.edit_text.setText('창 크기 변경 중 미저장 수정');host.resize(700,host.height());settle()
                    check(t.edit_text.isVisible() and t.save_button.isVisible(),'inline edit remains reachable after narrow resize')
                    shot(host,'todos-small-edit')
                    modal_answer('계속 작성',t.cancel_edit);check(t.dirty(),'cancel edit dismissal protects draft')
                    modal_answer('입력 버리기',t.cancel_edit);check(not t.dirty() and not t.inline.isVisible(),'explicit discard restores saved todo')
                    # Approved layout matrix in the real workspace, with temporary
                    # synthetic rows only; restore the original QA records afterwards.
                    old_day=n.day.date();old_selected=n.selected
                    qa_day=QDate(2001,2,3);empty_day=QDate(2001,2,4)
                    raw='긴 합성 업무 기록\n\n'+'\n'.join('처리한 내용과 다음 확인 사항을 원문 그대로 남깁니다.' for _ in range(55))
                    keys=[p.store.add_entry('2001-02-03',raw if i==0 else f'합성 기록 {i+1:02d}\n둘째 줄 미리보기') for i in range(32)]
                    for theme,index in (('dark',0),('light',1)):
                        host.theme_choice.setCurrentIndex(index);p.tabs.setCurrentIndex(1)
                        host.resize(min(1220,area.width()-32),max(480,min(800,area.height()-60)));settle()
                        n.day.setDate(qa_day);select_list(n.list,0)
                        check(n.list.count()==32 and n.list.verticalScrollBar().maximum()>0,'many records scroll in '+theme)
                        check(n.body.verticalScrollBar().maximum()>0,'long body scrolls independently in '+theme)
                        shot(host,'layout-many-long-'+theme)
                        host.resize(640,480);settle()
                        check(n.split.orientation()==Qt.Orientation.Horizontal,'approved left-right layout at 640 in '+theme)
                        for control in (n.day,n.new_button,n.delete_button,n.save_button,n.body):
                            position=control.mapTo(host,QPoint())
                            check(control.isVisible() and host.rect().contains(position) and host.rect().contains(position+QPoint(control.width()-1,control.height()-1)),
                                  'minimum-window control reachable '+control.accessibleName()+' '+theme)
                        check(n.body.height()>=120,'minimum-window body height in '+theme)
                        n.body.setPlainText(raw+'\n미저장 입력');shot(host,'layout-dirty-640-'+theme)
                        p.store.connection.execute('PRAGMA query_only=ON')
                        try:
                            click(n.save_button)
                            check(n.status.property('failed') and n.changed.text()=='저장 실패 · 입력 유지','explicit save failure indicator in '+theme)
                            check(n.body.toPlainText()==raw+'\n미저장 입력' and p.store.entries('2001-02-03')[0]['text']==raw,
                                  'failed note save keeps raw and draft in '+theme)
                            shot(host,'layout-failure-640-'+theme)
                        finally:p.store.connection.execute('PRAGMA query_only=OFF')
                        n.load(n.selected);n.day.setDate(empty_day);settle()
                        check(n.empty.isVisible() and n.save_button.property('uniSaveRoute')=='draft'
                              and n.save_button.text()=='임시 저장' and not n.delete_button.isEnabled()
                              and not p.store.entries(empty_day.toString('yyyy-MM-dd')),'empty day has no posted record and offers only draft in '+theme)
                        shot(host,'layout-empty-640-'+theme)
                    for key in keys:p.store.delete_entry(key)
                    n.day.setDate(old_day)
                    if old_selected is not None:
                        item=next(n.list.item(i) for i in range(n.list.count()) if n.list.item(i).data(Qt.ItemDataRole.UserRole)==old_selected)
                        n.list.setCurrentItem(item)
                    check(len(p.store.entries('2001-02-03'))==0,'layout-only synthetic records removed from QA fixture')
                    # Real engine through the existing OCR page, with a synthetic file only.
                    from PIL import Image,ImageDraw,ImageFont
                    image=Image.new('RGB',(1200,380),'white');draw=ImageDraw.Draw(image);font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',42)
                    draw.text((50,50),'업무일지 합성 OCR 확인',font=font,fill='black');draw.text((50,145),'LOCAL OCR 12345',font=font,fill='black')
                    path=root/'synthetic-ocr.png';image.save(path)
                    check(host.menu.select('ocr'),'existing OCR tab opens after notebook editing');settle()
                    with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')):click(c.ocr.open_button)
                    wait_for(lambda:not c.ocr.busy)
                    check(bool(c.ocr.original_words) and any('12345' in w.text for w in c.ocr.original_words),'existing local engine still recognizes synthetic text')
                    shot(host,'existing-ocr')
                    check(host.menu.select('shipping'),'return to existing shipping');settle();shot(host,'existing-shipping')
                    check(host.menu.select('journal'),'return to notebook after OCR')
                check(hashlib.sha256(c.store.connection.serialize()).hexdigest()==before,'shipping database bytes unchanged by notebook and OCR')
                check(c.store.connection.execute('PRAGMA user_version').fetchone()[0]==13,'shipping format 13 preserved')
                check(asdict(c.store.get(keep['shipping']['id']))==keep['shipping'],'synthetic shipping record unchanged')
                report['shipping']=keep['shipping'];report['journal_format']=p.store.connection.execute('PRAGMA user_version').fetchone()[0]
                check(report['journal_format']==1,'separate notebook format 1')
                report['passed']=True
            except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
            finally:
                if report['errors'] and c.journal is not None:
                    t=c.journal.todo;t.new_text.clear()
                    if t.selected is not None:t.edit_text.setText(t.rows[t.selected]['text'])
                    c.journal.entries.body.setPlainText(c.journal.entries.original)
                native_checkpoint('before owned exit')
                finish_verification(app,c,report)
        QTimer.singleShot(150,drive)
    code=1
    try:
        code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',
            journal_path=root/'notebook.sqlite3',calendar_path=root/'calendar.sqlite3',enable_tray=False,guard_factory=Guard,observer=observe,
            show_errors=False,startup_manager=WindowsStartup(backend=Startup()))
    except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
    report['passed']=report['passed'] and code==0 and not report['errors']
    (root/(phase+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:report[k] for k in ('phase','passed','frozen','errors')}),flush=True)
    return 0 if report['passed'] else 1
