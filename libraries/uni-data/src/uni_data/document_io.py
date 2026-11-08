"""Existing memory document decoder, shared by storage validation and the host."""
from pathlib import Path
from io import BytesIO
from PIL import Image,ImageOps
import pypdfium2 as pdfium
from uniocr import Document

class RequestError(Exception):
    pass


class BytesDocument(Document):
    """PDF uses the unchanged Document renderer; image decoding matches its pipeline."""
    def __init__(self, data, name, *, memory=False):
        self.path, self.pdf = Path(name), None
        self.data, self.memory = data, memory
        suffix = self.path.suffix.lower()
        if suffix not in ('.pdf', '.png', '.jpg', '.jpeg'):
            raise RequestError('PDF, JPG, PNG 요청서를 선택해 주세요.')
        try:
            if suffix == '.pdf':
                self.pdf = pdfium.PdfDocument(data)
                self.count = len(self.pdf)
                self.media_type = 'application/pdf'
                if not self.count: raise ValueError('empty PDF')
            else:
                with Image.open(BytesIO(data)) as image:
                    expected = 'PNG' if suffix == '.png' else 'JPEG'
                    if image.format != expected: raise ValueError('image format mismatch')
                    if image.width * image.height > 60_000_000: raise ValueError('image size')
                    image.verify()
                self.count = 1
                self.media_type = 'image/png' if suffix == '.png' else 'image/jpeg'
        except Exception as exc:
            self.close()
            raise RequestError('요청서를 읽지 못했습니다. PDF/JPG/PNG 형식·손상·암호·이미지 크기를 확인해 주세요. 기존 작업은 유지됩니다.') from exc

    def render(self, index):
        if self.pdf is not None: return super().render(index)
        if index != 0: raise RequestError('요청서 페이지를 찾지 못했습니다.')
        with Image.open(BytesIO(self.data)) as source:
            image = ImageOps.exif_transpose(source)
            if not self.memory: image.thumbnail((4000,4000),Image.Resampling.LANCZOS)
            if image.mode in ('RGBA','LA') or 'transparency' in image.info:
                rgba = image.convert('RGBA')
                background = Image.new('RGBA',rgba.size,'white')
                image = Image.alpha_composite(background,rgba)
            return image.convert('RGB')
