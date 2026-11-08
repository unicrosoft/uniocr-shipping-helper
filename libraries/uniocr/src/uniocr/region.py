"""Region OCR in page coordinates; no document writes or guessed text."""
from dataclasses import dataclass, replace
import math
from ._core import Word, DocumentError


def box(word):
    xs, ys = zip(*word.polygon)
    return min(xs), min(ys), max(xs), max(ys)


def intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


@dataclass(frozen=True)
class RegionResult:
    bounds: tuple
    words: tuple
    removed: frozenset


def recognize_region(image, existing, bounds, ocr):
    if len(bounds) != 4 or not all(math.isfinite(v) for v in bounds):
        raise DocumentError('다시 인식할 영역을 문서 안에서 지정해 주세요.')
    left, top, right, bottom = bounds
    rect = (max(0, min(left, right)), max(0, min(top, bottom)),
            min(image.width, max(left, right)), min(image.height, max(top, bottom)))
    if rect[2] - rect[0] < 8 or rect[3] - rect[1] < 8:
        raise DocumentError('영역이 너무 작습니다. 글자 전체가 들어가도록 조금 넓게 지정해 주세요.')
    # Include complete intersected words, so a border through a word cannot
    # erase its unprocessed half. Padding is OCR context, not replacement area.
    boxes = [box(w) for w in existing]
    removed = set()
    while True:
        added = [i for i,b in enumerate(boxes) if i not in removed and intersects(rect,b)]
        if not added:
            break
        removed.update(added)
        rect = (max(0,min(rect[0], *(boxes[i][0] for i in added))),
                max(0,min(rect[1], *(boxes[i][1] for i in added))),
                min(image.width,max(rect[2], *(boxes[i][2] for i in added))),
                min(image.height,max(rect[3], *(boxes[i][3] for i in added))))
    crop_box = (max(0,math.floor(rect[0])-8), max(0,math.floor(rect[1])-8),
                min(image.width,math.ceil(rect[2])+8), min(image.height,math.ceil(rect[3])+8))
    recognized = ocr.recognize(image.crop(crop_box), enhance=True)
    words = []
    for word in recognized:
        polygon = tuple((x+crop_box[0], y+crop_box[1]) for x,y in word.polygon)
        candidate = replace(word, polygon=polygon)
        x0,y0,x1,y1 = box(candidate)
        if rect[0] <= (x0+x1)/2 <= rect[2] and rect[1] <= (y0+y1)/2 <= rect[3]:
            words.append(candidate)
    return RegionResult(rect, tuple(words), frozenset(removed))


def merge_region(existing, result):
    """Retain unaffected word text/geometry; order horizontal rows geometrically."""
    if not result.words:
        return list(existing)
    items = [w for i,w in enumerate(existing) if i not in result.removed] + list(result.words)
    rows = []
    for word in sorted(items, key=lambda w: (box(w)[1],box(w)[0])):
        x0,y0,x1,y1 = box(word)
        row = next((r for r in rows if abs((y0+y1)/2-r['center']) <= min(y1-y0,r['height'])*0.5),None)
        if row is None:
            rows.append(dict(center=(y0+y1)/2,height=y1-y0,words=[word]))
        else:
            row['words'].append(word)
    merged=[]
    for line,row in enumerate(rows):
        for order,word in enumerate(sorted(row['words'],key=lambda w:box(w)[0])):
            merged.append(replace(word,line=line,order=order))
    return merged
