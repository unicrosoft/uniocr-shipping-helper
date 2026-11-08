"""OCR compatibility boundary for the reusable Windows capture adapter."""
import _uni_desktop_library
from uni_desktop.capture import *
from uni_desktop import capture as _capture
from core import DocumentError


def bounding_box(monitors):
    try:
        return _capture.bounding_box(monitors)
    except CaptureError as exc:
        raise DocumentError(str(exc)) from exc


def crop_selection(image, bounds, box):
    try:
        return _capture.crop_selection(image, bounds, box)
    except CaptureError as exc:
        raise DocumentError(str(exc)) from exc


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
