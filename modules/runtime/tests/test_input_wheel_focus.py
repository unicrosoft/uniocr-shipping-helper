"""Common wheel policy reaches actual lazy module pages with synthetic DBs."""
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


@pytest.fixture(autouse=True)
def isolated_hotkey(monkeypatch):
    import ocr_runtime
    from hotkey_settings import hotkey_spec
    class Hotkey:
        def __init__(self,callback,sequence):self.spec=hotkey_spec(sequence);self.registered=False
        def close(self):self.registered=False
    monkeypatch.setattr(ocr_runtime,'GlobalCaptureHotkey',Hotkey)


def wheel(control):
    top=control.window();window=top.windowHandle()
    point=control.mapToGlobal(control.rect().center())
    event=QWheelEvent(QPointF(window.mapFromGlobal(point)),QPointF(point),
                      QPoint(),QPoint(0,-120),Qt.MouseButton.NoButton,
                      Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False)
    QApplication.sendEvent(window,event)


@pytest.mark.parametrize('theme',['dark','light'])
def test_actual_date_and_lazy_filter_controls_require_focus(qapp,assembled,theme):
    m=assembled();m.host.resize(1920,1080);m.host.show();m.host.activateWindow()
    m.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    qapp.processEvents();before=m.store.connection.serialize()
    settings=m.ocr.settings_store.path.read_bytes() if m.ocr.settings_store.path.exists() else None
    for page in ('shipping','calendar','pallets'):
        assert m.host.menu.select(page);qapp.processEvents()
        if page=='shipping':control,value=m.shipping.workspace.day,m.shipping.workspace.day.date
        elif page=='calendar':control,value=m.calendar.mode,m.calendar.mode.currentIndex
        else:
            m.pallets.tabs.setCurrentIndex(1);qapp.processEvents()
            control,value=m.pallets.movements.kind,m.pallets.movements.kind.currentIndex
        assert control.isVisible()
        m.host.theme_choice.setFocus();qapp.processEvents();initial=value()
        wheel(control);qapp.processEvents();assert value()==initial
        control.setFocus(Qt.FocusReason.TabFocusReason);qapp.processEvents()
        assert control.hasFocus()
        wheel(control);qapp.processEvents();assert value()!=initial
    assert m.store.connection.serialize()==before
    assert (m.ocr.settings_store.path.read_bytes() if m.ocr.settings_store.path.exists() else None)==settings


@pytest.mark.parametrize('theme',['dark','light'])
def test_customer_dialog_keeps_common_light_text_inside_actual_workspace(qapp,assembled,theme):
    import reference_ui
    from uni_ui.design import COLORS
    m=assembled();m.host.show();m.host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    assert m.host.menu.select('reference')
    d=reference_ui.ReferenceEditor(m.store,'customers',parent=m.reference)
    try:
        d.show();qapp.processEvents()
        assert d.field_labels['name'].palette().color(QPalette.ColorRole.WindowText).name()==COLORS['text'].lower()
        assert d.inputs['name'].palette().color(QPalette.ColorRole.Text).name()==COLORS['text'].lower()
        assert d.property('uniDesignDialogRoot')
    finally:d.done(0);d.deleteLater();qapp.processEvents()
