"""Stored OCR evidence contracts; reuse the independent UniOCR word type."""
from dataclasses import dataclass
import math
from uniocr import Word

@dataclass(frozen=True)
class PageEvidence:
    index: int
    width: int
    height: int
    rotation: int
    image: bytes
    words: tuple
    original_words: tuple
    enhanced: bool = False


@dataclass(frozen=True)
class SourceEvidence:
    id: str
    name: str
    media_type: str
    data: bytes
    sha256: str
    pages: tuple


@dataclass(frozen=True)
class RequestPacket:
    sources: tuple
    engine: dict


def word_data(words):
    return [{'text':w.text,'polygon':[[float(x),float(y)] for x,y in w.polygon],
             'line':w.line,'order':w.order,'confidence':w.confidence} for w in words]


def read_words(values):
    result = []
    for value in values:
        poly = tuple(tuple(float(n) for n in point) for point in value['polygon'])
        if len(poly)!=4 or any(len(point)!=2 or not all(math.isfinite(n) for n in point) for point in poly):
            raise ValueError('invalid word geometry')
        if not isinstance(value['text'],str) or type(value['line']) is not int or type(value['order']) is not int:
            raise ValueError('invalid word')
        confidence=None if value['confidence'] is None else float(value['confidence'])
        if confidence is not None and (not math.isfinite(confidence) or not 0<=confidence<=1):
            raise ValueError('invalid confidence')
        result.append(Word(value['text'],poly,value['line'],value['order'],confidence))
    return tuple(result)
