"""Backward-compatible entry point for the independent OCR runtime."""
import sys
import ocr_runtime as _runtime

if __name__ == "__main__":
    _runtime.main()
else:
    sys.modules[__name__] = _runtime
