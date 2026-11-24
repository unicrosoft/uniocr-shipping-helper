"""Guidance is scoped to injected synthetic paths and matches real archive coverage."""
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
import hashlib,json,zipfile
import pytest
from PySide6.QtCore import Qt,QPoint,QRect,QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shipping_store import ShippingStore,Shipment
from work_calendar.store import CalendarStore
from work_calendar.rules import Event
from work_journal.store import JournalStore
from uni_data.drafts import DraftStore,draft_path
from work_storage_guide import StorageGuide,file_state
from work_storage_guide_ui import StorageGuideDialog
from work_draft_index import DraftIndex
from work_draft_browser import DraftBrowser
from backup_ui import BackupSettings
from daily_backup import DailyBackups
from workspace_backup.ui import CommonSettings
from workspace_backup.format import targets,NAMES,read_archive
from workspace_backup.service import WorkspaceBackups


@pytest.fixture(scope='module')
def app():
    a=QApplication.instance() or QApplication([]);a.setQuitOnLastWindowClosed(False);return a


def hashes(folder):
    return {str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}


def dispose(app,*widgets):
    for w in widgets:w.hide();w.deleteLater()
    app.processEvents()


def test_absent_owners_and_settings_are_not_created_or_discovered(app,tmp_path,monkeypatch):
    owners={k:tmp_path/'아직 없는 폴더'/(k+'.db') for k in ('shipping','journal','calendar')}
    def forbidden(*a,**kw):raise AssertionError('guide opened a database or searched a default path')
    import sqlite3,work_journal.store,work_calendar.store
    monkeypatch.setattr(sqlite3,'connect',forbidden);monkeypatch.setattr(work_journal.store,'default_path',forbidden);monkeypatch.setattr(work_calendar.store,'default_path',forbidden)
    before=hashes(tmp_path);guide=StorageGuide(owners,settings_path=tmp_path/'아직 없는 폴더/settings.ini')
    text=guide.location_text()+guide.history_text()+guide.backup_text()
    assert all(str(p) in text for p in owners.values()) and '미생성' in text
    assert '이전 본문 전체의 변경 이력' in text and hashes(tmp_path)==before and not (tmp_path/'아직 없는 폴더').exists()


def test_partial_unknown_scope_and_access_error_never_claim_backup_success(app,tmp_path,monkeypatch):
    guide=StorageGuide({'journal':tmp_path/'journal.db'})
    assert '백업 종류를 확정할 수 없습니다' in guide.backup_text()
    def denied(*a,**kw):raise PermissionError('synthetic denial')
    monkeypatch.setattr(Path,'lstat',denied)
    assert '접근 상태 확인 필요' in file_state(tmp_path/'unknown.db')


def seed(paths):
    with closing(ShippingStore(paths['shipping'])) as s:
        r=s.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',memo='합성 이전 메모'));r.memo='합성 변경 메모';s.save(r)
        assert len(s.history(r.id))==2
    with closing(JournalStore(paths['journal'])) as j:
        key=j.add_entry('2026-11-24','합성 이전 본문');j.edit_entry(key,'합성 현재 본문')
        todo=j.add_todo('합성 완료 할 일');j.set_done(todo,True)
        assert j.entries('2026-11-24')[0]['text']=='합성 현재 본문'
    with closing(CalendarStore(paths['calendar'])) as c:
        c.add(Event('합성 반복 일정','2026-11-24',kind='monthly'))
        c.set_done(c.occurrences('2026-11-24','2026-11-24')[0],True)
        c.change(c.occurrences('2026-12-24','2026-12-24')[0],Event('합성 변경 일정','2026-11-24',kind='monthly'),scope='following')
    for role,kind in [('shipping','place_form'),('journal','todo'),('calendar','event')]:
        def payload(text):
            if role=='shipping':
                from uni_data.reference_data import MASTER_FIELDS
                value=dict(fields=dict.fromkeys(MASTER_FIELDS['places'],'')|{'address':text},active=True,selections={})
            elif role=='journal':value=dict(text=text,editing=False)
            else:value={'event':asdict(Event(text,'2026-11-24'))}
            return dict(form_version=1,values=value)
        with closing(DraftStore(paths[role],role)) as d:
            row=d.save(kind,payload('합성 이전 입력'),basis={'record':None})
            d.save(kind,payload('합성 현재 입력'),basis={'record':None},identifier=row['id'],revision=row['revision'])


