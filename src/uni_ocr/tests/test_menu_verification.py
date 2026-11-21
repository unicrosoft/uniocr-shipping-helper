"""Synthetic slow-menu verification must observe visibility, not a 20ms guess."""
import time
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QToolButton,QMenu
from test_app import qapp

def test_delayed_menu_keeps_real_action_validation(qapp,monkeypatch):
    import menu_verification as helper
    control=QToolButton();control.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    menu=QMenu(control);action=menu.addAction('합성 항목');control.setMenu(menu);control.show();qapp.processEvents()
    triggered=[];action.triggered.connect(lambda:triggered.append(True))
    # The popup is real, but arrives after the former fixed 20ms callback.
    monkeypatch.setattr(helper.QTest,'mouseMove',lambda *a,**k:None)
    monkeypatch.setattr(helper.QTest,'mouseClick',lambda *a,**k:QTimer.singleShot(120,lambda:menu.popup(control.mapToGlobal(control.rect().bottomLeft()))))
    try:
        helper.choose_action(qapp,control,action)
        assert triggered==[True] and not menu.isVisible()
    finally:menu.close();control.close();control.deleteLater();qapp.processEvents()

def test_missing_menu_times_out_without_triggering(qapp,monkeypatch):
    import menu_verification as helper
    control=QToolButton();control.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    menu=QMenu(control);action=menu.addAction('합성 항목');control.setMenu(menu);control.show();qapp.processEvents()
    monkeypatch.setattr(helper.QTest,'mouseMove',lambda *a,**k:None)
    monkeypatch.setattr(helper.QTest,'mouseClick',lambda *a,**k:None)
    try:
        start=time.monotonic()
        with pytest.raises(AssertionError,match='verification timeout'):helper.choose_action(qapp,control,action,timeout_ms=60)
        assert time.monotonic()-start<1
    finally:control.close();control.deleteLater();qapp.processEvents()
