from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QWidget
from uni_ui.window import ModuleWindow, WindowEvents


def test_native_window_routes_close_without_discarding_page(qapp):
    allow = [False]
    events = WindowEvents(close=lambda event: event.accept() if allow[0] else event.ignore())
    host = ModuleWindow(events)
    page = QWidget()
    host.setCentralWidget(page)
    host.show()
    try:
        assert not host.close() and host.centralWidget() is page
        allow[0] = True
        assert host.close()
    finally:
        host.deleteLater()


def test_window_and_child_fonts_use_shared_properties(qapp, monkeypatch):
    from dataclasses import replace
    from PySide6.QtWidgets import QLabel
    import uni_ui.window as window
    monkeypatch.setattr(window, 'DEFAULT_THEME', replace(window.DEFAULT_THEME, font_family='Arial'))
    host = window.ModuleWindow()
    child = QLabel('shared font', host)
    assert host.font().family() == child.font().family() == 'Arial'
    host.deleteLater()
