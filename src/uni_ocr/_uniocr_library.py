"""Resolve the sibling library for existing source entrypoints; frozen builds bundle it.

No install, model discovery, settings, GUI or database work is performed here.
External consumers install the wheel and never import this application helper.
"""
from pathlib import Path
import sys

if not getattr(sys, 'frozen', False):
    source = Path(__file__).resolve().parents[2] / 'libraries' / 'uniocr' / 'src'
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))
