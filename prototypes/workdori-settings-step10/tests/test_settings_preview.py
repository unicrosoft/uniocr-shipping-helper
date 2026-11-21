from pathlib import Path
from dataclasses import replace,FrozenInstanceError
import json
import pytest
from PySide6.QtCore import Qt,QCoreApplication,QEvent
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QLabel,QLineEdit,QPushButton,QCheckBox,QPlainTextEdit,QFileDialog
from PySide6.QtTest import QTest


def contract():return json.loads((Path(__file__).parent/'fixtures/original-contract.json').read_text(encoding='utf-8'))
def current(view,code):return {'N26':view.general,'N27':view.user,'N28':view.backup}[code]
def assert_prompt(d,expected):
    assert d.windowTitle()==expected['title'] and d.message.text()==expected['body']
    assert [(k,b.text()) for k,b in d.buttons.items()]==[tuple(a) for a in expected['actions']]


@pytest.mark.parametrize('code',['N26','N27','N28'])
def test_original_tabs_values_text_and_action_contract(page,qapp,code):
    assert page.show_screen(code);qapp.processEvents();p=current(page,code);c=contract()[code]
    assert [page.tabs.tabText(i) for i in range(3)]==c['tabs']
    assert [(b.text(),b.isEnabled()) for b in p.findChildren(QPushButton)]==[tuple(x) for x in c['buttons']]
    assert [l.text() for l in p.findChildren(QLabel)]==c['labels']
    assert [f.text() for f in p.findChildren(QLineEdit)]==c['inputs']
    assert [(f.text(),f.isChecked()) for f in p.findChildren(QCheckBox)]==[tuple(x) for x in c['checks']]
    assert [f.toPlainText() for f in p.findChildren(QPlainTextEdit)]==c['texts']
    if code=='N28':assert [p.selector.itemText(i) for i in range(p.selector.count())]==c['scenes']


def test_general_preview_save_only_changes_notice_and_preserves_free_input(page,qapp):
    g=page.general;initial=page.values;g.startup.setChecked(True);g.hotkey.setText('잘못된 단축키도 실제로 등록하지 않음')
    g.save.click();assert g.notice.text()==contract()['N26']['saved_notice']
    assert g.startup.isChecked() and g.hotkey.text()=='잘못된 단축키도 실제로 등록하지 않음' and page.values==initial
    page.show_screen('N27');page.show_screen('N26');assert g.startup.isChecked() and g.hotkey.text().startswith('잘못된')


@pytest.mark.parametrize('action,key',[('cancel','cancel_dialog'),('save','save_dialog')])
def test_user_cancel_and_save_are_original_notices_not_reset_or_real_writes(page,qapp,action,key):
    page.show_screen('N27');u=page.user;u.inputs['표시 이름'].setText('수정한 합성 이름');u.inputs['사용자 ID'].setText('합성 ID 수정')
    getattr(u,action).click();qapp.processEvents();assert_prompt(page.dialog,contract()['N27'][key])
    page.dialog.buttons['close'].click();qapp.processEvents()
    assert page.dialog is None and u.inputs['표시 이름'].text()=='수정한 합성 이름' and u.inputs['사용자 ID'].text()=='합성 ID 수정'
    assert page.values.user_fields[0][1]=='김업무 · 합성 사용자'


def test_create_backup_changes_preview_notice_without_mutating_other_inputs(page):
    page.show_screen('N28');page.general.hotkey.setText('보존할 입력');page.user.inputs['표시 이름'].setText('보존할 이름')
    before=page.values;page.backup.create.click()
    assert page.backup.notice.text()==contract()['N28']['backup_notice'] and page.values==before
    assert page.general.hotkey.text()=='보존할 입력' and page.user.inputs['표시 이름'].text()=='보존할 이름'


@pytest.mark.parametrize('index,key',[(0,'valid_check'),(1,'invalid_check')])
def test_normal_and_damaged_integrity_messages_do_not_change_scene_or_details(page,qapp,index,key):
    page.show_screen('N28');b=page.backup;b.selector.setCurrentIndex(index);before=(b.detail.toPlainText(),b.coverage.toPlainText(),page.values)
    b.check.click();assert_prompt(page.dialog,contract()['N28'][key]);QTest.keyClick(page.dialog,Qt.Key.Key_Escape);qapp.processEvents()
    assert page.dialog is None and b.selector.currentIndex()==index and (b.detail.toPlainText(),b.coverage.toPlainText(),page.values)==before


