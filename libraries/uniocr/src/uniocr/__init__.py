"""Public Python API. Importing this package starts no UI, workers or inference."""
from ._core import (Document, DocumentError, LocalOCR, Word, install_offline_guard,
                    needs_review, rotate_page, selection_text)
from .api import CancelledError, DocumentResult, PageResult, UniOCR
from .numeric import Correction, propose_numeric_correction
from .region import RegionResult, merge_region, recognize_region

__version__ = '0.1.0'
__all__ = [
    'UniOCR', 'PageResult', 'DocumentResult', 'CancelledError', 'DocumentError',
    'Document', 'LocalOCR', 'Word', 'needs_review', 'rotate_page', 'selection_text',
    'RegionResult', 'recognize_region', 'merge_region', 'Correction',
    'propose_numeric_correction', 'install_offline_guard',
]
