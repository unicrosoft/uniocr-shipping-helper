from dataclasses import FrozenInstanceError
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from PIL import Image

import uniocr.api as api
from uniocr import (CancelledError, DocumentError, UniOCR, Word, PageResult,
                    selection_text, propose_numeric_correction, recognize_region, merge_region)

POLY = ((0., 0.), (10., 0.), (10., 10.), (0., 10.))


@pytest.fixture
def fake(monkeypatch):
    calls = []
    class Engine:
        def __init__(self, root):
            calls.append(('init', root))
        def recognize(self, image, enhance=False):
            calls.append((image.mode, image.size, enhance))
            return [Word('12O34', POLY, 0, 0, .91)]
    monkeypatch.setattr(api, 'LocalOCR', Engine)
    return calls, UniOCR(model_root='synthetic-model-path')


def test_import_is_headless_and_does_not_install_a_process_network_guard(tmp_path):
    program = '''
import importlib.abc,sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'PySide6','shiboken6','app','shipping_app','shipping_store','sqlite3'}:
            raise AssertionError('GUI or business dependency imported: '+fullname)
sys.meta_path.insert(0,Block())
import uniocr
assert uniocr.__version__ == '0.1.0'
assert not any(n.startswith(('PySide6','shiboken6','app','shipping_')) for n in sys.modules)
assert 'rapidocr' not in sys.modules and 'onnxruntime' not in sys.modules
# Emit an audit event, without invoking DNS or making a connection.
try:
    sys.audit('socket.getaddrinfo', 'not-connected.invalid', 443, 0, 0, 0)
except PermissionError:raise AssertionError('import changed host networking')
uniocr.install_offline_guard()
try:sys.audit('socket.getaddrinfo', 'not-connected.invalid', 443, 0, 0, 0)
except PermissionError:pass
else:raise AssertionError('explicit offline guard not effective')
print('headless')
'''
    import uniocr
    environment={**os.environ,'PYTHONPATH':str(Path(uniocr.__file__).parents[1])}
    result = subprocess.run([sys.executable, '-c', program], cwd=tmp_path, env=environment,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'headless'


def test_results_preserve_raw_text_geometry_scores_and_are_json_compatible(fake):
    calls, service = fake
    image = Image.new('RGB', (50, 30), 'white')
    before = image.tobytes()
    result = service.recognize_image(image)
    assert result.words == (Word('12O34', POLY, 0, 0, .91),)
    assert result.text == '12O34' and result.width == 50 and result.height == 30
    assert json.loads(json.dumps(result.to_dict()))['words'][0]['confidence'] == .91
    assert image.tobytes() == before
    candidate = propose_numeric_correction(result.text, numeric_context=True)
    assert candidate.corrected == '12034' and result.text == '12O34'
    with pytest.raises(FrozenInstanceError):result.index = 9


def test_rotation_enhancement_and_engine_reuse_are_explicit(fake):
    calls, service = fake
    image = Image.new('RGB', (50, 30), 'white')
    a = service.recognize_image(image, rotation=1, enhance=True)
    b = service.recognize_image(image)
    assert (a.width, a.height, a.rotation, a.enhanced) == (30, 50, 1, True)
    assert (b.width, b.height, b.rotation, b.enhanced) == (50, 30, 0, False)
    assert sum(c[0] == 'init' for c in calls) == 1
    assert calls[-2:] == [('RGB', (30, 50), True), ('RGB', (50, 30), False)]


def test_transparent_memory_input_uses_white_background_without_resizing(fake, monkeypatch):
    _, service = fake
    received = []
    monkeypatch.setattr(service, '_recognize', lambda image,*args:received.append(image.copy()))
    image = Image.new('RGBA', (30, 20), (0, 0, 0, 0))
    before = image.tobytes()
    service.recognize_image(image)
    assert received[0].mode == 'RGB' and received[0].getpixel((0, 0)) == (255, 255, 255)
    assert received[0].size == image.size and image.tobytes() == before


@pytest.mark.parametrize('image', [None, 'image.png', Image.new('RGB', (0, 0))])
def test_invalid_memory_input_never_loads_models(fake, image):
    calls, service = fake
    with pytest.raises(DocumentError):service.recognize_image(image)
    assert calls == []


@pytest.mark.parametrize('options', [{'rotation':4}, {'rotation':True}, {'enhance':'yes'}])
def test_invalid_options_never_load_models(fake, options):
    calls, service = fake
    with pytest.raises(DocumentError):service.recognize_image(Image.new('RGB',(20,20)), **options)
    assert calls == []


def test_cancel_before_read_does_not_open_missing_file_or_load_model(fake):
    calls, service = fake
    with pytest.raises(CancelledError):service.recognize_file('missing.pdf', cancelled=lambda:True)
    assert calls == []


@pytest.mark.parametrize('operation', ['recognize_file','iter_file'])
def test_file_closed_on_backend_failure_and_cancellation(fake, monkeypatch, operation):
    calls, service = fake
    closed = []
    class File:
        count = 2
        def __init__(self,path):pass
        def render(self,index):return Image.new('RGB',(20,20))
        def close(self):closed.append(True)
    monkeypatch.setattr(api, 'Document', File)
    service._ocr = type('Failed', (), {'recognize':lambda *a,**k:(_ for _ in ()).throw(RuntimeError('synthetic failure'))})()
    with pytest.raises(RuntimeError):list(getattr(service,operation)('synthetic.pdf'))
    assert closed == [True]
    service._ocr = type('Cancel', (), {'recognize':lambda *a,**k:[]})()
    counter = iter([False, False, False, True])
    with pytest.raises(CancelledError):list(getattr(service,operation)('synthetic.pdf',cancelled=lambda:next(counter)))
    assert closed == [True, True]


def test_streaming_closes_file_on_early_exit(fake, monkeypatch):
    _, service = fake
    closed = []
    class File:
        count = 2
        def __init__(self,path):pass
        def render(self,index):return Image.new('RGB',(20,20))
        def close(self):closed.append(True)
    monkeypatch.setattr(api,'Document',File)
    stream=service.iter_file('synthetic.pdf')
    assert next(stream).index == 0 and closed == []
    stream.close()
    assert closed == [True]


@pytest.mark.parametrize('name', ['sample.png','sample.jpg','scanned.pdf'])
def test_real_local_korean_english_file_ocr_preserves_originals(documents, service, name):
    path=documents/name;before=hashlib.sha256(path.read_bytes()).digest()
    result=service.recognize_file(path)
    assert all(text in result.pages[0].text for text in ['한국어','영어','문서','복사','Hello','world','123'])
    assert all(len(w.polygon)==4 and w.confidence is not None for w in result.pages[0].words)
    if name.endswith('.pdf'):
        assert result.page_count == len(result.pages) == 2
        assert 'Second page offline' in result.pages[1].text
    assert hashlib.sha256(path.read_bytes()).digest() == before


def test_page_order_empty_selection_and_invalid_index(documents, service):
    path=documents/'scanned.pdf'
    result=service.recognize_file(path,pages=[1,0])
    assert [p.index for p in result.pages] == [1,0]
    assert service.recognize_file(path,pages=[]).pages == ()
    with pytest.raises(DocumentError):service.recognize_file(path,pages=[0,99])
    with pytest.raises(DocumentError):list(service.iter_file(path,pages=[True]))


def test_real_memory_and_streaming_results_equal_file_results(documents, service):
    expected=service.recognize_file(documents/'sample.png').pages[0]
    with Image.open(documents/'sample.png') as image:actual=service.recognize_image(image)
    assert actual == expected
    assert tuple(service.iter_file(documents/'scanned.pdf')) == service.recognize_file(documents/'scanned.pdf').pages
    assert service.recognize_file(documents/'blank.png').text == ''


@pytest.mark.parametrize('content,name', [(b'broken','broken.pdf'),(b'broken','broken.png'),(b'','unsupported.txt')])
def test_bad_files_fail_without_modification(fake,tmp_path,content,name):
    calls, service=fake;path=tmp_path/name;path.write_bytes(content)
    with pytest.raises(DocumentError):service.recognize_file(path)
    assert path.read_bytes()==content and calls==[]


def test_missing_or_corrupt_model_never_downloads(tmp_path):
    service=UniOCR(model_root=tmp_path)
    with pytest.raises(DocumentError,match='자동 다운로드'):
        service.recognize_image(Image.new('RGB',(100,100),'white'))


def test_region_result_remains_a_candidate_and_preserves_existing_words():
    existing=[Word('original',((10,10),(30,10),(30,30),(10,30)),0,0,.6)]
    class Engine:
        def recognize(self,image,enhance=False):
            assert enhance
            return [Word('candidate',((8,8),(28,8),(28,28),(8,28)),0,0,.9)]
    before=tuple(existing)
    result=recognize_region(Image.new('RGB',(100,100)),existing,(10,10,30,30),Engine())
    assert tuple(existing)==before and result.words[0].text=='candidate'
    assert selection_text(merge_region(existing,result))=='candidate'
