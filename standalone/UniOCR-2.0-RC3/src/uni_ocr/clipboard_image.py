"""Read an explicit clipboard image into owned RGB memory. Never save or open URLs."""
from PIL import Image
from PySide6.QtGui import QImage


class ClipboardImageError(Exception):
    pass


def image_from_clipboard(clipboard):
    mime=clipboard.mimeData()
    if mime is None or not mime.hasImage():
        raise ClipboardImageError('클립보드에 이미지가 없습니다. 이미지를 복사한 뒤 Ctrl+V를 눌러 주세요. 기존 작업은 유지됩니다.')
    image=clipboard.image().copy()
    if image.isNull():
        raise ClipboardImageError('클립보드 이미지를 읽지 못했습니다. 이미지를 다시 복사해 주세요. 기존 작업은 유지됩니다.')
    # Ignore display-DPI metadata: image dimensions and OCR coordinates are pixels.
    rgba=image.convertToFormat(QImage.Format.Format_RGBA8888)
    if rgba.isNull():
        raise ClipboardImageError('클립보드 이미지 변환에 실패했습니다. 기존 작업은 유지됩니다.')
    original=Image.frombytes('RGBA',(rgba.width(),rgba.height()),rgba.constBits().tobytes(),
                             'raw','RGBA',rgba.bytesPerLine())
    # Same white-paper convention as local transparent image files. No resizing.
    white=Image.new('RGBA',original.size,'white')
    return Image.alpha_composite(white,original).convert('RGB')
