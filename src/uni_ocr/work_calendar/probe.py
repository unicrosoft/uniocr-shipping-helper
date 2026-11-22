"""Opt-in native source/EXE calendar workflow using isolated synthetic files only."""
from pathlib import Path
import hashlib,json,os,sys
from PySide6.QtCore import QDate,Qt,QTimer,QPoint,QRect
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox,QWidget


def finish_verification(app,composition,report,*,timeout=10):
    """Wait for the real backup capture; do not bypass the product exit guard.

    A short reopen probe can finish while the startup backup holds its capture
    dialog. A single exit request then correctly gets vetoed, so the QA runner
    must wait for that owned operation before requesting normal shutdown.
    """
    from time import monotonic
    backups=composition.backups;until=monotonic()+timeout
    while backups is not None and backups.capture_dialog is not None and monotonic()<until:
        app.processEvents();QTest.qWait(15)
    if backups is not None and backups.capture_dialog is not None:
        report['errors'].append('Synthetic QA backup did not finish before exit')
        backups.shutdown()  # Failure stays a failure; clean up only this owned QA instance.
    composition.request_exit()


def run(app,output,phase):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from .rules import Event
    from .editor import EventEditor
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'expected.json').is_file():raise ValueError('Reopen needs a completed synthetic create run')
    report=dict(passed=False,frozen=bool(getattr(sys,'frozen',False)),phase=phase,scale=os.environ.get('QT_SCALE_FACTOR','1'),
                business_database_used=False,checks=[],errors=[])
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import urlsplit,unquote
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('Synthetic QA database must stay in output')
    sys.addaudithook(audit)
    def check(ok,name):
        report['checks'].append({'name':name,'passed':bool(ok)})
        if not ok:raise AssertionError(name)
    def settle():
        for _ in range(3):app.processEvents();QTest.qWait(25)
    def digest(store):return hashlib.sha256('\n'.join(store.connection.iterdump()).encode()).hexdigest()
    def capture(widget,name):settle();check(widget.grab().save(str(root/(name+'.png'))),'native capture '+name)
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class Startup:
        def read(self):return None
        def write(self,_):raise AssertionError('No startup writes in calendar QA')
    from .color_verification import prepare_legacy,roundtrip
    if phase=='create':
        prepare_legacy(root/'calendar.sqlite3')
        roundtrip(root/'color-backup-roundtrip',check)
    saved={}
    def observe(composition,guard):
        def drive():
            c=composition;host=c.host
            try:
                check(c.calendar is None,'calendar lazy before first visit')
                check(host.menu.select('journal'),'existing journal opens')
                if phase=='create':
                    c.journal_store.add_todo('보존할 합성 할 일');c.journal_store.add_entry('2024-02-29','보존할 합성 기록')
                before_shipping=digest(c.store);before_journal=digest(c.journal_store)
                check(host.menu.select('calendar'),'calendar real module tab')
                p=c.calendar;s=c.calendar_store
                check(sum(spec.key=='calendar' for spec in host.menu.specs)==1,'one calendar tab only')
                if phase=='create':check(s.migration_backup is not None,'actual lazy module migrates legacy calendar after backup')
                if phase=='create':
                    # Registration through the actual toolbar and modal form.
                    failures=[]
                    def create_form():
                        editor=QApplication.activeModalWidget()
                        try:
                            check(isinstance(editor,EventEditor),'actual calendar registration dialog')
                            check(not editor.save_button.isEnabled(),'empty title blocks save')
                            check(editor.colors.key=='blue','default color blue without mandatory selection')
                            check(len(editor.colors.buttons)==7,'seven accessible swatches')
                            editor.colors.buttons['yellow'].click()
                            editor.title.setText('미수 확인 및 보고 · 합성');editor.date.setDate(QDate(2026,1,15))
                            editor.kind.setCurrentIndex(editor.kind.findData('monthly'));editor.details.setPlainText('등록 원문\n실제 입금 상태와 별개인 일정 완료 체크')
                            capture(editor,'registration');editor.save_button.click()
                        except Exception as exc:
                            failures.append(str(exc))
                            if editor:editor.done(0)
                    QTimer.singleShot(100,create_form);p.new_button.click();settle();check(not failures,'toolbar registration and explicit save')
                    for event in (Event('말일 확인 · 합성','2026-01-01',kind='month_end'),
                                  Event('격월 역발행 · 합성','2026-01-31',kind='bimonthly'),
                                  Event('31일 점검 · 합성','2026-01-31',kind='monthly'),
                                  Event('주간 회의 · 합성','2026-11-09',kind='weekly',weekday=0),
                                  Event('한 번 일정 · 합성','2026-11-15','삭제 시험만 위한 자료')):s.add(event)
                    for index in range(18):s.add(Event(f'일일 합성 업무 {index+1:02}','2026-11-09','긴 합성 내용\n'*8,kind='daily',color_key=('yellow','pink','blue','green','purple','orange','gray')[index%7]))
                    p.date.setDate(QDate(2026,11,15));p.mode.setCurrentIndex(2);settle()
                    target=next(i for i in range(p.day_list.count()) if p.day_list.item(i).data(Qt.ItemDataRole.UserRole).event.kind=='monthly')
                    p.day_list.item(target).setCheckState(Qt.CheckState.Checked);settle()
                    complete=next(r for r in s.occurrences('2026-11-15','2026-11-15') if r.event.kind=='monthly')
                    check(complete.done and complete.completed_at,'UI completion saves selected occurrence')
                    check(not next(r for r in s.occurrences('2026-12-15','2026-12-15') if r.series==complete.series).done,'next month not auto completed')
                    check(complete.event.color_key=='yellow','registration saves chosen yellow')
                    p.date.setDate(QDate(2026,12,15));settle()
                    p.choose(next(r for r in p.rows if r.series==complete.series))
                    def color_form():
                        editor=QApplication.activeModalWidget()
                        try:
                            check(editor.colors.key=='yellow' and not editor.dirty(),'edit reads existing color')
                            editor.colors.buttons['blue'].click();check(editor.dirty(),'color-only edit protects unsaved input')
                            capture(editor,'color-following-edit');editor.save_button.click()
                        except Exception as exc:
                            failures.append(str(exc))
                            if editor:editor.done(0)
                    QTimer.singleShot(80,color_form);p.edit_button.click();settle();check(not failures,'actual color following save')
                    prior=next(r for r in s.occurrences('2026-11-15','2026-11-15') if r.series==complete.series)
                    later=next(r for r in s.occurrences('2026-12-15','2026-12-15') if r.series==complete.series)
                    check(prior.event.color_key=='yellow' and prior.completed_at==complete.completed_at and later.event.color_key=='blue','past yellow and completion time retained; December blue')
                    # Edit the February clamped occurrence, not its original anchor.
                    p.date.setDate(QDate(2026,2,28));settle()
                    index=next(i for i in range(p.day_list.count()) if p.day_list.item(i).data(Qt.ItemDataRole.UserRole).event.title=='31일 점검 · 합성')
                    p.day_list.setCurrentRow(index)
                    def edit_form():
                        editor=QApplication.activeModalWidget()
                        try:
                            check(isinstance(editor,EventEditor),'actual calendar edit dialog')
                            check(editor.date.date()==QDate(2026,1,31),'clamped edit preserves original 31st anchor')
                            editor.title.setText('31일 점검 수정 · 합성');editor.save_button.click()
                        except Exception as exc:
                            failures.append(str(exc))
                            if editor:editor.done(0)
                    QTimer.singleShot(80,edit_form);p.edit_button.click();settle();check(not failures,'explicit following edit')
                    check(any(r.event.title=='31일 점검 수정 · 합성' for r in s.occurrences('2026-03-31','2026-03-31')),'March returns to 31st')
                    check(any(r.event.title=='31일 점검 · 합성' for r in s.occurrences('2026-01-31','2026-01-31')),'prior occurrence retains old title')
                    p.date.setDate(QDate(2026,11,15));settle()
                    def select_oneoff():
                        p.day_list.setCurrentRow(next(i for i in range(p.day_list.count()) if p.day_list.item(i).data(Qt.ItemDataRole.UserRole).event.kind=='once'))
                    select_oneoff()
                    def answer(accept):
                        box=QApplication.activeModalWidget()
                        from uni_ui.design import Prompt
                        if isinstance(box,Prompt):
                            box.buttons['confirm' if accept else 'cancel'].click();return
                        if not isinstance(box,QMessageBox):failures.append('Missing delete confirmation');return
                        role=QMessageBox.ButtonRole.AcceptRole if accept else QMessageBox.ButtonRole.RejectRole
                        next(b for b in box.buttons() if box.buttonRole(b)==role).click()
                    QTimer.singleShot(80,lambda:answer(False));p.delete_button.click();settle()
                    check(any(r.event.kind=='once' for r in s.occurrences('2026-11-15','2026-11-15')),'delete cancel retains selected event')
                    select_oneoff();QTimer.singleShot(80,lambda:answer(True));p.delete_button.click();settle()
                    check(not any(r.event.kind=='once' for r in s.occurrences('2026-11-15','2026-11-15')),'explicit delete only selected event')
                    check(not failures,'confirmation dialogs complete')
                else:
                    expected=json.loads((root/'expected.json').read_text(encoding='utf8'))
                    check(digest(s)==expected['calendar'],'separate process restores all calendar data and completion history')
                    check(before_shipping==expected['shipping'] and before_journal==expected['journal'],'existing synthetic module data retained after restart')
                # No module state is closed or recreated merely by switching tabs.
                p.date.setDate(QDate(2026,11,15));p.mode.setCurrentIndex(2);settle()
                c.journal.todo.new_text.setText('탭 이동 후 유지할 합성 입력')
                for key in ('home','shipping','ocr','journal','calendar'):check(host.menu.select(key),'retained module navigation '+key)
                check(c.calendar is p and c.journal.todo.new_text.text()=='탭 이동 후 유지할 합성 입력','single retained calendar and journal draft')
                c.journal.todo.new_text.clear()
                if phase=='create':
                    for theme in ('dark','light'):
                        host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
                        host.setWindowFlag(Qt.WindowType.FramelessWindowHint);host.showFullScreen();settle()
                        for index,name in enumerate(('month','week','day')):
                            p.mode.setCurrentIndex(index);settle()
                            if index==0 and p.month_list.count():p.month_list.setCurrentRow(0)
                            if index==2 and p.day_list.count():p.day_list.setCurrentRow(0)
                            capture(host,theme+'-'+name)
                            check(p.views.currentIndex()==index,'view switch '+theme+' '+name)
                            if index==1:
                                check(len(p.week.columns)==7 and len({v.parentWidget().y() for v in p.week.columns})==1,'weekly seven horizontal columns '+theme)
                                first,second=p.week.columns[:2];old=second.verticalScrollBar().value()
                                first.verticalScrollBar().setValue(first.verticalScrollBar().maximum())
                                check(first.verticalScrollBar().maximum()>0 and second.verticalScrollBar().value()==old,'per-day independent scrolling '+theme)
                        # Small windows retain navigation/edit controls and scroll the seven-column board.
                        host.showNormal();host.setWindowFlag(Qt.WindowType.FramelessWindowHint,False);host.resize(640,480);host.show();settle()
                        for index,name in enumerate(('month','week','day')):
                            p.mode.setCurrentIndex(index);settle();capture(host,theme+'-small-'+name)
                            for control in (p.mode,p.new_button,p.date,p.previous,p.next,p.today,p.edit_button,p.delete_button):
                                check(host.rect().contains(QRect(control.mapTo(host,QPoint()),control.size())),'small control reachable '+theme+' '+name+' '+control.text() if hasattr(control,'text') else 'small control reachable')
                        host.showMaximized();settle();capture(host,theme+'-maximized')
                        # Capture the actual form in each theme and verify fixed save buttons at high DPI.
                        def form_preview():
                            editor=QApplication.activeModalWidget()
                            try:
                                check(isinstance(editor,EventEditor),'themed real form '+theme)
                                capture(editor,theme+'-form')
                                form=editor.findChild(QWidget,'ownedDialogForm')
                                from uni_ui.design.theme import COLORS
                                expected=COLORS['canvas'] if editor.property('commonCalendarDesign') else host.workspace_theme.background
                                check(form is not None and form.grab().toImage().pixelColor(2,2)==QColor(expected),'form background follows explicit common light' if editor.property('commonCalendarDesign') else 'form background matches theme '+theme)
                                area=editor.screen().availableGeometry()
                                check(editor.frameGeometry().height()<=area.height() and editor.rect().contains(QRect(editor.save_button.mapTo(editor,QPoint()),editor.save_button.size())),'form save within available screen '+theme)
                            except Exception as exc:report['errors'].append(str(exc))
                            finally:
                                if editor:editor.done(0)
                        QTimer.singleShot(80,form_preview);p.new_button.click();settle()
                    # Empty dates, many records and long content use the same normal view.
                    p.date.setDate(QDate(2020,2,29));p.mode.setCurrentIndex(2);settle();capture(host,'empty-day')
                    check(p.day_list.count()==0,'empty past date')
                from .ui_verification import verify as verify_approved
                layout_samples=verify_approved(p,host,root,phase,check,capture,settle)
                from .layout_verification import summary as layout_summary
                report['month_layout']=dict(samples=layout_samples,**layout_summary(layout_samples))
                report['passed_scope']='Existing functional checks; month-layout completeness is reported separately.'
                check(digest(c.store)==before_shipping and digest(c.journal_store)==before_journal,'calendar never changes shipping or journal data')
                check(c.store.connection.execute('PRAGMA user_version').fetchone()[0]==10,'shipping format 10')
                check(c.journal_store.connection.execute('PRAGMA user_version').fetchone()[0]==1,'journal format 1')
                check(s.connection.execute('PRAGMA user_version').fetchone()[0]==2,'separate calendar format 2')
                saved.update(calendar=digest(s),shipping=before_shipping,journal=before_journal)
                if phase=='create':(root/'expected.json').write_text(json.dumps(saved,indent=2),encoding='utf8')
            except Exception as exc:
                host.grab().save(str(root/(phase+'-failure.png')))
                report['errors'].append(type(exc).__name__+': '+str(exc))
            finally:
                if c.journal is not None:c.journal.todo.new_text.clear()
                if c.calendar is not None and c.calendar.editor is not None:c.calendar.editor.done(0)
                finish_verification(app,c,report)
        QTimer.singleShot(100,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',
        journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',enable_tray=False,
        guard_factory=Guard,startup_manager=WindowsStartup(backend=Startup()),observer=observe,show_errors=False)
    report['passed']=code==0 and bool(saved) and not report['errors']
    (root/(phase+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return 0 if report['passed'] else 1
