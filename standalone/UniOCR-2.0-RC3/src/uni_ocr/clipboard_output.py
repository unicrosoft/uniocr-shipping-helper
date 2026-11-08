"""Owned, memory-only clipboard payloads with the existing Windows opt-outs."""
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QImage


def protected_mime():
    data=QMimeData()
    for name in ['CanUploadToCloudClipboard','CanIncludeInClipboardHistory']:
        data.setData(f'application/x-qt-windows-mime;value="{name}"',b'\x00\x00\x00\x00')
    data.setData('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"',b'\x01')
    return data


def capture_qimage(image):
    rgb=image.convert('RGB')
    result=QImage(rgb.tobytes(),rgb.width,rgb.height,rgb.width*3,QImage.Format.Format_RGB888).copy()
    if result.isNull():raise MemoryError('Cannot prepare capture clipboard pixels')
    result.setDevicePixelRatio(1)
    return result
