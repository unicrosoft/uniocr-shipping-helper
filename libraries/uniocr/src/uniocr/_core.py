"""Read-only local document rendering and word geometry. No network or persistence."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import logging
import math
import re
import sys

import numpy as np
from PIL import Image, ImageOps
import pypdfium2 as pdfium


class DocumentError(Exception):
    pass


def install_offline_guard():
    # Process-wide defense, also covering future Python dependencies. No download fallback.
    def guard(event, args):
        if event in {'socket.connect', 'socket.connect_ex', 'socket.getaddrinfo',
                     'socket.sendto', 'socket.bind'}:
            raise PermissionError('유니 OCR은 네트워크를 사용하지 않습니다.')
    sys.addaudithook(guard)


@dataclass(frozen=True)
class Word:
    text: str
    polygon: tuple
    line: int
    order: int
    confidence: float | None = None


def needs_review(word):
    """Advisory heuristic, never a correctness probability or recognition filter."""
    return word.confidence is None or word.confidence < 0.85


def rotate_page(image, turns):
    if turns not in (0,1,2,3):
        raise DocumentError('회전 방향을 확인한 뒤 다시 시도해 주세요.')
    operation = {1:Image.Transpose.ROTATE_270,2:Image.Transpose.ROTATE_180,3:Image.Transpose.ROTATE_90}
    return image if turns == 0 else image.transpose(operation[turns])


def selection_text(words):
    lines = {}
    for word in sorted(words, key=lambda w: (w.line, w.order)):
        lines.setdefault(word.line, []).append(word.text)
    return '\n'.join(' '.join(items) for items in lines.values())


def words_from_result(result):
    """Merge model character boxes by actual recognized whitespace, including Hangul."""
    if not result.txts:
        return []
    words = []
    for line, (text, parts) in enumerate(zip(result.txts, result.word_results)):
        chars = [entry for entry in parts if entry[0].strip()]
        # Character box mode preserves non-space character order. Never guess locations.
        expected = ''.join(text.split())
        if ''.join(entry[0] for entry in chars) != expected:
            raise DocumentError('인식한 글자와 선택 위치가 맞지 않습니다. 다시 인식해 주세요.')
        offset = 0
        for order, match in enumerate(re.finditer(r'\S+', text)):
            token = match.group()
            entries = chars[offset:offset + len(token)]
            offset += len(token)
            # Preserve rotated line orientation by joining first and last character edges.
            first, last = np.asarray(entries[0][2]), np.asarray(entries[-1][2])
            poly = (first[0], last[1], last[2], first[3])
            scores=[entry[1] for entry in entries]
            valid=all(isinstance(score,(int,float,np.floating)) and math.isfinite(score) and 0 <= score <= 1 for score in scores)
            confidence=float(min(scores)) if valid else None
            words.append(Word(token, tuple(tuple(float(v) for v in p) for p in poly), line, order, confidence))
    return words


class Document:
    def __init__(self, path):
        self.path = Path(path)
        self.pdf = None
        suffix = self.path.suffix.lower()
        if suffix not in {'.pdf', '.jpg', '.jpeg', '.png'}:
            raise DocumentError('PDF, JPG, PNG 파일을 선택해 주세요.')
        if not self.path.is_file():
            raise DocumentError('파일을 찾을 수 없습니다. 위치와 접근 권한을 확인해 주세요.')
        try:
            if suffix == '.pdf':
                self.pdf = pdfium.PdfDocument(str(self.path))
                self.count = len(self.pdf)
                if self.count == 0:
                    raise DocumentError('페이지가 없는 PDF입니다.')
            else:
                with Image.open(self.path) as image:
                    image.verify()
                self.count = 1
        except DocumentError:
            self.close()
            raise
        except Exception as exc:
            self.close()
            raise DocumentError('파일을 열지 못했습니다. 손상 여부·권한을 확인해 주세요. 암호가 걸린 PDF는 지원하지 않습니다.') from exc

    def render(self, index):
        if index < 0 or index >= self.count:
            raise DocumentError('존재하지 않는 페이지입니다.')
        if self.pdf is not None:
            page = self.pdf[index]
            try:
                width, height = page.get_size()
                if not (width > 0 and height > 0):
                    raise DocumentError('페이지 크기를 읽을 수 없습니다.')
                scale = min(2.5, 4000 / max(width, height))
                bitmap = page.render(scale=scale)
                try:
                    return bitmap.to_pil().convert('RGB')
                finally:
                    bitmap.close()
            finally:
                page.close()
        try:
            with Image.open(self.path) as image:
                if image.width * image.height > 60_000_000:
                    raise DocumentError('이 MVP는 6천만 화소 이하 이미지를 지원합니다. 원본을 보존한 작은 복사본을 열어 주세요.')
                image = ImageOps.exif_transpose(image)
                image.thumbnail((4000, 4000), Image.Resampling.LANCZOS)
                if image.mode in ('RGBA', 'LA') or 'transparency' in image.info:
                    rgba = image.convert('RGBA')
                    background = Image.new('RGBA', rgba.size, 'white')
                    image = Image.alpha_composite(background, rgba)
                return image.convert('RGB')
        except DocumentError:
            raise
        except Exception as exc:
            raise DocumentError('이미지를 읽지 못했습니다. 원본은 변경되지 않았습니다.') from exc

    def close(self):
        if self.pdf is not None:
            self.pdf.close()
            self.pdf = None


class LocalOCR:
    def __init__(self, model_root=None):
        import onnxruntime
        onnxruntime.disable_telemetry_events()
        from rapidocr import OCRVersion, ModelType, LangRec
        from ._adapter import ConfidenceOCR
        logging.getLogger('RapidOCR').disabled = True
        root = Path(model_root) if model_root else Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'models'
        try:
            manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
            names = ['ch_PP-OCRv5_det_mobile.onnx', 'korean_PP-OCRv5_rec_mobile.onnx']
            for name in names:
                if hashlib.sha256((root / name).read_bytes()).hexdigest() != manifest[name]['sha256']:
                    raise ValueError('checksum')
        except Exception as exc:
            raise DocumentError('내장 OCR 모델이 없거나 손상되었습니다. 배포 파일을 다시 받아 주세요. 자동 다운로드는 하지 않습니다.') from exc
        self.engine = ConfidenceOCR(params={
            'Det.model_path': str(root / names[0]), 'Det.ocr_version': OCRVersion.PPOCRV5, 'Det.model_type': ModelType.MOBILE,
            'Rec.model_path': str(root / names[1]), 'Rec.lang_type': LangRec.KOREAN,
            'Rec.ocr_version': OCRVersion.PPOCRV5, 'Rec.model_type': ModelType.MOBILE,
            'Global.return_word_box': True, 'Global.return_single_char_box': True,
            'Global.use_cls': False,
            'Global.max_side_len': 4000, 'Global.log_level': 'critical',
            'Det.limit_side_len': 1600, 'Det.limit_type': 'max',
            'EngineConfig.onnxruntime.intra_op_num_threads': 4,
            'EngineConfig.onnxruntime.inter_op_num_threads': 1,
        })

    def recognize(self, image, enhance=False):
        if enhance:
            # Pixel intensity only: preserve image size and word-to-original coordinates.
            # No generated text, sharpening, or modification of the source image.
            image = ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=0.5).convert('RGB')
        # numpy array is RGB; RapidOCR's numpy input is BGR.
        result = self.engine(np.asarray(image)[:, :, ::-1].copy())
        return words_from_result(result)
