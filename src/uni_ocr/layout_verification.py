"""Opt-in DPI-process and compact-window QA, using synthetic documents only."""
import hashlib
import json
import os
from pathlib import Path
import time
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def run(destination):
    from app import MainWindow
    from hotkey_settings import HotkeySettings
    from startup_verification import isolated_startup
    from smoke import create_fixtures
    from core import Word
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=False)
    create_fixtures(root)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(HotkeySettings(root/'settings.ini'), enable_tray=False, startup_manager=isolated_startup())
    report = {'passed': False, 'checks': [], 'scale_requested': os.environ.get('QT_SCALE_FACTOR','1'),
              'screen_ratio': window.screen().devicePixelRatio(), 'sizes': []}

    def check(condition, label):
        if not condition:
            raise AssertionError(label)
        report['checks'].append(label)

    def wait(predicate):
        deadline = time.monotonic()+90
        while time.monotonic()<deadline:
            app.processEvents()
            if predicate():
                return
            time.sleep(.02)
        raise TimeoutError('layout verification timed out')

    def settle():
        for _ in range(15):
            app.processEvents()
            time.sleep(.005)

    try:
        window.show()
        settle()
        available = window.screen().availableGeometry()
        check(window.width() <= available.width() and window.height() <= available.height()-20,
              'initial window fits available logical screen')
        before = hashlib.sha256((root/'scanned.pdf').read_bytes()).hexdigest()
        window.start(str(root/'scanned.pdf'),0)
        wait(lambda:not window.busy)
        check({'한국어','Hello','world','123'}.issubset(w.text for w in window.view.words),
              'actual Korean English OCR works in scaled process')
        window.documents.add_paths([str(root/'sample.png')])
        window.file_label.setText('긴 파일명과 공백 '*60+'.pdf')
        for width,height in [(1120,820),(720,500),(600,420)]:
            # Requested large logical windows must fit the test display too.
            size = (min(width,available.width()-24),min(height,available.height()-48))
            window.resize(*size)
            window.status.setText('파일을 열지 못했습니다. 기존 작업은 유지됩니다. 위치와 접근 권한을 확인한 뒤 다시 시도해 주세요.')
            settle()
            viewport = window.view.viewport()
            check(window.width()==size[0] and window.height()==size[1], f'{size} no forced window expansion')
            check(viewport.width()>=250 and viewport.height()>=70,f'{size} document viewport remains usable')
            check(window.file_label.text()==window.file_label.toolTip(), f'{size} full filename retained in tooltip')
            for widget in [window.file_label,window.hint,window.preview,window.copy_button,window.status]:
                check(window.rect().contains(QRect(widget.mapTo(window,QPoint()),widget.size())),
                      f'{size} {widget.metaObject().className()} within window')
            check(all(item.geometry().right()<window.tool_panel.content.width()
                      for item in window.tool_panel.flow.items), f'{size} no horizontal tool clipping')
            required = {window.open_button,window.capture_button,window.region_button,
                        window.numeric_button,window.rotate_button,window.review_toggle}
            window.open_button.setFocus()
            settle()
            seen = set()
            for _ in range(80):
                focused=app.focusWidget()
                if focused in required:
                    seen.add(focused)
                    rect=QRect(focused.mapTo(window.tool_panel.viewport(),QPoint()),focused.size())
                    check(window.tool_panel.viewport().rect().contains(rect), f'{size} Tab reveals {focused.text()}')
                if seen==required:
                    break
                QTest.keyClick(window,Qt.Key.Key_Tab)
                settle()
            check(seen==required,f'{size} all key tools reachable by Tab')
            window.view.fit_page()
            index=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
            point=window.view.mapFromScene(window.view.polygons[index].boundingRect().center())
            QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
            wait(lambda:app.clipboard().text()=='Hello')
            check(window.preview.toPlainText()=='Hello', f'{size} double click copies original and updates preview')
            QTest.keyClick(window,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            wait(lambda:app.clipboard().text()=='Hello')
            check(window.view.words[index].text=='Hello',f'{size} Ctrl+C preserves raw OCR')
            window.open_settings()
            settle()
            check(window.settings_dialog.width()<=available.width() and window.settings_dialog.height()<=available.height()-20,
                  f'{size} settings fits scaled screen')
            check(window.settings_dialog.rect().contains(QRect(window.shortcut_save_button.mapTo(window.settings_dialog,QPoint()),window.shortcut_save_button.size())),
                  f'{size} settings save button accessible')
            window.settings_dialog.reject()
            settle()
            report['sizes'].append({'requested':[width,height], 'logical':list(size),
                                    'viewport':[viewport.width(),viewport.height()],
                                    'tool_scroll_maximum':window.tool_panel.verticalScrollBar().maximum()})
            window.grab().save(str(root/f'window-{width}x{height}.png'))
        window.view.replace_words([Word('12s4',((100,100),(300,100),(300,160),(100,160)),0,0,.9)])
        window.view.select([0])
        window.tool_panel.ensureWidgetVisible(window.numeric_button)
        settle()
        QTest.mouseClick(window.numeric_button,Qt.MouseButton.LeftButton)
        check('숫자 비교 모드' in window.hint.text(),'persistent numeric mode hint')
        window.compare_numeric_region((90,90,310,170))
        settle()
        check(window.numeric_dialog.width()<=available.width() and window.numeric_dialog.height()<=available.height()-20,
              'numeric comparison fits scaled screen')
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        wait(lambda:app.clipboard().text()=='1254')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        wait(lambda:app.clipboard().text()=='12s4')
        check(window.view.words[0].text=='12s4','candidate copy and dialog Ctrl+C leave raw OCR untouched')
        window.numeric_dialog.grab().save(str(root/'numeric-dialog.png'))
        window.numeric_dialog.reject()
        settle()
        window.tool_panel.ensureWidgetVisible(window.region_button)
        settle()
        QTest.mouseClick(window.region_button,Qt.MouseButton.LeftButton)
        check('영역 재인식 모드' in window.hint.text(),'persistent region mode hint')
        QTest.keyClick(window,Qt.Key.Key_Escape)
        settle()
        check(not window.view.region_mode and '원본 선택 모드' in window.hint.text(),'Escape restores original selection mode')
        check(hashlib.sha256((root/'scanned.pdf').read_bytes()).hexdigest()==before,'source PDF unchanged')
        from review_verification import review_checks
        review_checks(window, app, wait, check, root, settle)
        from region_comparison_verification import comparison_checks
        comparison_checks(window, app, wait, check, root, settle)
        from difference_verification import difference_checks
        difference_checks(window, app, wait, check, root, settle)
        from clipboard_verification import capture_copy_checks
        capture_copy_checks(window, app, wait, check, root, settle)
        report['passed']=True
    except Exception as exc:
        report['error']=type(exc).__name__+': '+str(exc)
        window.grab().save(str(root/'failure.png'))
    finally:
        if window.region_dialog is not None:
            window.region_dialog.reject()
        if window.settings_dialog is not None:
            window.settings_dialog.reject()
        if window.numeric_dialog is not None:
            window.numeric_dialog.reject()
        window.request_exit()
        wait(lambda:not window.thread.isRunning())
        (root/'layout-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return 0 if report['passed'] else 1
