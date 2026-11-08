"""Source lookup only; independent modules can install uni-desktop-local instead."""
from pathlib import Path
import sys

if not getattr(sys, 'frozen', False):
    source = Path(__file__).resolve().parents[2] / 'libraries' / 'uni-desktop' / 'src'
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))
