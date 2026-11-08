"""Compatibility imports for the desktop app. OCR implementation lives in uniocr."""
from pathlib import Path
import sys
import _uniocr_library
from uniocr._core import (Document, DocumentError, Word, install_offline_guard,
                          needs_review, rotate_page, selection_text, words_from_result)
from uniocr._core import LocalOCR as _LocalOCR


class LocalOCR(_LocalOCR):
    """Keep the desktop app's existing model location without coupling the library to it."""
    def __init__(self, model_root=None):
        root = Path(model_root) if model_root else Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'models'
        super().__init__(root)
