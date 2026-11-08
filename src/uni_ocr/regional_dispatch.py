"""Compatibility module: canonical implementation is in the independent uni_data library."""
import sys
import _uni_data_library
from uni_data import regional_dispatch as _implementation
sys.modules[__name__] = _implementation
