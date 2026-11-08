"""In-memory Windows capture, native-pixel selection and a scoped global hotkey."""
import ctypes
from ctypes import wintypes as W
from contextlib import contextmanager
from dataclasses import dataclass
import sys
import itertools

from PIL import Image
from PySide6.QtCore import QObject, Signal, Qt, QRectF, QTimer, QAbstractNativeEventFilter
from PySide6.QtGui import QImage, QPixmap, QPainter, QColor, QPen, QWindow
from PySide6.QtWidgets import QApplication, QWidget
from core import DocumentError
from hotkey_settings import hotkey_spec, DEFAULT_CAPTURE_SHORTCUT


@dataclass(frozen=True)
class Monitor:
    name: str
    bounds: tuple  # Native desktop pixels: left, top, right, bottom (exclusive).


def bounding_box(monitors):
    if not monitors:
        raise DocumentError('캡처할 화면을 찾지 못했습니다. 기존 작업은 유지됩니다.')
    return (min(m.bounds[0] for m in monitors), min(m.bounds[1] for m in monitors),
            max(m.bounds[2] for m in monitors), max(m.bounds[3] for m in monitors))


def selection_box(start, end, bounds):
    left,top,right,bottom=bounds
    box=(max(left,min(start[0],end[0])), max(top,min(start[1],end[1])),
         min(right,max(start[0],end[0])), min(bottom,max(start[1],end[1])))
    return box if box[2]>box[0] and box[3]>box[1] else None


def native_to_local(box, monitor, width, height):
    """Only the overlay uses logical coordinates. OCR/cropping never resample."""
    l,t,r,b=monitor.bounds
    return QRectF((box[0]-l)*width/(r-l),(box[1]-t)*height/(b-t),
                  (box[2]-box[0])*width/(r-l),(box[3]-box[1])*height/(b-t))


def crop_selection(image, bounds, box):
    if selection_box(box[:2],box[2:],bounds)!=box:
        raise DocumentError('캡처 영역이 화면 밖에 있습니다. 다시 지정해 주세요.')
    l,t,_,_=bounds
    return image.crop((box[0]-l,box[1]-t,box[2]-l,box[3]-t))


class MemoryDocument:
    """The existing worker document contract, without a file or downsampling."""
    path='화면 캡처 (메모리)'
    count=1

    def __init__(self,image,name=None):
        if not isinstance(image,Image.Image) or min(image.size)<=0:
            raise DocumentError('캡처 이미지를 읽지 못했습니다. 기존 작업은 유지됩니다.')
        self.image=image.convert('RGB')
        if name is not None:
            self.path=name

    def render(self,index):
        if index!=0 or self.image is None:
            raise DocumentError('캡처 이미지를 다시 가져와 주세요.')
        return self.image

    def close(self):
        self.image=None


