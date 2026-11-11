"""Private, offline, memory-only OCR subprocess. Never opens a business DB."""
import base64
import json
from pathlib import Path
import sys


def stream(name, handle, mode):
    value = getattr(sys,name)
    if value is not None:
        return value.buffer
    # PyInstaller's windowed bootloader clears sys.std* despite inherited pipes.
    import ctypes
    import msvcrt
    import os
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetStdHandle.argtypes=[ctypes.c_uint32]
    kernel.GetStdHandle.restype=ctypes.c_void_p
    native = kernel.GetStdHandle(handle & 0xffffffff)
    if not native or native == ctypes.c_void_p(-1).value:
        raise OSError('worker pipe unavailable')
    descriptor = msvcrt.open_osfhandle(native,os.O_BINARY | (os.O_RDONLY if 'r' in mode else os.O_WRONLY))
    return os.fdopen(descriptor,mode)


def recognize(data, name, model_root, *, progress=lambda value:None):
    import _uniocr_library
    import _uni_data_library
    from uniocr import UniOCR, install_offline_guard
    from uni_data.document_io import BytesDocument
    from uni_data.evidence import word_data
    install_offline_guard()
    engine = UniOCR(model_root=model_root)
    document = BytesDocument(data,name)
    pages = []
    try:
        for index in range(document.count):
            progress(f'{index+1}/{document.count}쪽 로컬 OCR')
            page = engine.recognize_image(document.render(index))
            pages.append({'index':index,'width':page.width,'height':page.height,'words':word_data(page.words)})
    finally:
        document.close()
    return {'pages':pages,'engine':'기존 UniOCR / RapidOCR / PP-OCRv5','offline':True}


def main():
    output = stream('stdout',-11,'wb')
    def send(value):
        output.write(json.dumps(value,ensure_ascii=False,allow_nan=False).encode('utf-8')+b'\n')
        output.flush()
    try:
        value = json.loads(stream('stdin',-10,'rb').read().decode('utf-8'))
        if not isinstance(value,dict) or set(value) != {'data','name'} or Path(value['name']).name != value['name']:
            raise ValueError('worker input')
        root = Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'models'
        result = recognize(base64.b64decode(value['data'],validate=True),value['name'],root,
                           progress=lambda text:send({'progress':text}))
        send({'result':result})
        return 0
    except Exception:
        # No raw exception, paths, source text or document bytes in diagnostics.
        send({'error':'증빙 OCR을 완료하지 못했습니다. 첨부 원본은 보관되어 있습니다. 다시 인식하거나 원본을 직접 확인해 주세요.'})
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
