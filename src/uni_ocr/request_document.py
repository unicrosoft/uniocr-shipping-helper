import _uni_data_library
from uni_data.evidence import PageEvidence,SourceEvidence,RequestPacket,word_data,read_words
from uni_data.document_io import BytesDocument,RequestError
"""Immutable request evidence, in-memory decoding, and the existing local OCR engine."""
from dataclasses import dataclass, field
from io import BytesIO
import hashlib
import json
import math
from pathlib import Path
import sys
from uuid import uuid4

from PIL import Image, ImageOps
import pypdfium2 as pdfium
from core import Document, DocumentError, LocalOCR, Word, rotate_page, selection_text










@dataclass(frozen=True)
class PageOverride:
    source_image: object
    rotation: int
    words: tuple
    original_words: tuple
    enhanced: bool = False


@dataclass(frozen=True)
class SourceInput:
    path: str | None = None
    name: str = ''
    image: object = None
    overrides: dict = field(default_factory=dict)
    expected_count: int | None = None


def png_bytes(image):
    target = BytesIO()
    image.save(target, format='PNG')
    return target.getvalue()




def build_packet(inputs, *, cancelled=lambda:False, progress=lambda message:None, engine=None):
    from request_dates import today,REFERENCE
    received_on=today().isoformat()
    sources = []
    date_reads=[]
    ocr = engine
    try:
        for position, source in enumerate(inputs):
            if cancelled(): raise RequestError('요청서 인식을 취소했습니다. 출고와 문서는 저장하지 않았습니다.')
            progress(f'요청서 {position+1}/{len(inputs)} 읽는 중…')
            memory = source.image is not None
            name = Path(source.name or source.path or '요청서.png').name
            data = png_bytes(source.image) if memory else Path(source.path).read_bytes()
            document = BytesDocument(data,name,memory=memory)
            pages = []
            try:
                if ((source.expected_count is not None and source.expected_count!=document.count)
                        or any(index not in range(document.count) for index in source.overrides)):
                    raise RequestError('열어둔 문서와 파일의 페이지 수가 다릅니다. 파일을 다시 선택해 읽어 주세요. 기존 OCR은 유지됩니다.')
                for index in range(document.count):
                    if cancelled(): raise RequestError('요청서 인식을 취소했습니다. 출고와 문서는 저장하지 않았습니다.')
                    progress(f'{name} · {index+1}/{document.count}쪽 로컬 OCR…')
                    raw = document.render(index)
                    override = source.overrides.get(index)
                    rotation = override.rotation if override else 0
                    enhanced = override.enhanced if override else False
                    if override:
                        if raw.size != override.source_image.size or raw.tobytes() != override.source_image.tobytes():
                            raise RequestError('열어둔 OCR 화면과 현재 파일의 내용이 다릅니다. 기존 작업은 유지합니다. 요청서 파일을 다시 선택해 읽어 주세요.')
                        words, original = override.words, override.original_words
                    else:
                        if ocr is None: ocr = LocalOCR()
                        words = tuple(ocr.recognize(raw))
                        original = words
                    image = rotate_page(raw,rotation)
                    page=PageEvidence(index,image.width,image.height,rotation,png_bytes(image),tuple(words),tuple(original),enhanced)
                    from date_reread import targets,run as reread
                    plans=targets(page.words)
                    if plans:
                        if ocr is None:ocr=LocalOCR()
                        progress(f'{name} · {index+1}/{document.count}쪽 날짜 영역 확인 중…')
                        date_reads.extend(reread(image,page,plans,ocr,hashlib.sha256(data).hexdigest(),cancelled=cancelled))
                    pages.append(page)
                    if cancelled(): raise RequestError('요청서 인식을 취소했습니다. 출고와 문서는 저장하지 않았습니다.')
            finally:
                document.close()
            sources.append(SourceEvidence(uuid4().hex,name,document.media_type,data,hashlib.sha256(data).hexdigest(),tuple(pages)))
        if not sources: raise RequestError('요청서를 하나 이상 선택해 주세요.')
        root = Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'models'
        manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
        metadata={'engine':'RapidOCR / PP-OCRv5','models':manifest,'offline':True,REFERENCE:received_on}
        if date_reads:
            from date_reread import KEY
            metadata[KEY]=date_reads
        return RequestPacket(tuple(sources),metadata)
    except (RequestError,DocumentError): raise
    except (OSError,MemoryError,ValueError) as exc:
        raise RequestError('요청서를 준비하지 못했습니다. 파일 접근 권한과 메모리를 확인한 뒤 다시 시도해 주세요. 기존 출고·OCR 작업은 유지됩니다.') from exc


def current_inputs(window):
    from screen_capture import MemoryDocument
    if window.busy or window.worker.document is None or window.worker.source_image is None:
        raise RequestError('요청서를 먼저 열고 OCR이 끝난 뒤 등록해 주세요.')
    overrides = {}
    for index, state in window.page_states.items():
        saved = window.worker.pages.get(index)
        if saved is not None:
            overrides[index] = PageOverride(saved.source_image.copy(),state.rotation,tuple(state.words),tuple(state.original_words),state.enhanced)
    overrides[window.current_page] = PageOverride(window.worker.source_image.copy(),window.rotation,
        tuple(window.view.words),tuple(window.original_words),window.current_enhanced)
    if isinstance(window.worker.document,MemoryDocument):
        return (SourceInput(name='메모리 요청서.png',image=window.worker.source_image.copy(),overrides=overrides),)
    return (SourceInput(path=str(window.worker.document.path),overrides=overrides,expected_count=window.page_count),)
