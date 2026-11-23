from copy import deepcopy
import pytest
from PySide6.QtCore import QDate


@pytest.mark.menu_integration
def test_journal_lazy_single_page_tab_drafts_and_theme_preserve_shipping(qapp,assembled):
    module=assembled();host=module.host
    assert module.journal is None and not module.journal_path.exists()
    before=deepcopy(module.store.list())
    assert [s.key for s in host.menu.specs]==['home','shipping','ocr','journal','calendar','reference','pallets','sales']
    assert host.menu.select('journal');page=module.journal
    assert page.property('commonJournalDesign') and page.todo.add_button.font().pixelSize()==18
    page.todo.new_text.setText('미저장 할 일')
    page.entries.body.setPlainText('미저장 여러 줄\n합성 업무일지')
    for key in ('home','shipping','ocr','reference','journal'):
        assert host.menu.select(key)
    host.theme_choice.setCurrentIndex(1);qapp.processEvents()
    assert module.journal is page and page.todo.new_text.text()=='미저장 할 일'
    assert page.entries.body.toPlainText()=='미저장 여러 줄\n합성 업무일지'
    page.tabs.setCurrentIndex(1);qapp.processEvents()
    edit=page.entries.day.lineEdit()
    assert edit.contentsRect().width() >= edit.fontMetrics().horizontalAdvance(page.entries.day.date().toString('yyyy.MM.dd'))+10
    assert len([key for key in host.menu._pages if key=='journal'])==1
    assert module.store.list()==before and module.store.connection.execute('PRAGMA user_version').fetchone()[0]==13
    # End the test without discarding prompts; production exit protection has its own test.
    page.todo.new_text.clear();page.entries.body.clear()


@pytest.mark.menu_integration
def test_exit_cancel_keeps_existing_modules_alive_and_notebook_draft(assembled,monkeypatch):
    module=assembled();module.host.menu.select('journal');page=module.journal
    page.entries.body.setPlainText('종료 취소 후 보존')
    monkeypatch.setattr('work_journal.page.discard_input',lambda *_:False)
    shutdown=[]
    monkeypatch.setattr(module.shipping.backups,'shutdown',lambda:shutdown.append(True))
    assert not module.prepare_exit()
    assert not module._exit_prepared and module.ocr.thread.isRunning()
    assert not shutdown
    assert page.entries.body.toPlainText()=='종료 취소 후 보존'
    page.entries.body.clear()


@pytest.mark.menu_integration
def test_journal_reopen_after_composition_exit_and_old_shipping_unchanged(assembled):
    module=assembled();module.host.menu.select('journal');page=module.journal
    page.todo.new_text.setText('합成 할 일');page.todo.add()
    page.todo.list.setCurrentRow(0)
    from PySide6.QtCore import Qt
    page.todo.list.item(0).setCheckState(Qt.CheckState.Checked)
    page.entries.day.setDate(QDate(2020,2,29));page.entries.body.setPlainText('과거 합성 기록');page.entries.save()
    module.close_journal()
    from work_journal.store import JournalStore
    reopened=JournalStore(module.journal_path)
    try:
        assert reopened.todos()[0]['done']==1
        assert reopened.entries('2020-02-29')[0]['text']=='과거 합성 기록'
        assert module.store.list()==[]
    finally:reopened.close()


@pytest.mark.parametrize('mode',['ocr','shipping'])
def test_standalone_modes_never_create_notebook_database(assembled,mode):
    module=assembled(mode)
    assert module.journal is None and not module.journal_path.exists()


@pytest.mark.menu_integration
def test_journal_open_failure_does_not_replace_current_page(assembled):
    module=assembled();before=module.host.menu.current_key
    module.journal_path.parent.joinpath('blocked').write_text('합성 파일',encoding='utf8')
    module.journal_path=module.journal_path.parent/'blocked'/'journal.sqlite3'
    assert not module.host.menu.select('journal')
    assert module.host.menu.current_key==before and module.journal is None and module.journal_store is None
    assert module.host.menu.error.isVisible() and module.ocr.thread.isRunning()


@pytest.mark.menu_integration
def test_existing_shipping_backup_restore_does_not_include_or_replace_notebook(tmp_path):
    from shipping_store import ShippingStore,Shipment
    from work_journal.store import JournalStore
    from daily_backup import DailyBackups,restore_pair
    import zipfile
    path=tmp_path/'shipping.sqlite3';settings=tmp_path/'settings.ini'
    shipping=ShippingStore(path)
    saved=shipping.save(Shipment(customer='출고 백업 합성 거래처',shipping_company='jiwoo'))
    journal=JournalStore(tmp_path/'journal'/'notebook.sqlite3')
    try:
        journal.add_todo('별도 할 일');journal.add_entry('2020-02-29','별도 기록')
        snapshot=DailyBackups(path,tmp_path/'backups').manual(b'',settings_present=False)['path']
        with zipfile.ZipFile(snapshot) as z:assert set(z.namelist())=={'manifest.json','database.sqlite3','settings.ini'}
        shipping.save(Shipment(customer='복원으로 제외할 합성 출고',shipping_company='jiwoo'));shipping.close()
        before=journal.connection.serialize()
        restore_pair(path,settings,snapshot)
        assert journal.connection.serialize()==before
        reopened=ShippingStore(path)
        try:assert [r['id'] for r in reopened.list()]==[saved.id]
        finally:reopened.close()
        assert journal.todos()[0]['text']=='별도 할 일' and journal.entries('2020-02-29')[0]['text']=='별도 기록'
    finally:shipping.close();journal.close()
