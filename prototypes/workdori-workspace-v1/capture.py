"""Native Qt prototype checks and real rendered-window captures; synthetic data only."""
import json
import os
from pathlib import Path

from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest


def capture(app, window, output):
    root = Path(output).resolve()
    report = {'passed': False, 'synthetic_only': True, 'product_modules_connected': False,
              'business_database_used': False, 'qt_scale': os.environ.get('QT_SCALE_FACTOR', '1'),
              'checks': [], 'screens': [], 'errors': []}

    def check(ok, name):
        report['checks'].append({'name': name, 'passed': bool(ok)})
        if not ok: raise AssertionError(name)

    def settle():
        for _ in range(4): app.processEvents(); QTest.qWait(50)

    def click_tab(index):
        QTest.mouseClick(window.tabs, Qt.MouseButton.LeftButton, pos=window.tabs.tabRect(index).center()); settle()
        check(window.stack.currentIndex() == index, f'mouse tab {index} changes page')

    def save(name):
        settle()
        pix = window.grab()
        path = root/(name+'.png')
        check(pix.save(str(path)), 'capture '+name)
        report['screens'].append({'file': path.name, 'logical_size': [window.width(), window.height()],
            'pixel_size': [pix.width(), pix.height()], 'dpr': pix.devicePixelRatio(), 'maximized': window.isMaximized(),
            'theme': window.theme, 'tab': window.tabs.currentIndex()})

    try:
        root.mkdir(parents=True, exist_ok=False)
        check(app.platformName() == 'windows', 'native Windows Qt platform')
        check(window.tabs.count() == 3 and window.stack.count() == 3, 'exactly home shipping OCR tabs')
        check(not window.tabs.tabsClosable(), 'tab switching cannot close a module')
        ids = [id(window.stack.widget(i)) for i in range(3)]
        settle(); save('01-dark-home-normal')
        available = app.primaryScreen().availableGeometry()
        check(window.frameGeometry().width() <= available.width() and window.frameGeometry().height() <= available.height(), 'normal window fits current screen at selected scale')
        click_tab(1); save('02-dark-shipping-normal')
        window.shipping.more.setChecked(True)
        window.shipping.memo.setPlainText('합성 미저장 메모 · 탭을 바꿔도 유지')
        window.shipping.checks[3].setChecked(True)
        window.shipping.detail.verticalScrollBar().setValue(100)
        scroll = window.shipping.detail.verticalScrollBar().value()
        sizes = window.shipping.splitter.sizes()
        click_tab(2)
        window.ocr.pages.setCurrentIndex(1); window.ocr.zoom.setValue(140)
        cursor = window.ocr.preview.textCursor(); cursor.setPosition(0); cursor.setPosition(6, QTextCursor.MoveMode.KeepAnchor); window.ocr.preview.setTextCursor(cursor)
        selected = window.ocr.preview.textCursor().selectedText()
        click_tab(0); click_tab(1)
        check(window.shipping.memo.toPlainText() == '합성 미저장 메모 · 탭을 바꿔도 유지', 'unsaved synthetic memo survives tabs')
        check(window.shipping.list.currentRow() == 1 and window.shipping.checks[3].isChecked(), 'shipment selection and sample checkbox survive tabs')
        check(window.shipping.detail.verticalScrollBar().value() == scroll, 'detail scroll survives tabs')
        check(window.shipping.splitter.sizes() == sizes, 'splitter sizes survive tabs')
        click_tab(2)
        check(window.ocr.pages.currentIndex() == 1 and window.ocr.zoom.value() == 140, 'OCR page and zoom survive tabs')
        check(window.ocr.preview.textCursor().selectedText() == selected, 'OCR preview selection survives tabs')
        save('03-dark-ocr-normal')
        # Clicking the home shortcut repeatedly selects an existing singleton.
        for _ in range(3):
            window.tabs.setCurrentIndex(0); window.home.open_module.emit(1)
        check(ids == [id(window.stack.widget(i)) for i in range(3)] and window.stack.count() == 3, 'repeated open never creates duplicate modules')
        window.theme_choice.setCurrentIndex(1); settle()
        check(window.theme == 'light' and window.shipping.memo.toPlainText().startswith('합성'), 'theme switch retains RAM edits')
        window.shipping.more.setChecked(False); window.shipping.detail.verticalScrollBar().setValue(0)
        save('04-light-shipping-normal')
        window.tabs.setCurrentIndex(0); save('05-light-home-normal')
        window.theme_choice.setCurrentIndex(0); window.tabs.setCurrentIndex(1)
        window.showMaximized(); settle()
        check(window.isMaximized(), 'real maximize state')
        save('06-dark-shipping-maximized')
        window.showNormal(); window.resize(min(820, available.width()-32), max(480, min(640, available.height()-60))); settle(); save('06b-dark-shipping-compact')
        window.resize(640, 480); settle()
        check(window.size().width() == 640 and window.height() == 480, 'minimum 640x480 respected')
        for index, label in ((1, 'shipping'), (2, 'ocr'), (0, 'home')):
            window.tabs.setCurrentIndex(index); settle()
            check(all(window.tabs.rect().contains(window.tabs.tabRect(i)) for i in range(3)), 'all module tabs visible at narrow '+label)
            check(window.rect().contains(window.footer.geometry()), 'fixed status footer visible at narrow '+label)
            check(window.theme_choice.mapTo(window, QPoint(0, 0)).x()+window.theme_choice.width() <= window.width(), 'theme selector fits at narrow '+label)
            if index == 1:
                check(window.shipping.detail.viewport().width() >= 250, 'shipping detail independently scrolls at narrow width')
                check(window.shipping.detail.horizontalScrollBar().maximum() == 0, 'no horizontal shipping overflow')
            save('07-dark-'+label+'-narrow')
        window.theme_choice.setCurrentIndex(1); window.tabs.setCurrentIndex(1); save('08-light-shipping-narrow')
        # A frozen verifier can start in the background. Window-scoped shortcuts
        # must be tested with the real window active, just as during human input.
        window.raise_(); window.activateWindow()
        check(QTest.qWaitForWindowActive(window, 2000), 'window is active before keyboard shortcut')
        QTest.keyClick(window, Qt.Key.Key_3, Qt.KeyboardModifier.ControlModifier); settle()
        check(window.tabs.currentIndex() == 2, 'Ctrl+3 changes module without losing state')
        check(window.ocr.pages.currentIndex() == 1, 'OCR sample page remains after resize and theme')
        report['passed'] = True
    except Exception as exc:
        report['errors'].append(type(exc).__name__+': '+str(exc))
    finally:
        if root.is_dir(): (root/'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': report['passed'], 'checks': len(report['checks']), 'errors': report['errors'], 'output': str(root)}, ensure_ascii=False), flush=True)
        window.close(); app.exit(0 if report['passed'] else 1)
