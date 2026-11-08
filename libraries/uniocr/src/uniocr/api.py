"""Synchronous headless API; raw OCR results are never corrected automatically."""
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image

from ._core import Document, DocumentError, LocalOCR, Word, rotate_page, selection_text


class CancelledError(DocumentError):
    """Cooperative cancellation; an ongoing native inference is allowed to return."""


@dataclass(frozen=True)
class PageResult:
    index: int
    width: int
    height: int
    rotation: int
    enhanced: bool
    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return selection_text(self.words)

    def to_dict(self) -> dict:
        return {**asdict(self), 'text': self.text}


@dataclass(frozen=True)
class DocumentResult:
    page_count: int
    pages: tuple[PageResult, ...]

    @property
    def text(self) -> str:
        return '\n\n'.join(page.text for page in self.pages)

    def to_dict(self) -> dict:
        return {'page_count': self.page_count, 'pages': [page.to_dict() for page in self.pages],
                'text': self.text}


def _check_cancelled(cancelled):
    if cancelled is not None and cancelled():
        raise CancelledError('OCR을 취소했습니다. 원본은 변경되지 않았습니다.')


class UniOCR:
    """One caller/worker per instance. Model files are supplied explicitly, never downloaded.

    Calls are synchronous. Run on the host's worker when used from a GUI. Do not
    concurrently call one instance, or render PDFium documents across threads.
    """

    def __init__(self, *, model_root):
        self.model_root = Path(model_root)
        self._ocr = None

    def _recognize(self, image, index, enhance, rotation, cancelled):
        _check_cancelled(cancelled)
        if type(enhance) is not bool or type(rotation) is not int:
            raise DocumentError('대비 보정과 회전 옵션을 확인해 주세요.')
        image = rotate_page(image, rotation)
        if self._ocr is None:
            self._ocr = LocalOCR(self.model_root)
        words = tuple(self._ocr.recognize(image, enhance=enhance))
        _check_cancelled(cancelled)
        return PageResult(index, image.width, image.height, rotation, enhance, words)

    def recognize_image(self, image, *, enhance=False, rotation=0, cancelled=None):
        """Recognize a PIL image in memory; coordinates refer to the rotated image.

        No resize or file write. EXIF orientation is for file input; a supplied
        PIL image is treated as the caller's displayed pixels (as screen capture).
        """
        _check_cancelled(cancelled)
        if not isinstance(image, Image.Image):
            raise DocumentError('PIL 이미지를 전달해 주세요.')
        if image.width <= 0 or image.height <= 0 or image.width * image.height > 60_000_000:
            raise DocumentError('6천만 화소 이하의 비어 있지 않은 이미지를 전달해 주세요.')
        if image.mode in ('RGBA', 'LA') or 'transparency' in image.info:
            rgba = image.convert('RGBA')
            image = Image.alpha_composite(Image.new('RGBA', rgba.size, 'white'), rgba)
        return self._recognize(image.convert('RGB'), 0, enhance, rotation, cancelled)

    def _document_pages(self, document, pages, enhance, rotation, cancelled):
        indices = range(document.count) if pages is None else tuple(pages)
        if any(type(index) is not int or not 0 <= index < document.count for index in indices):
            raise DocumentError('존재하지 않는 페이지입니다.')
        for index in indices:
            _check_cancelled(cancelled)
            yield self._recognize(document.render(index), index, enhance, rotation, cancelled)

    def iter_file(self, path, *, pages=None, enhance=False, rotation=0, cancelled=None):
        """Yield pages in requested order, using the unchanged file renderer.

        Indices are zero based. None means all pages; [] means none. On early
        exit, close the iterator (or use contextlib.closing) to release the PDF.
        Cancellation is checked between pages and after each inference, not by
        killing a running engine. Previously yielded results remain caller-owned.
        """
        _check_cancelled(cancelled)
        document = Document(path)
        try:
            yield from self._document_pages(document, pages, enhance, rotation, cancelled)
        finally:
            document.close()

    def recognize_file(self, path, *, pages=None, enhance=False, rotation=0, cancelled=None):
        """Read PDF/JPG/PNG with a complete result, releasing the file on every path."""
        # Use the same document for the count and render; don't open the file twice.
        _check_cancelled(cancelled)
        document = Document(path)
        try:
            results = tuple(self._document_pages(document, pages, enhance, rotation, cancelled))
            return DocumentResult(document.count, results)
        finally:
            document.close()
