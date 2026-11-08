"""Opt-in capture QA. Only synthetic fixture screens may be saved by this module."""
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import time
from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from screen_capture import WindowsCapture, bounding_box
from clipboard_image import image_from_clipboard


def fixture_image(size):
    image=Image.new('RGB',size,'white')
    draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',40)
    draw.text((100,110),'한국어 화면 캡처',font=font,fill='black')
    draw.text((100,180),'Hello world 123',font=font,fill='black')
    draw.rectangle((80,80,83,83),fill=(17,89,163))
    draw.rectangle((799,299,802,302),fill=(173,61,19))
    return image


class FixturePanel(QWidget):
    def __init__(self,screen,monitor):
        super().__init__(None,Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.Tool)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        l,t,r,b=monitor.bounds
        image=fixture_image((r-l,b-t))
        self.image=QImage(image.tobytes(),image.width,image.height,image.width*3,QImage.Format.Format_RGB888).copy()
        self.setWindowTitle('UniOCR synthetic capture test')

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.drawImage(self.rect(),self.image)


def fixture_main(destination):
    application=QApplication([])
    backend=WindowsCapture()
    monitors=backend.monitors()
    by_name={m.name:m for m in monitors}
    panels=[]
    for screen in application.screens():
        panel=FixturePanel(screen,by_name[backend.screen_name(screen)])
        panel.show()
        panel.raise_()
        panels.append(panel)
    panels[0].activateWindow()
    application.processEvents()
    Path(destination,'ready.json').write_text(json.dumps({'pid':__import__('os').getpid(),'hwnd':int(panels[0].winId()),
        'monitors':[{'name':m.name,'bounds':m.bounds} for m in monitors],
        'screens':[{'name':s.name(),'ratio':s.devicePixelRatio()} for s in application.screens()]}),encoding='utf-8')
    # Prevent a failed diagnostic parent from leaving screens covered indefinitely.
    from PySide6.QtCore import QTimer
    timer=QTimer()
    timer.timeout.connect(lambda:application.quit() if Path(destination,'stop').exists() else None)
    timer.start(100)
    QTimer.singleShot(180000,application.quit)
    return application.exec()


def capture_overlay(window,wait):
    if window.capture_session is None:
        raise AssertionError('Capture QA request did not start.')
    wait(lambda:window.capture_session is None or bool(window.capture_session.overlays))
    if window.capture_session is None:
        raise AssertionError('Capture preparation ended before overlays: '+window.status.text())
    return window.capture_session


