"""Actual settings/backup presentation over explicit synthetic storage only."""
import pytest
from PySide6.QtCore import Qt,QPoint,QRect,QTimer
from PySide6.QtGui import QPalette,QKeySequence,QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QPushButton,QWidget,QScrollArea
from conftest import wait
import _uni_ui_library
from uni_ui.design import Prompt
from uni_ui.design.theme import COLORS as C
from uni_ui.design.tables import STATUS_ROLE


@pytest.fixture(autouse=True)
def no_native_hotkey_writes(monkeypatch):
    import ocr_runtime
    from hotkey_settings import hotkey_spec
    class Hotkey:
        def __init__(self,callback,sequence):self.spec=hotkey_spec(sequence);self.registered=True
        def close(self):self.registered=False
    monkeypatch.setattr(ocr_runtime,'GlobalCaptureHotkey',Hotkey)


def settle(app):
    for _ in range(4):app.processEvents();QTest.qWait(15)


def visible_inside(root,widget):
    return widget.isVisible() and root.rect().contains(QRect(widget.mapTo(root,QPoint()),widget.size()))


def answer(app,call,choice):
    timer=QTimer();timer.setInterval(10);seen=[];errors=[]
    def tick():
        d=QApplication.activeModalWidget()
        if not isinstance(d,Prompt):return
        timer.stop();seen.append(True)
        try:
            assert list(d.buttons)==['confirm','cancel']
            assert d.buttons['cancel'].text()=='취소' and d.buttons['cancel'].isDefault()
            assert d.message.font().pixelSize()==20 and d.title_label.font().pixelSize()==24
            if choice=='escape':QTest.keyClick(d,Qt.Key.Key_Escape)
            elif choice=='enter':QTest.keyClick(d,Qt.Key.Key_Return)
            elif choice=='close':d.findChild(QPushButton,'closeDialog').click()
            else:d.buttons[choice].click()
        except Exception as exc:errors.append(exc);d.reject()
    timer.timeout.connect(tick);timer.start()
    watchdog=QTimer();watchdog.setSingleShot(True)
    def timeout():
        errors.append(AssertionError('No common confirmation'))
        d=QApplication.activeModalWidget()
        if d is not None:d.reject()
    watchdog.timeout.connect(timeout);watchdog.start(6000)
    try:result=call()
    finally:timer.stop();watchdog.stop()
    assert seen and not errors,errors
    return result


@pytest.mark.parametrize('theme',['dark','light'])
def test_actual_settings_explicit_design_preserves_global_and_unrelated_dialog(qapp,assembled,theme):
    m=assembled();m.host.show();m.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    palette=QPalette(qapp.palette());font=QFont(qapp.font());outside=QDialog();old=outside.styleSheet()
    settings=m.ocr.settings_store.path.read_bytes() if m.ocr.settings_store.path.exists() else None
    db=m.store.connection.serialize();m.ocr.open_settings();settle(qapp);d=m.ocr.settings_dialog
    try:
        assert d.property('uniDesignDialogRoot') and d.property('settingsBackupDesign')
        assert d.palette().color(QPalette.ColorRole.Window).name()==C['canvas'].lower()
        assert m.ocr.shortcut_editor.font().pixelSize()==18 and m.ocr.shortcut_editor.height()==48
        assert m.ocr.shortcut_save_button.height()>=48
        assert qapp.palette()==palette and qapp.font()==font and outside.styleSheet()==old
        assert m.store.connection.serialize()==db
        assert (m.ocr.settings_store.path.read_bytes() if m.ocr.settings_store.path.exists() else None)==settings
    finally:d.reject();outside.deleteLater()