class MONITORINFOEX(ctypes.Structure):
    _fields_=[('cbSize',W.DWORD),('rcMonitor',W.RECT),('rcWork',W.RECT),
              ('dwFlags',W.DWORD),('szDevice',W.WCHAR*32)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_=[('biSize',W.DWORD),('biWidth',W.LONG),('biHeight',W.LONG),
              ('biPlanes',W.WORD),('biBitCount',W.WORD),('biCompression',W.DWORD),
              ('biSizeImage',W.DWORD),('biXPelsPerMeter',W.LONG),('biYPelsPerMeter',W.LONG),
              ('biClrUsed',W.DWORD),('biClrImportant',W.DWORD)]


class WindowsCapture:
    def __init__(self):
        if sys.platform!='win32':
            raise DocumentError('화면 캡처는 Windows에서 사용할 수 있습니다.')
        self.user=ctypes.WinDLL('user32',use_last_error=True)
        self.gdi=ctypes.WinDLL('gdi32',use_last_error=True)
        self.callback_type=ctypes.WINFUNCTYPE(W.BOOL,W.HMONITOR,W.HDC,ctypes.POINTER(W.RECT),W.LPARAM)
        signatures=[
            (self.user,'SetThreadDpiAwarenessContext',[W.HANDLE],W.HANDLE),
            (self.user,'EnumDisplayMonitors',[W.HDC,ctypes.POINTER(W.RECT),self.callback_type,W.LPARAM],W.BOOL),
            (self.user,'GetMonitorInfoW',[W.HMONITOR,ctypes.POINTER(MONITORINFOEX)],W.BOOL),
            (self.user,'MonitorFromWindow',[W.HWND,W.DWORD],W.HMONITOR),
            (self.user,'GetPhysicalCursorPos',[ctypes.POINTER(W.POINT)],W.BOOL),
            (self.user,'GetDC',[W.HWND],W.HDC),(self.user,'ReleaseDC',[W.HWND,W.HDC],ctypes.c_int),
            (self.gdi,'CreateCompatibleDC',[W.HDC],W.HDC),
            (self.gdi,'CreateCompatibleBitmap',[W.HDC,ctypes.c_int,ctypes.c_int],W.HBITMAP),
            (self.gdi,'SelectObject',[W.HDC,W.HANDLE],W.HANDLE),
            (self.gdi,'BitBlt',[W.HDC,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,W.HDC,ctypes.c_int,ctypes.c_int,W.DWORD],W.BOOL),
            (self.gdi,'GetDIBits',[W.HDC,W.HBITMAP,W.UINT,W.UINT,W.LPVOID,ctypes.POINTER(BITMAPINFOHEADER),W.UINT],ctypes.c_int),
            (self.gdi,'DeleteObject',[W.HANDLE],W.BOOL),(self.gdi,'DeleteDC',[W.HDC],W.BOOL)]
        for library,name,args,result in signatures:
            function=getattr(library,name)
            function.argtypes=args
            function.restype=result

    @contextmanager
    def physical_coordinates(self):
        old=self.user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        if not old:
            raise DocumentError('화면 배율 정보를 확인하지 못했습니다. 기존 작업은 유지됩니다.')
        try:
            yield
        finally:
            self.user.SetThreadDpiAwarenessContext(old)

    def monitors(self):
        monitors=[]
        failed=[]
        def visit(handle,dc,rect,data):
            info=MONITORINFOEX()
            info.cbSize=ctypes.sizeof(info)
            if not self.user.GetMonitorInfoW(handle,ctypes.byref(info)):
                failed.append(True)
                return False
            r=info.rcMonitor
            monitors.append(Monitor(info.szDevice,(r.left,r.top,r.right,r.bottom)))
            return True
        callback=self.callback_type(visit)
        with self.physical_coordinates():
            ok=self.user.EnumDisplayMonitors(None,None,callback,0)
        if not ok or failed or not monitors:
            raise DocumentError('화면 정보를 읽지 못했습니다. 기존 작업은 유지됩니다.')
        return tuple(sorted(monitors,key=lambda m:m.name))

    def screen_name(self,screen):
        # Qt may expose a friendly monitor name, not the GDI device name.
        # Ask Windows about a hidden native window assigned to that QScreen.
        probe=QWindow()
        probe.setScreen(screen)
        probe.setPosition(screen.geometry().center())
        probe.create()
        try:
            handle=self.user.MonitorFromWindow(int(probe.winId()),2)
            info=MONITORINFOEX()
            info.cbSize=ctypes.sizeof(info)
            if not handle or not self.user.GetMonitorInfoW(handle,ctypes.byref(info)):
                raise DocumentError('화면 좌표를 확인하지 못했습니다. 다시 캡처해 주세요.')
            return info.szDevice
        finally:
            probe.destroy()

    def cursor(self):
        point=W.POINT()
        if not self.user.GetPhysicalCursorPos(ctypes.byref(point)):
            raise DocumentError('마우스 위치를 읽지 못했습니다. 다시 캡처해 주세요.')
        return point.x,point.y

    def snapshot(self,bounds):
        left,top,right,bottom=bounds
        width,height=right-left,bottom-top
        dc=memory=bitmap=old=None
        with self.physical_coordinates():
            try:
                dc=self.user.GetDC(None)
                if not dc:
                    raise OSError('GetDC')
                memory=self.gdi.CreateCompatibleDC(dc)
                bitmap=self.gdi.CreateCompatibleBitmap(dc,width,height)
                if not memory or not bitmap:
                    raise OSError('bitmap')
                old=self.gdi.SelectObject(memory,bitmap)
                if not old or old==ctypes.c_void_p(-1).value:
                    old=None
                    raise OSError('SelectObject')
                if not self.gdi.BitBlt(memory,0,0,width,height,dc,left,top,0x40CC0020):
                    raise OSError('BitBlt')
                self.gdi.SelectObject(memory,old)
                old=None  # GetDIBits requires the bitmap deselected from its DC.
                info=BITMAPINFOHEADER()
                info.biSize=ctypes.sizeof(info)
                info.biWidth,info.biHeight,info.biPlanes,info.biBitCount=width,-height,1,32
                buffer=ctypes.create_string_buffer(width*height*4)
                if self.gdi.GetDIBits(dc,bitmap,0,height,buffer,ctypes.byref(info),0)!=height:
                    raise OSError('GetDIBits')
                return Image.frombytes('RGB',(width,height),buffer.raw,'raw','BGRX')
            finally:
                if old:
                    self.gdi.SelectObject(memory,old)
                if bitmap:
                    self.gdi.DeleteObject(bitmap)
                if memory:
                    self.gdi.DeleteDC(memory)
                if dc:
                    self.user.ReleaseDC(None,dc)


class CaptureOverlay(QWidget):
    def __init__(self,session,screen,monitor):
        super().__init__(None,Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.Tool)
        self.session,self.monitor=session,monitor
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowTitle('유니 OCR 화면 캡처 · Esc / 우클릭 취소')
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        piece=crop_selection(session.image,session.bounds,monitor.bounds)
        data=piece.tobytes()
        self.background=QPixmap.fromImage(QImage(data,piece.width,piece.height,piece.width*3,QImage.Format.Format_RGB888).copy())

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.drawPixmap(self.rect(),self.background)
        painter.fillRect(self.rect(),QColor(0,0,0,100))
        if self.session.start is not None and self.session.end is not None:
            box=selection_box(self.session.start,self.session.end,self.session.bounds)
            if box:
                rect=native_to_local(box,self.monitor,self.width(),self.height())
                painter.save()
                painter.setClipRect(rect)
                painter.drawPixmap(self.rect(),self.background)
                painter.restore()
                painter.setPen(QPen(QColor('#38bdf8'),2))
                painter.drawRect(rect)
        painter.setPen(QColor('white'))
        painter.fillRect(12,12,min(self.width()-24,480),42,QColor(0,0,0,190))
        painter.drawText(24,38,'드래그하여 캡처 · Esc 또는 우클릭으로 취소')

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.RightButton:
            self.session.finish(None,'화면 캡처를 취소했습니다. 기존 작업은 유지됩니다.')
        elif event.button()==Qt.MouseButton.LeftButton:
            self.session.pointer('press',self)

    def mouseMoveEvent(self,event):
        if self.session.start is not None:
            self.session.pointer('move',self)

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.session.start is not None:
            self.session.pointer('release',self)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:
            self.session.finish(None,'화면 캡처를 취소했습니다. 기존 작업은 유지됩니다.')
        else:
            super().keyPressEvent(event)

    def closeEvent(self,event):
        if not self.session.finished:
            self.session.finish(None,'화면 캡처를 취소했습니다. 기존 작업은 유지됩니다.')
        event.accept()


class CaptureSession(QObject):
    completed=Signal(object,str)

    def __init__(self,parent=None,backend=None):
        super().__init__(parent)
        self.backend=backend or WindowsCapture()
        self.overlays=[]
        self.connections=[]
        self.image=None
        self.start=self.end=None
        self.finished=False

    def begin(self):
        if self.finished:
            return
        try:
            self.monitors=self.backend.monitors()
            self.bounds=bounding_box(self.monitors)
            screens={self.backend.screen_name(s).casefold():s for s in QApplication.screens()}
            if set(screens)!=set(m.name.casefold() for m in self.monitors):
                raise DocumentError('화면 구성이 변경되었습니다. 다시 캡처해 주세요.')
            self.image=self.backend.snapshot(self.bounds)
            if self.image.size!=(self.bounds[2]-self.bounds[0],self.bounds[3]-self.bounds[1]):
                raise DocumentError('캡처 크기와 화면 좌표가 맞지 않습니다. 기존 작업은 유지됩니다.')
            for monitor in self.monitors:
                screen=screens[monitor.name.casefold()]
                self.overlays.append(CaptureOverlay(self,screen,monitor))
                for signal in (screen.geometryChanged,screen.logicalDotsPerInchChanged):
                    signal.connect(self.display_changed)
                    self.connections.append(signal)
            for signal in (QApplication.instance().screenAdded,QApplication.instance().screenRemoved):
                signal.connect(self.display_changed)
                self.connections.append(signal)
            for overlay in self.overlays:
                overlay.show()
                overlay.raise_()
            self.overlays[0].activateWindow()
            self.overlays[0].setFocus()
        except Exception as exc:
            message=str(exc) if isinstance(exc,DocumentError) else '화면을 캡처하지 못했습니다. 화면 접근 권한과 메모리를 확인해 주세요. 기존 작업은 유지됩니다.'
            self.finish(None,message)

    def display_changed(self,*args):
        self.finish(None,'화면 구성이나 배율이 변경되어 캡처를 취소했습니다. 다시 시도해 주세요. 기존 작업은 유지됩니다.')

    def pointer(self,phase,overlay):
        if self.finished:
            return
        try:
            position=self.backend.cursor()
            if phase=='press':
                self.start=position
                overlay.grabMouse()  # Keep a drag across monitor boundaries.
            self.end=position
            if phase=='release':
                box=selection_box(self.start,self.end,self.bounds)
                if not box:
                    self.finish(None,'선택 영역이 없어 캡처를 취소했습니다. 기존 작업은 유지됩니다.')
                elif self.backend.monitors()!=self.monitors:
                    self.display_changed()
                else:
                    self.finish(crop_selection(self.image,self.bounds,box),'')
            else:
                for item in self.overlays:
                    item.update()
        except Exception:
            self.finish(None,'캡처 영역을 읽지 못했습니다. 다시 시도해 주세요. 기존 작업은 유지됩니다.')

    def finish(self,image,message):
        if self.finished:
            return
        self.finished=True
        for signal in self.connections:
            signal.disconnect(self.display_changed)
        self.connections.clear()
        for overlay in self.overlays:
            if QWidget.mouseGrabber() is overlay:
                overlay.releaseMouse()
            overlay.close()
        self.overlays.clear()
        self.image=None
        self.completed.emit(image,message)
        self.deleteLater()


class GlobalCaptureHotkey(QAbstractNativeEventFilter):
    """No keyboard hook, polling or elevation: one Windows registered hotkey."""
    _ids=itertools.count(0x554F)

    def __init__(self,callback,sequence=DEFAULT_CAPTURE_SHORTCUT):
        super().__init__()
        self.spec=hotkey_spec(sequence)
        self.callback=callback
        self.id=next(self._ids)
        self.registered=False
        if sys.platform=='win32':
            self.user=ctypes.WinDLL('user32',use_last_error=True)
            self.user.RegisterHotKey.argtypes=[W.HWND,ctypes.c_int,W.UINT,W.UINT]
            self.user.RegisterHotKey.restype=W.BOOL
            self.user.UnregisterHotKey.argtypes=[W.HWND,ctypes.c_int]
            self.user.UnregisterHotKey.restype=W.BOOL
            self.registered=bool(self.user.RegisterHotKey(None,self.id,0x4000|self.spec.modifiers,self.spec.virtual_key))
            if self.registered:
                QApplication.instance().installNativeEventFilter(self)

    def nativeEventFilter(self,event_type,message):
        if bytes(event_type) in (b'windows_generic_MSG',b'windows_dispatcher_MSG'):
            msg=W.MSG.from_address(int(message))
            if self.registered and msg.message==0x312 and msg.wParam==self.id:
                QTimer.singleShot(0,self.activate)
                return True,0
        return False,0

    def activate(self):
        if self.registered:
            self.callback()

    def close(self):
        if self.registered:
            self.user.UnregisterHotKey(None,self.id)
            QApplication.instance().removeNativeEventFilter(self)
            self.registered=False
