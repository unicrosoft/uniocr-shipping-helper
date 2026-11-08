"""QA must establish its own exact input before checking image-paste behavior."""
import ctypes,threading,time
import pytest
from PySide6.QtGui import QImage
from clipboard_verification import set_fixture_image
from clipboard_image import image_from_clipboard
from test_app import qapp


def transparent():
    image=QImage(101,37,QImage.Format.Format_RGBA8888);image.fill(0)
    return image


def test_qa_image_input_survives_a_real_transient_windows_clipboard_lock(qapp):
    qapp.clipboard().setText('synthetic prior text');qapp.processEvents()
    user=ctypes.WinDLL('user32',use_last_error=True)
    user.OpenClipboard.argtypes=[ctypes.c_void_p];user.OpenClipboard.restype=ctypes.c_int
    ready=threading.Event();release=threading.Event();state={}
    def hold():
        deadline=time.monotonic()+1
        while not user.OpenClipboard(None):
            if time.monotonic()>deadline:ready.set();return
            time.sleep(.005)
        state['held']=True;ready.set()
        try:release.wait(.15)
        finally:user.CloseClipboard();state['released']=True
    worker=threading.Thread(target=hold);worker.start()
    try:
        assert ready.wait(2) and state.get('held')
        set_fixture_image(qapp,transparent())
        image=image_from_clipboard(qapp.clipboard())
        assert image.size==(101,37) and image.getpixel((0,0))==(255,255,255)
    finally:release.set();worker.join(2)
    assert not worker.is_alive() and state.get('released')


class BusyClipboard:
    def __init__(self,failures):self.failures=failures;self.calls=0;self.value=QImage()
    def setImage(self,image):
        self.calls+=1
        if self.calls>self.failures:self.value=image.copy()
    def image(self):return self.value


class Application:
    def __init__(self,clipboard):self.value=clipboard
    def clipboard(self):return self.value
    def processEvents(self):pass


def test_qa_input_retries_until_its_image_really_matches():
    clipboard=BusyClipboard(2);image=transparent()
    set_fixture_image(Application(clipboard),image)
    assert clipboard.calls==3 and clipboard.image()==image


def test_qa_input_never_accepts_wrong_pixels_or_silently_skips_failure():
    clipboard=BusyClipboard(1000);clipboard.value=transparent();clipboard.value.fill(0xff0000ff)
    with pytest.raises(AssertionError,match='정확히 준비'):
        set_fixture_image(Application(clipboard),transparent(),timeout=.04)
    assert clipboard.calls>=2 and clipboard.image()!=transparent()