@pytest.mark.parametrize('cancel',['button','escape','x'])
def test_restore_confirmation_cancel_paths_preserve_inputs_and_no_result(page,qapp,cancel):
    page.show_screen('N28');page.general.startup.setChecked(True);page.user.inputs['표시 이름'].setText('유지할 합성 입력');b=page.backup
    b.restore.click();d=page.dialog;assert_prompt(d,contract()['N28']['valid_restore'])
    if cancel=='button':d.buttons['cancel'].click()
    elif cancel=='escape':QTest.keyClick(d,Qt.Key.Key_Escape)
    else:d.findChild(QPushButton,'closeDialog').click()
    qapp.processEvents();assert page.dialog is None and page.general.startup.isChecked() and page.user.inputs['표시 이름'].text()=='유지할 합성 입력'
    assert b.notice.text()=='백업 파일은 생성하지 않습니다.' and b.selector.currentIndex()==0


def test_explicit_restore_preview_only_shows_original_result_notice(page,qapp):
    page.show_screen('N28');before=page.values;page.backup.restore.click();page.dialog.buttons['confirm'].click();qapp.processEvents()
    assert_prompt(page.dialog,contract()['N28']['restore_result'])
    assert '실제 복원은 실행하지 않았습니다.' in page.dialog.message.text() and page.values==before
    page.dialog.buttons['close'].click();qapp.processEvents();assert page.dialog is None


def test_damaged_scene_has_no_restore_confirmation_or_confirm_button(page,qapp):
    page.show_screen('N28');page.backup.selector.setCurrentIndex(1);page.backup.restore.click();qapp.processEvents()
    assert_prompt(page.dialog,contract()['N28']['invalid_restore'])
    assert set(page.dialog.buttons)=={'close'} and page.current_code=='N28'


def test_modal_duplicate_and_programmatic_navigation_cannot_change_owned_view(page,qapp):
    page.show_screen('N28');page.backup.restore.click();d=page.dialog;page.check_backup();page.confirm_restore()
    assert page.dialog is d and not page.show_screen('N26')
    page.tabs.setCurrentIndex(0);assert page.tabs.currentIndex()==2 and page.current_code=='N28'
    d.buttons['cancel'].click();qapp.processEvents();assert page.show_screen('N26')


def test_callbacks_do_not_invoke_settings_or_file_apis(page,qapp,monkeypatch):
    from PySide6 import QtCore
    def forbidden(*_):raise AssertionError('Preview reached an actual system API')
    monkeypatch.setattr(QtCore,'QSettings',forbidden);monkeypatch.setattr(QFileDialog,'getOpenFileName',forbidden);monkeypatch.setattr(QFileDialog,'getExistingDirectory',forbidden)
    page.general.save.click();page.show_screen('N27');page.user.save.click();page.dialog.buttons['close'].click();qapp.processEvents()
    page.show_screen('N28');page.backup.create.click();page.backup.check.click();page.dialog.buttons['close'].click();qapp.processEvents()
    page.backup.restore.click();page.dialog.buttons['confirm'].click();qapp.processEvents();assert page.dialog is not None


def test_same_widgets_inputs_survive_and_text_selection_follows_original_qt_focus(page,qapp):
    h=page.general.hotkey;h.setFocus();qapp.processEvents();h.setText('Ctrl+Alt+F9');h.setSelection(0,4)
    assert h.hasFocus() and h.selectedText()=='Ctrl'
    u=page.user.inputs['표시 이름'];u.setText('입력 유지')
    for _ in range(6):page.show_screen('N27');page.show_screen('N28');page.show_screen('N26')
    qapp.processEvents();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    assert page.general.hotkey is h and h.text()=='Ctrl+Alt+F9' and u.text()=='입력 유지'
    # Reproduced in the original whole prototype too: Qt clears a focused
    # line edit's text selection when its containing tab is hidden/shown.
    assert (h.selectionStart(),h.selectedText())==(-1,'')
    assert len(page.findChildren(QLineEdit))==3 and len(page.findChildren(QPushButton))==6