def capture_checks(window,application,wait,check,root, *, close_for_hotkey=False):
    """Actual GDI, per-screen overlays, physical drags and a foreign-process hotkey."""
    from screen_capture import crop_selection
    backend=WindowsCapture()
    monitors=backend.monitors()
    destination=root/'capture-fixture'
    destination.mkdir()
    command=([sys.executable,'--capture-fixture',str(destination)] if getattr(sys,'frozen',False)
             else [sys.executable,str(Path(__file__).resolve()),'--fixture',str(destination)])
    process=subprocess.Popen(command,creationflags=subprocess.CREATE_NO_WINDOW)
    old_cursor=backend.cursor()
    user=ctypes.WinDLL('user32',use_last_error=True)
    user.SetPhysicalCursorPos.argtypes=[ctypes.c_int,ctypes.c_int]
    user.SetPhysicalCursorPos.restype=ctypes.c_int
    user.keybd_event.argtypes=[ctypes.c_ubyte,ctypes.c_ubyte,ctypes.c_ulong,ctypes.c_size_t]
    user.keybd_event.restype=None
    user.mouse_event.argtypes=[ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_size_t]
    user.mouse_event.restype=None
    user.SetForegroundWindow.argtypes=[ctypes.c_void_p]
    user.SetForegroundWindow.restype=ctypes.c_int
    user.GetForegroundWindow.restype=ctypes.c_void_p
    user.GetWindowThreadProcessId.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_ulong)]
    from qa_capture_input import CaptureTestInput
    driver=CaptureTestInput(user,backend.cursor,application.processEvents,wait)
    metadata={}
    try:
        wait(lambda:(destination/'ready.json').exists() or process.poll() is not None)
        assert process.poll() is None,'synthetic fixture startup failed'
        metadata=json.loads((destination/'ready.json').read_text(encoding='utf-8'))
        assert metadata['pid']!=__import__('os').getpid(),'fixture must be a separate process'
        time.sleep(.2)
        def state():
            return (window.path,window.current_page,window.page_count,tuple(window.view.words),
                    set(window.view.selected),window.view.transform(),window.region_undo,
                    window.rotation,dict(window.page_rotations),dict(window.orientation_states),
                    window.worker.document,window.worker.source_image,window.worker.page_image)
        def drag(session,monitor,start,end):
            driver.drag(session,start,end)
        window.view.select([0] if window.view.words else [])
        window.view.zoom(1.2)
        original=state()
        for kind in ['escape','right','empty','display-change']:
            sentinel=QImage(17,9,QImage.Format.Format_RGB888)
            sentinel.fill(Qt.GlobalColor.red)
            application.clipboard().setImage(sentinel)
            window.begin_capture()
            session=capture_overlay(window,wait)
            check(not window.isVisible(),'capture '+kind+' hides UniOCR before overlay')
            if kind=='escape':
                QTest.keyClick(session.overlays[0],Qt.Key.Key_Escape)
            elif kind=='right':
                QTest.mouseClick(session.overlays[0],Qt.MouseButton.RightButton)
            elif kind=='display-change':
                session.display_changed()
            else:
                monitor=monitors[0]
                point=(monitor.bounds[0]+100,monitor.bounds[1]+100)
                drag(session,monitor,point,point)
            wait(lambda:window.capture_session is None)
            check(state()==original and window.isVisible(),'capture '+kind+' preserves document words selection zoom and worker')
            check(application.clipboard().image().convertToFormat(QImage.Format.Format_RGB888)==sentinel,
                  'capture '+kind+' preserves previous clipboard image')
        for index,monitor in enumerate(monitors):
            # Exercise the actual button and its hide delay, once on every attached screen.
            QTest.mouseClick(window.capture_button,Qt.MouseButton.LeftButton)
            session=capture_overlay(window,wait)
            l,t,r,b=monitor.bounds
            box=(l+80,t+80,l+800,t+300)
            expected=crop_selection(session.image,session.bounds,box)
            check(expected.size==(720,220) and expected.getpixel((0,0))==(17,89,163),f'monitor {index} native pixel size and marker')
            drag(session,monitor,box[:2],box[2:])
            wait(lambda:not window.busy and window.capture_session is None)
            actual=window.worker.source_image
            check(actual.size==expected.size and actual.tobytes()==expected.tobytes(),f'monitor {index} captured pixels unchanged through worker')
            copied=image_from_clipboard(application.clipboard())
            check(copied.size==expected.size and copied.tobytes()==expected.tobytes(),f'monitor {index} capture copies native pixels to clipboard')
            check(all(bytes(application.clipboard().mimeData().data(f'application/x-qt-windows-mime;value="{name}"'))==b'\0\0\0\0'
                      for name in ['CanUploadToCloudClipboard','CanIncludeInClipboardHistory']),
                  f'monitor {index} capture clipboard retains cloud and history opt-outs')
            words=[w.text for w in window.view.words]
            check(all(w in words for w in ['한국어','화면','캡처','Hello','world','123']),f'monitor {index} capture runs existing Korean English OCR')
            hello=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
            pos=window.view.mapFromScene(window.view.polygons[hello].boundingRect().center())
            QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=pos)
            wait(lambda:application.clipboard().text()=='Hello')
            window.copy_text('sentinel')
            wait(lambda:application.clipboard().text()=='sentinel')
            QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            wait(lambda:application.clipboard().text()=='Hello')
            check(window.page_count==1 and window.rotation==0 and window.isVisible(),f'monitor {index} single-page capture restores main window and original copy')
            check(all(0<=x<=720 and 0<=y<=220 for word in window.view.words for x,y in word.polygon),f'monitor {index} OCR polygons use captured image coordinates')
            indices=[i for i,w in enumerate(window.view.words) if w.text in {'Hello','world','123'}]
            rect=window.view.polygons[indices[0]].boundingRect().united(window.view.polygons[indices[-1]].boundingRect()).adjusted(-3,-3,3,3)
            QTest.mousePress(window.view.viewport(),Qt.MouseButton.LeftButton,pos=window.view.mapFromScene(rect.topLeft()))
            QTest.mouseMove(window.view.viewport(),window.view.mapFromScene(rect.bottomRight()),delay=30)
            QTest.mouseRelease(window.view.viewport(),Qt.MouseButton.LeftButton,pos=window.view.mapFromScene(rect.bottomRight()))
            QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            wait(lambda:application.clipboard().text()=='Hello world 123')
            check(window.view.selected_text()=='Hello world 123',f'monitor {index} captured words support drag selection and Ctrl+C')
            window.view.select([i for i,w in enumerate(window.view.words) if w.text=='123'])
            rectangle=window.view.polygons[next(iter(window.view.selected))].boundingRect().adjusted(-2,-2,2,2)
            window.set_numeric_compare_mode(True)
            window.start_region((rectangle.left(),rectangle.top(),rectangle.right(),rectangle.bottom()))
            check(window.numeric_dialog is not None and window.numeric_original.toPlainText()=='123',f'monitor {index} numeric comparison remains available')
            window.numeric_dialog.reject()
            application.processEvents()
        # The current PC can have a real negative desktop origin and monitor seams.
        ordered=sorted(monitors,key=lambda m:m.bounds[0])
        adjacent=next(((a,b) for a,b in zip(ordered,ordered[1:])
                       if a.bounds[2]==b.bounds[0] and min(a.bounds[3],b.bounds[3])-max(a.bounds[1],b.bounds[1])>100),None)
        if adjacent:
            a,b=adjacent
            y=max(a.bounds[1],b.bounds[1])+30
            box=(a.bounds[2]-30,y,b.bounds[0]+30,y+50)
            window.begin_capture()
            session=capture_overlay(window,wait)
            expected=crop_selection(session.image,session.bounds,box)
            drag(session,a,box[:2],box[2:])
            wait(lambda:not window.busy and window.capture_session is None)
            check(window.worker.source_image.size==(60,50) and window.worker.source_image.tobytes()==expected.tobytes(),'cross-monitor physical drag retains both sides of seam')
            check(image_from_clipboard(application.clipboard()).tobytes()==expected.tobytes(),'cross-monitor clipboard retains both sides of captured seam')
        # The configured native chord must reach UniOCR from the fixture process.
        shortcut=window.capture_sequence
        check(window.capture_hotkey.registered,shortcut+' global registration succeeds')
        if close_for_hotkey:
            window.close()
            check(not window.isVisible() and window.thread.isRunning() and window.capture_hotkey.registered,'window close keeps tray process worker and configured hotkey alive')
        else:
            window.hide()
        user.SetForegroundWindow(metadata['hwnd'])
        application.processEvents()
        # Windows can reject programmatic foreground activation. A real click on
        # our synthetic panel establishes foreground without changing OS policy.
        l,t,_,_=monitors[0].bounds
        driver.click((l+50,t+500))
        foreground_pid=ctypes.c_ulong()
        def fixture_is_foreground():
            user.GetWindowThreadProcessId(user.GetForegroundWindow(),ctypes.byref(foreground_pid))
            return foreground_pid.value==metadata['pid']
        wait(fixture_is_foreground)
        check(fixture_is_foreground(),'global hotkey test foreground is independent synthetic program')
        modifiers=[key for flag,key in [(1,0x12),(2,0x11),(4,0x10),(8,0x5B)] if window.capture_hotkey.spec.modifiers & flag]
        for key in modifiers:
            user.keybd_event(key,0,0,0)
        key=window.capture_hotkey.spec.virtual_key
        user.keybd_event(key,0,0,0)
        user.keybd_event(key,0,2,0)
        for key in reversed(modifiers):
            user.keybd_event(key,0,2,0)
        wait(lambda:window.capture_session is not None and bool(window.capture_session.overlays))
        check(not window.isVisible(),'native global '+shortcut+' opens capture while UniOCR is hidden')
        # Confirm the foreground window belongs to the independently running fixture.
        # The native hotkey was sent with our own window hidden; no app shortcut can fire.
        QTest.keyClick(window.capture_session.overlays[0],Qt.Key.Key_Escape)
        wait(lambda:window.capture_session is None)
        check(window.isVisible(),'global capture cancellation restores main window')
        window.start(None,0)
        wait(lambda:not window.busy)
        check(window.page_count==1 and window.worker.document.path=='화면 캡처 (메모리)','memory capture can be re-recognized without files')
        return {'monitors':metadata['monitors'],'screens':metadata['screens'],
                'cross_monitor_tested':bool(adjacent),'mixed_dpi_hardware_tested':len(set(s['ratio'] for s in metadata['screens']))>1}
    finally:
        primary_error=sys.exception()
        if window.capture_session is not None:
            window.capture_session.finish(None,'검증 종료')
        restore_error=None
        try:driver.move(old_cursor,'restore_cursor')
        except Exception as exc:restore_error=exc
        (destination/'stop').touch()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=5)
        (root/'capture-input.json').write_text(json.dumps({'events':driver.events},ensure_ascii=False,indent=2),encoding='utf-8')
        if restore_error is not None and primary_error is None:raise restore_error


if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--fixture':
    sys.exit(fixture_main(sys.argv[2]))
