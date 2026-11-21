import sys
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app import ReviewWindow

@pytest.fixture(scope='session')
def qapp():return QApplication.instance() or QApplication([])

@pytest.fixture
def window(qapp):
    w=ReviewWindow();w.resize(1920,1009);w.show();qapp.processEvents()
    yield w
    for page in w.controllers.values():
        for attr in ('dialog','editor'):
            dialog=getattr(page,attr,None)
            if dialog is not None and hasattr(dialog,'done'):dialog.done(0)
    w.hide();w.deleteLater();qapp.processEvents()

def test_fresh_launch_displays_home_instead_of_empty_placeholder(window):
    assert window.menu.current_key=='home'
    assert window.home.isVisible()
    assert len(window.home.open_buttons)==7

@pytest.mark.parametrize('key',['reference','pallets','closing','calendar','journal','ocr','settings'])
def test_all_modules_create_once_and_return(window,qapp,key):
    assert window.menu.select(key);qapp.processEvents()
    page=window.controllers[key];assert page.isVisible()
    assert window.menu.page(key).widget is page
    assert window.menu.select('home') and window.menu.select(key)
    assert window.controllers[key] is page
    assert window.menu.error.isHidden()

def test_module_adapters_do_not_share_fixtures(window):
    for key in ('reference','calendar','pallets','journal','settings','closing','ocr'):assert window.menu.select(key)
    assert window.controllers['reference'].ports.rows('customers')[0][0]
    assert len(window.controllers['calendar'].ports.events())==5
    assert len(window.controllers['pallets'].ports.aj_rows())>0
    assert window.controllers['journal'].ports.snapshot('2026-11-19').rows
    assert window.controllers['settings'].general.hotkey.text()=='Ctrl+F2'
    assert 'fixtures' not in sys.modules

def test_journal_dirty_navigation_cancel_save_and_return(window,qapp):
    assert window.menu.select('journal');p=window.controllers['journal']
    p.activity.comment.setPlainText('통합 합성 코멘트')
    assert not window.menu.select('settings');assert p.dialog is not None
    p.dialog.buttons['continue'].click();qapp.processEvents()
    assert window.menu.current_key=='journal' and p.comment_dirty
    assert not window.menu.select('settings');p.dialog.buttons['save'].click();qapp.processEvents()
    assert window.menu.current_key=='settings'
    assert window.menu.select('journal')
    assert p.activity.comment.toPlainText()=='통합 합성 코멘트' and not p.comment_dirty

def test_reference_unsaved_failure_blocks_cross_module(window,qapp):
    assert window.menu.select('reference');p=window.controllers['reference']
    assert p.show_screen('N20');p.editor.inputs['거래처명'].setText('통합 합성 거래처')
    p.ports.fail_save=True
    assert not window.menu.select('calendar');p.dialog.buttons['save'].click();qapp.processEvents()
    assert window.menu.current_key=='reference' and p.dirty
    assert p.editor.inputs['거래처명'].text()=='통합 합성 거래처'
    assert p.dialog.windowTitle()=='저장 실패'
    p.dialog.buttons['close'].click();qapp.processEvents()
    p.ports.fail_save=False
    assert not window.menu.select('calendar');p.dialog.buttons['save'].click();qapp.processEvents()
    assert window.menu.current_key=='calendar'

def test_settings_and_ocr_inputs_remain_distinct_without_persistence(window,qapp):
    window.menu.select('settings');s=window.controllers['settings'];s.general.hotkey.setText('합성 단축키 입력')
    s.user.inputs['표시 이름'].setText('통합 합성 사용자')
    window.menu.select('ocr');o=window.controllers['ocr'];o.show_screen('N23')
    o.review.inputs['하차지'].setText('통합 합성 하차지')
    window.menu.select('settings');assert s.general.hotkey.text()=='합성 단축키 입력'
    assert s.user.inputs['표시 이름'].text()=='통합 합성 사용자'
    window.menu.select('ocr');assert o.review.inputs['하차지'].text()=='통합 합성 하차지'
    assert 'ocr_runtime' not in sys.modules and 'desktop_composition' not in sys.modules

def test_settings_modal_prevents_cross_module_and_close(window,qapp):
    window.menu.select('settings');p=window.controllers['settings'];p.confirm_restore();qapp.processEvents()
    assert not window.menu.select('calendar');window.close();qapp.processEvents()
    assert window.isVisible() and window.menu.current_key=='settings'
    p.dialog.buttons['cancel'].click();qapp.processEvents();assert window.menu.select('calendar')

def test_close_protects_hidden_journal_draft(window,qapp):
    window.menu.select('journal');p=window.controllers['journal'];p.activity.comment.setPlainText('닫기 보호')
    window.close();qapp.processEvents();assert window.isVisible() and p.dialog is not None
    p.dialog.buttons['continue'].click();qapp.processEvents();assert window.isVisible() and p.comment_dirty
    window.close();qapp.processEvents();p.dialog.buttons['save'].click();qapp.processEvents()
    assert not window.isVisible() and not p.comment_dirty

def test_actual_sidebar_click_reaches_each_module(window,qapp):
    for index,spec in enumerate(window.menu.specs):
        control=window.menu.navigation.button(index)
        window.menu.sidebar_area.ensureWidgetVisible(control);qapp.processEvents()
        QTest.mouseClick(control,Qt.MouseButton.LeftButton);qapp.processEvents()
        assert window.menu.current_key==spec.key
        assert control.isChecked()
