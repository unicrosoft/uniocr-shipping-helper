"""Explicit clipboard QA using synthetic pixels and real Windows clipboard input."""
from pathlib import Path
import time
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from core import Word
from capture_verification import fixture_image
from clipboard_image import image_from_clipboard


def set_fixture_image(application,image,timeout=1):
    """QA input preparation only: require exact pixels despite a busy clipboard."""
    expected=image.convertToFormat(QImage.Format.Format_RGBA8888)
    deadline=time.monotonic()+timeout
    while True:
        application.clipboard().setImage(image)
        application.processEvents()
        actual=application.clipboard().image()
        if not actual.isNull() and actual.convertToFormat(QImage.Format.Format_RGBA8888)==expected:return
        if time.monotonic()>=deadline:raise AssertionError('합성 클립보드 이미지를 정확히 준비하지 못했습니다.')
        time.sleep(.02)


def capture_copy_checks(window,application,wait,check,root,settle):
    fixture=fixture_image((901,401))
    window.capture_window_state=window.windowState()
    window.capture_completed(fixture,'')
    wait(lambda:not window.busy);settle()
    copied=image_from_clipboard(application.clipboard())
    check(copied.size==fixture.size and copied.tobytes()==fixture.tobytes(),
          'RC2 capture copies odd-width native image without DPI scaling')
    check('캡처 이미지 복사 완료' in window.status.text(),'RC2 copy notice survives completed OCR')
    window.paste_image();wait(lambda:not window.busy);settle()
    check(window.worker.source_image.tobytes()==fixture.tobytes() and application.clipboard().mimeData().hasImage(),
          'RC2 capture image can be pasted into existing memory OCR flow')
    index=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
    window.view.select([index])
    QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:application.clipboard().text()=='Hello')
    check(not application.clipboard().mimeData().hasImage() and window.preview.toPlainText()=='Hello',
          'RC2 explicit Ctrl+C replaces image with original text')


def clipboard_checks(window,application,wait,check,root):
    window.reopen_window()
    application.processEvents()
    view=window.view
    fixture=fixture_image((900,400))
    qimage=QImage(fixture.tobytes(),900,400,2700,QImage.Format.Format_RGB888).copy()
    qimage.setDevicePixelRatio(2)
    set_fixture_image(application,qimage)
    application.processEvents()
    before={str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()}
    view.setFocus()
    QTest.keyClick(view,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:not window.busy and window.path=='클립보드 이미지 (메모리)')
    check(window.page_count==1 and window.worker.source_image.size==(900,400),'Ctrl+V imports native-size clipboard pixels as one memory page')
    check(window.worker.source_image.tobytes()==fixture.tobytes(),'clipboard RGB pixels and OCR source match without DPI scaling')
    check(window.file_label.text()=='클립보드 이미지 (메모리)','clipboard document is labelled distinctly from screen capture')
    words=[w.text for w in view.words]
    check(all(token in words for token in ['한국어','화면','캡처','Hello','world','123']),'clipboard image runs existing Korean English OCR')
    check(all(0<=x<=900 and 0<=y<=400 for word in view.words for x,y in word.polygon),'clipboard OCR word polygons match image-pixel coordinates')
    check(application.clipboard().mimeData().hasImage(),'import reads without replacing the clipboard image')
    check(before=={str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()},'clipboard import creates no image or document files')
    hello=next(i for i,w in enumerate(view.words) if w.text=='Hello')
    point=view.mapFromScene(view.polygons[hello].boundingRect().center())
    QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,pos=point)
    wait(lambda:application.clipboard().text()=='Hello')
    check('복사했습니다' in window.status.text(),'clipboard OCR double-click copies original text with notice')
    indices=[i for i,w in enumerate(view.words) if w.text in {'Hello','world','123'}]
    rect=view.polygons[indices[0]].boundingRect().united(view.polygons[indices[-1]].boundingRect()).adjusted(-3,-3,3,3)
    QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(rect.topLeft()))
    QTest.mouseMove(view.viewport(),view.mapFromScene(rect.bottomRight()),delay=30)
    QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(rect.bottomRight()))
    QTest.keyClick(view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:application.clipboard().text()=='Hello world 123')
    check(view.selected_text()=='Hello world 123','clipboard image supports drag selection and Ctrl+C original copy')
    window.grab().save(str(root/'clipboard-paste.png'))
    view.replace_words([Word('12s4',((10,10),(100,10),(100,60),(10,60)),0,0,.95)])
    window.set_numeric_compare_mode(True)
    window.start_region((0,0,110,70))
    check(window.numeric_original.toPlainText()=='12s4' and window.numeric_corrected.toPlainText()=='1254','clipboard page supports existing numeric original-versus-candidate dialog')
    QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
    wait(lambda:application.clipboard().text()=='1254')
    QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:application.clipboard().text()=='12s4')
    check(view.words[0].text=='12s4','numeric comparison and Ctrl+C preserve raw OCR after clipboard import')
    window.numeric_dialog.reject()
    application.processEvents()
    state=(window.path,window.worker.document,tuple(view.words),set(view.selected),view.transform())
    application.clipboard().setText('synthetic text only')
    application.processEvents()
    QTest.keyClick(view,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
    application.processEvents()
    check(state==(window.path,window.worker.document,tuple(view.words),set(view.selected),view.transform()),'text-only Ctrl+V preserves document OCR selection and zoom')
    check(application.clipboard().text()=='synthetic text only','text-only paste never modifies clipboard text')
    transparent=QImage(101,37,QImage.Format.Format_RGBA8888)
    transparent.fill(0)
    set_fixture_image(application,transparent)
    application.processEvents()
    imported=image_from_clipboard(application.clipboard())
    check(imported.size==(101,37) and imported.getpixel((0,0))==(255,255,255),'transparent clipboard pixels are composed on white without changing size')
    window.paste_image()
    wait(lambda:not window.busy)
    check(window.worker.source_image.size==(101,37) and not view.words,'repeated paste replaces only the memory document on OCR success')
    window.rotate_current()
    wait(lambda:not window.busy)
    check(window.worker.page_image.size==(37,101),'clipboard page retains rotation and re-recognition support')
