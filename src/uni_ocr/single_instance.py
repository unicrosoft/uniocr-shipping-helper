"""Compatibility import; canonical implementation lives in uni-desktop-local."""
import sys
import _uni_desktop_library
from uni_desktop import single_instance as _implementation
sys.modules[__name__] = _implementation