def test_real_integrated_and_shipping_archive_match_explained_paths_history_and_exclusions(app,tmp_path):
    paths=targets(*(tmp_path/name for name in ('shipping.db','journal.db','calendar.db','settings.ini')));seed(paths)
    BackupSettings(paths['settings'],paths['shipping']).save(str(tmp_path/'단독 보관'),14)
    CommonSettings(paths['settings'],paths['shipping']).save(str(tmp_path/'통합 보관'),21)
    owners={k:paths[k] for k in ('shipping','journal','calendar')};guide=StorageGuide(owners,settings_path=paths['settings'])
    single=StorageGuide({'shipping':paths['shipping']},settings_path=paths['settings'])
    whole=WorkspaceBackups(paths,tmp_path/'통합 보관',days=21);old=DailyBackups(paths['shipping'],tmp_path/'단독 보관')
    outside=tmp_path/'외부 원본.txt';outside.write_text('합성 외부 원본',encoding='utf8')
    before=hashes(tmp_path);text=guide.backup_text();assert str(whole.root) in text and '21일' in text and 'Windows 시작 프로그램 등록' in text
    assert str(old.root) in single.backup_text() and '달력은 포함하지 않습니다' in single.backup_text()
    assert hashes(tmp_path)==before
    settings=paths['settings'].read_bytes();point=whole.create(settings,purpose='manual');legacy=old.manual(settings)
    with zipfile.ZipFile(point['path']) as z:
        m=json.loads(z.read('manifest.json'));assert m['version']==2 and all(m['files'][k] is not None for k in whole.paths)
        assert set(z.namelist())=={'manifest.json',*NAMES.values()} and not any('외부 원본' in n for n in z.namelist())
    with zipfile.ZipFile(legacy['path']) as z:
        m=json.loads(z.read('manifest.json'));assert set(m['files'])=={'database.sqlite3','settings.ini','drafts.sqlite3'}
    stage=tmp_path/'검증 사본';stage.mkdir();read_archive(point['path'],stage,expected_identity=whole.identity)
    with closing(ShippingStore(stage/'shipping.sqlite3')) as s:assert len(s.history(s.list()[0]['id']))==2
    with closing(DraftStore(paths['shipping'],'shipping',path=stage/'shipping_drafts.sqlite3',create=False)) as d:
        row=d.all_entries()[0];assert row['payload']['values']['fields']['address']=='합성 현재 입력'
        history=d.connection.execute('SELECT payload_json FROM draft_history ORDER BY revision').fetchall()
        assert len(history)==2 and '합성 이전 입력' in history[0][0]
    with closing(JournalStore(stage/'journal.sqlite3')) as j:
        assert j.entries('2026-11-24')[0]['text']=='합성 현재 본문' and j.todos()[0]['done']==1
    with closing(CalendarStore(stage/'calendar.sqlite3')) as c:
        old,new=c.occurrences('2026-11-24','2026-12-24')
        assert old.event.title=='합성 반복 일정' and old.done and old.completed_at
        assert new.event.title=='합성 변경 일정' and not new.done
        assert c.connection.execute('SELECT COUNT(*) FROM changes').fetchone()[0]==3


@pytest.mark.parametrize('scope',['integrated','shipping','missing'])
def test_guide_tabs_and_refresh_are_read_only_visible_and_do_not_create_files(app,tmp_path,scope):
    paths=targets(*(tmp_path/name for name in ('shipping.db','journal.db','calendar.db','settings.ini')))
    if scope!='missing':seed(paths)
    owners={k:paths[k] for k in ('shipping','journal','calendar')} if scope!='shipping' else {'shipping':paths['shipping']}
    before=hashes(tmp_path);d=StorageGuideDialog(None,owners,settings_path=paths['settings']);d.show();app.processEvents()
    area=d.screen().availableGeometry();d.resize(min(640,area.width()-48),min(480,area.height()-48));d.move(area.topLeft()+QPoint(16,16));app.processEvents()
    try:
        for i,key in enumerate(('location','history','backup')):
            d.tabs.setCurrentIndex(i);app.processEvents();edit=d.pages[key]
            assert edit.isReadOnly() and edit.isVisible() and edit.toPlainText()
            for control in (d.tabs,d.refresh_button,d.close_button):assert d.rect().contains(QRect(control.mapTo(d,QPoint()),control.size()))
            assert d.grab().save(str(tmp_path/(scope+'-'+key+'-guide.png')))
        text={k:p.toPlainText() for k,p in d.pages.items()};QTest.mouseClick(d.refresh_button,Qt.MouseButton.LeftButton)
        assert text=={k:p.toPlainText() for k,p in d.pages.items()} and hashes(tmp_path).keys()==before.keys()|{scope+'-'+key+'-guide.png' for key in ('location','history','backup')}
        for key,value in before.items():assert hashes(tmp_path)[key]==value
        QTest.keyClick(d,Qt.Key.Key_Escape);assert not d.isVisible()
    finally:dispose(app,d)


def test_draft_list_info_keeps_selection_filter_and_stored_copy(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        from shipping_ui import ShipmentEditor
        editor=ShipmentEditor(s,Shipment());editor.memo.setPlainText('합성 검색');editor.draft_session.save();assert editor.draft_session.current;dispose(app,editor)
        d=DraftBrowser(None,DraftIndex(s),lambda *_:None,settings_path=tmp_path/'settings.ini');d.show();d.query.setText('합성');app.processEvents()
        before=hashes(tmp_path);key=d.current().key;seen=[];errors=[]
        def close():
            modal=app.activeModalWidget()
            if not isinstance(modal,StorageGuideDialog):return
            timer.stop();seen.append(True)
            try:assert modal.guide.owners=={'shipping':s.path} and modal.pages['location'].isReadOnly()
            except Exception as exc:errors.append(exc)
            modal.close_button.click()
        timer=QTimer();timer.setInterval(5);timer.timeout.connect(close);timer.start()
        watchdog=QTimer();watchdog.setSingleShot(True)
        def expire():
            errors.append(AssertionError('guide not opened'));modal=app.activeModalWidget()
            if modal:modal.reject()
        watchdog.timeout.connect(expire);watchdog.start(4000)
        try:
            d.storage_guide_button.click();assert seen and not errors and d.isVisible()
            assert d.query.text()=='합성' and d.current().key==key and hashes(tmp_path)==before
        finally:timer.stop();watchdog.stop();dispose(app,d)
