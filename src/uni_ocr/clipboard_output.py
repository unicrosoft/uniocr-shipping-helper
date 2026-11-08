"""Compatibility import for shared protected clipboard payloads."""
import sys
import _uni_ui_library
from uni_ui import clipboard as _implementation
sys.modules[__name__] = _implementation
