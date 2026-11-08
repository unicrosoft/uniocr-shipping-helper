"""QA-only keyboard readiness and observations; never logs field text or repairs Tab order."""
import time
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest


def snapshot(app,dialog,expected,stage):
    focus=app.focusWidget();active=app.activeWindow();modal=app.activeModalWidget()
    return {'stage':stage,'active_editor':active is dialog,'active_class':type(active).__name__ if active else None,
        'focus_class':type(focus).__name__ if focus else None,'focus_expected':focus is expected,
        'local_expected':dialog.focusWidget() is expected,'dialog_visible':dialog.isVisible(),
        'source_visible':expected.isVisible(),'source_enabled':expected.isEnabled(),
        'competing_modal':modal is not None and modal is not dialog}


def activate(dialog):
    dialog.raise_();dialog.activateWindow()


def prepare(app,dialog,source,observations,*,timeout_ms=1500):
    observations.append(snapshot(app,dialog,source,'readiness_before'))
    if not dialog.isVisible() or not source.isVisible() or not source.isEnabled():
        observations.append(snapshot(app,dialog,source,'readiness_failed'))
        raise AssertionError('Keyboard source must be visible and enabled before readiness')
    if app.activeModalWidget() not in (None,dialog):
        observations.append(snapshot(app,dialog,source,'readiness_failed'))
        raise AssertionError('Competing modal blocks keyboard readiness')
    activate(dialog);source.setFocus(Qt.FocusReason.OtherFocusReason)
    end=time.monotonic()+timeout_ms/1000
    while True:
        app.processEvents()
        if app.activeWindow() is dialog and app.focusWidget() is source:
            observations.append(snapshot(app,dialog,source,'ready'));return
        if time.monotonic()>=end:break
        QTest.qWait(10)
    observations.append(snapshot(app,dialog,source,'readiness_failed'))
    raise AssertionError('Editor keyboard not ready; no Tab key was sent')


def tab(app,dialog,expected,check,observations,label):
    observations.append(snapshot(app,dialog,expected,'tab_before'))
    source=app.focusWidget()
    if (app.activeWindow() is not dialog or source is None or not dialog.isAncestorOf(source)
            or app.activeModalWidget() not in (None,dialog)):
        raise AssertionError('Editor keyboard focus lost before Tab; no key was sent: '+label)
    QTest.keyClick(source,Qt.Key.Key_Tab)
    observations.append(snapshot(app,dialog,expected,'tab_after'))
    check(app.activeWindow() is dialog and app.focusWidget() is expected,label)