def test_long_user_text_keyboard_tab_and_plain_readonly_details(page,qapp):
    page.show_screen('N27');u=page.user;name=u.inputs['표시 이름'];identity=u.inputs['사용자 ID'];name.setFocus();qapp.processEvents()
    QTest.keyClick(name,Qt.Key.Key_Tab);assert identity.hasFocus()
    text='합성 이름 한글 English 123 <b>원문</b> '*60;name.setText(text)
    assert name.text()==text and name.toolTip()==text
    page.show_screen('N28');assert page.backup.coverage.isReadOnly() and page.backup.detail.isReadOnly()


@pytest.mark.parametrize('code',['N26','N27','N28'])
def test_fonts_action_heights_and_bottom_controls_in_viewport(page,qapp,code):
    page.show_screen(code);qapp.processEvents();p=current(page,code)
    for b in p.findChildren(QPushButton):
        assert b.height()>=48 and b.isVisibleTo(p)
        assert b.mapTo(page,b.rect().bottomRight()).y()<page.height()
    for f in p.findChildren(QLineEdit):assert f.font().family()=='Pretendard' and f.font().pixelSize()==18 and f.height()>=48
    if code=='N28':assert abs(p.backup.width()/p.restore_panel.width()-1)<.01


def test_absent_scenes_cannot_be_treated_as_verified_backup(qapp):
    from settings_preview_ui import SettingsPreviewWorkspace
    from fixtures import synthetic_values
    v=SettingsPreviewWorkspace(replace(synthetic_values(),backup_scenes=()));v.show();qapp.processEvents()
    try:
        assert v.backup.selected_scene() is None and not v.backup.check.isEnabled() and not v.backup.restore.isEnabled()
        v.check_backup();v.confirm_restore();assert v.dialog is None
    finally:v.hide();v.deleteLater();qapp.processEvents()


def test_canned_outcome_is_explicit_not_guessed_from_label(qapp):
    from settings_preview_ui import SettingsPreviewWorkspace,BackupScene
    from fixtures import synthetic_values
    v=SettingsPreviewWorkspace(replace(synthetic_values(),backup_scenes=(BackupScene('정상처럼 보이는 이름',False),)));v.show();qapp.processEvents()
    try:
        v.confirm_restore();assert_prompt(v.dialog,contract()['N28']['invalid_restore'])
    finally:
        if v.dialog is not None:v.dialog.done(0)
        v.hide();v.deleteLater();qapp.processEvents()


def test_preview_values_frozen_and_global_font_palette_unchanged(qapp):
    from settings_preview_ui import SettingsPreviewWorkspace
    from fixtures import synthetic_values
    values=synthetic_values();palette=QPalette(qapp.palette());font=qapp.font().toString();v=SettingsPreviewWorkspace(values)
    try:
        with pytest.raises(FrozenInstanceError):values.hotkey='overwrite'
        assert qapp.palette()==palette and qapp.font().toString()==font
    finally:v.deleteLater();qapp.processEvents()


def test_real_preview_window_selector_modal_close_and_new_instance_reset(qapp):
    from app import PreviewWindow
    w=PreviewWindow();w.resize(1920,1009);w.show();qapp.processEvents();v=w.page
    try:
        w.selector.setCurrentIndex(2);assert v.current_code=='N28';v.backup.restore.click();w.close();assert w.isVisible()
        w.selector.setCurrentIndex(0);assert w.selector.currentData()=='N28' and v.current_code=='N28'
        v.dialog.buttons['cancel'].click();qapp.processEvents();v.general.startup.setChecked(True);v.general.hotkey.setText('시연 수정')
        assert w.size().toTuple()==(1920,1009)
        other=PreviewWindow()
        try:assert not other.page.general.startup.isChecked() and other.page.general.hotkey.text()=='Ctrl+F2'
        finally:other.deleteLater()
        w.close();assert not w.isVisible()
    finally:
        if v.dialog is not None:v.dialog.done(0)
        w.hide();w.deleteLater();qapp.processEvents()
