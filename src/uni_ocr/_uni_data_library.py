"""Source-only lookup for sibling libraries; frozen builds include both packages."""
from pathlib import Path
import sys
import _uniocr_library

if not getattr(sys, 'frozen', False):
    source = Path(__file__).resolve().parents[2] / 'libraries' / 'uni-data' / 'src'
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))