def test_settings_keyboard_duplicate_reopen_preserves_unsaved_draft_until_explicit_save(qapp,assembled):
    m=assembled();m.host.show();assert m.host.menu.select('ocr')
    m.ocr.open_settings();d=m.ocr.settings_dialog;settle(qapp)
    m.ocr.shortcut_editor.setFocus();QTest.keyClick(m.ocr.shortcut_editor,Qt.Key.Key_F8,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
    QTest.qWait(1100);settle(qapp)
    candidate=m.ocr.shortcut_editor.keySequence();assert candidate==QKeySequence('Ctrl+Shift+F8')
    m.ocr.open_settings();m.ocr.reopen_window();settle(qapp)
    assert m.ocr.settings_dialog is d and m.ocr.shortcut_editor.keySequence()==candidate
    assert not m.host.menu.select('calendar')
    m.ocr.shortcut_save_button.click();settle(qapp)
    assert m.ocr.settings_dialog is None and m.ocr.settings_store.load()[0]=='Ctrl+Shift+F8'
    m.ocr.open_settings();assert m.ocr.shortcut_editor.keySequence()==candidate
    d=m.ocr.settings_dialog;m.ocr.shortcut_default_button.click();assert m.ocr.shortcut_editor.keySequence()==QKeySequence('Ctrl+F2')
    QTest.keyClick(d,Qt.Key.Key_Escape);settle(qapp)
    assert m.ocr.settings_store.load()[0]=='Ctrl+Shift+F8'


def test_settings_save_failure_retains_input_previous_shortcut_and_allows_retry(qapp,assembled,monkeypatch):
    from hotkey_settings import SettingsError
    m=assembled();m.host.show();m.ocr.open_settings();d=m.ocr.settings_dialog
    old=m.ocr.capture_hotkey;original=m.ocr.settings_store.save
    m.ocr.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F8'))
    def fail(*_):raise SettingsError('합성 저장 실패 · 기존 설정 유지')
    monkeypatch.setattr(m.ocr.settings_store,'save',fail);m.ocr.shortcut_save_button.click();settle(qapp)
    assert m.ocr.settings_dialog is d and old.registered and m.ocr.capture_hotkey is old
    assert m.ocr.shortcut_editor.keySequence()==QKeySequence('Ctrl+Shift+F8') and '합성 저장 실패' in m.ocr.shortcut_notice.text()
    monkeypatch.setattr(m.ocr.settings_store,'save',original);m.ocr.shortcut_save_button.click();settle(qapp)
    assert m.ocr.settings_dialog is None and m.ocr.settings_store.load()[0]=='Ctrl+Shift+F8'


@pytest.mark.parametrize('size',[(720,760),(640,480)])
def test_settings_long_notice_scrolls_while_save_cancel_stay_accessible(qapp,assembled,size):
    m=assembled();m.host.show();m.ocr.open_settings();d=m.ocr.settings_dialog
    m.ocr.shortcut_notice.setText('설정 저장 실패. 기존 설정과 입력은 유지합니다. '*35)
    d.resize(*size);settle(qapp)
    assert (d.width(),d.height())==size
    for b in (m.ocr.shortcut_save_button,*[b for b in d.findChildren(QPushButton) if b.text()=='취소']):
        assert visible_inside(d,b) and b.height()>=48
    notice=m.ocr.shortcut_notice
    assert notice.height()>=notice.heightForWidth(notice.width())
    if size==(640,480):assert d.design_scroll.verticalScrollBar().maximum()>0
    d.design_scroll.ensureWidgetVisible(m.ocr.shortcut_notice);settle(qapp)
    assert '입력은 유지' in m.ocr.shortcut_notice.text()
    d.reject()


@pytest.mark.parametrize('mode',['ocr','shipping'])
def test_standalone_settings_keep_previous_presentation_and_save_contract(qapp,assembled,mode):
    m=assembled(mode);m.host.show();m.ocr.open_settings();d=m.ocr.settings_dialog
    assert not d.property('settingsBackupDesign') and not d.property('uniDesignDialogRoot')
    assert m.ocr.shortcut_editor.font().pixelSize()!=18
    m.ocr.shortcut_save_button.click();assert m.ocr.settings_dialog is None
    assert m.ocr.settings_store.load()[0]=='Ctrl+F2'


@pytest.mark.parametrize('theme',['dark','light'])
def test_backup_design_selected_row_and_existing_point_data_keep_meaning(qapp,assembled,theme):
    from PySide6.QtWidgets import QStyleOptionViewItem
    m=assembled();m.host.show();m.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog;d.list.setCurrentRow(0);settle(qapp)
    assert d.property('uniDesignDialogRoot') and d.palette().color(QPalette.ColorRole.Window).name()==C['canvas'].lower()
    image=d.grab().toImage()
    body=d.findChild(QWidget,'ownedDialogForm')
    gap=body.layout().itemAt(0).layout().geometry().bottom()+4
    point=body.mapTo(d,QPoint(4,gap))
    assert d.rect().contains(point) and image.pixelColor(point).name()==C['canvas'].lower()
    assert d.manual.font().pixelSize()==18 and d.manual.height()>=48
    before=d.list.item(0).data(Qt.ItemDataRole.UserRole);assert before['valid']
    index=d.list.model().index(0,0);delegate=d.list.itemDelegate();option=QStyleOptionViewItem();option.initFrom(d.list)
    normal=delegate.sizeHint(option,index);selected=delegate.paint_font(option,True)
    assert selected.weight()==QFont.Weight.DemiBold and delegate.paint_font(option,False).weight()==QFont.Weight.Normal
    assert delegate.colors(index,True)[0]==C['selected']
    c.points.append(dict(path=str(m.store.path.parent/'bad.zip'),valid=False,created_at='',day='',purpose='',files={},legacy=False))
    c.changed.emit();d.list.setCurrentRow(1);settle(qapp)
    bad=d.list.model().index(1,0);assert bad.data(STATUS_ROLE)=='danger' and not d.restore.isEnabled()
    assert delegate.colors(bad,True)[0]==C['danger_bg'] and normal==delegate.sizeHint(option,index)
    d.list.setCurrentRow(0);assert d.list.item(0).data(Qt.ItemDataRole.UserRole)==before
    d.reject()


@pytest.mark.parametrize('choice',['cancel','escape','enter','close'])
def test_backup_unsaved_settings_cancel_keeps_current_input(qapp,assembled,choice):
    m=assembled();m.host.show();c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog
    original=c.settings.load();d.path.setText(str(m.store.path.parent/'unsaved-backups'));d.days.setValue(22)
    answer(qapp,d.reject,choice);settle(qapp)
    assert d.isVisible() and d.dirty() and c.settings.load()==original and d.days.value()==22
    d.path.setText(original['path']);d.days.setValue(original['days']);d.reject()


def test_backup_explicit_discard_and_error_retry_do_not_claim_success(qapp,assembled,monkeypatch):
    from hotkey_settings import SettingsError
    m=assembled();m.host.show();c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog
    original=c.settings.load();save=c.settings.save;target=str(m.store.path.parent/'new-common')
    d.path.setText(target);d.days.setValue(20)
    def fail(*_):raise SettingsError('합성 백업 설정 저장 실패')
    monkeypatch.setattr(c.settings,'save',fail);d.save.click()
    assert d.dirty() and '실패' in d.message.text() and c.settings.load()==original
    d.manual.click();assert not c.busy and '먼저 확인' in d.message.text()
    monkeypatch.setattr(c.settings,'save',save);d.save.click()
    assert not d.dirty() and c.settings.load()['path']==target
    d.days.setValue(21);answer(qapp,d.reject,'confirm');settle(qapp)
    assert c.dialog is None and c.settings.load()['days']==20


@pytest.mark.parametrize('size',[(980,740),(640,480)])
def test_backup_long_detail_independent_scroll_and_bottom_actions_fit(qapp,assembled,size):
    m=assembled();m.host.show();c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog;d.list.setCurrentRow(0)
    d.detail.setText(d.detail.text()+'\n긴 포함 자료와 복원 범위 '*100);d.resize(*size);settle(qapp)
    assert (d.width(),d.height())==size
    for b in (d.retry,d.refresh,d.recovery,d.restore,d.close_button):assert visible_inside(d,b) and b.height()>=48
    assert d.detail_scroll.verticalScrollBar().maximum()>0
    scroll=d.findChildren(QScrollArea)[0]
    scroll.ensureWidgetVisible(d.list);settle(qapp)
    assert d.list.isVisible() and d.restore.isEnabled()
    d.reject()


def test_backup_restore_confirmation_cancel_does_not_schedule_or_close_anything(qapp,assembled):
    m=assembled();m.host.show();c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog;d.list.setCurrentRow(0)
    before=m.store.connection.serialize();answer(qapp,d.restore_selected,'cancel');settle(qapp)
    assert c.pending_restore is None and not m.ocr.closing and d.isVisible()
    assert m.store.connection.serialize()==before
    d.reject()


def test_long_backup_approval_scrolls_without_changing_text_or_actions(qapp):
    from PySide6.QtWidgets import QWidget,QApplication
    from PySide6.QtCore import QTimer
    from settings_backup_design import ask
    parent=QWidget();parent.setProperty('settingsBackupDesign',True)
    text='복원 영향과 현재 기록 보존 안내\n'*180;errors=[];seen=[]
    def inspect():
        d=QApplication.activeModalWidget();seen.append(d)
        try:
            qapp.processEvents()
            assert d.screen().availableGeometry().contains(d.frameGeometry()),(d.screen().availableGeometry().getRect(),d.frameGeometry().getRect())
            assert d.message.text()==text and d.approval_body.toPlainText()==text
            assert d.approval_body.verticalScrollBar().maximum()>0
            assert list(d.buttons)==['confirm','cancel']
            assert d.buttons['confirm'].text()=='복원 준비' and d.buttons['cancel'].text()=='취소'
            assert d.buttons['cancel'].isDefault()
            for b in d.buttons.values():assert d.screen().availableGeometry().contains(b.mapToGlobal(b.rect().center()))
        except Exception as exc:errors.append(exc)
        finally:d.buttons['cancel'].click()
    QTimer.singleShot(0,inspect)
    assert not ask(parent,'백업 시점으로 복원',text,'복원 준비') and seen
    assert not errors,errors
