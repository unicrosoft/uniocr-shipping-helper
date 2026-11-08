"""Compatibility module for shared presentation layouts."""
import sys
import _uni_ui_library
from uni_ui import layouts as _implementation
sys.modules[__name__] = _implementation
