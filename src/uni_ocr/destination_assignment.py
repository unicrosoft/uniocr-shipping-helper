"""Destination-only evidence contract, additive to the existing assignment JSON.

The selection text is immutable OCR evidence. applied_value is the user's value
at Apply, not the final shipment value or an address verification result.
"""
from dataclasses import asdict, dataclass
from hashlib import sha256
from core import selection_text


@dataclass(frozen=True)
class Selection:
    source_id: str
    page: int
    version: str
    indices: tuple
    words: tuple
    image_digest: str
    text: str


def capture(packet, source_id, page_index, version, indices):
    if version not in ('used', 'initial'):
        raise ValueError('현재 OCR 표시 방식을 확인해 주세요.')
    source = next((s for s in packet.sources if s.id == source_id), None)
    page = next((p for p in source.pages if p.index == page_index), None) if source else None
    if page is None:
        raise ValueError('현재 출고의 원본 페이지를 찾지 못했습니다.')
    indices = tuple(indices)
    words = page.original_words if version == 'initial' else page.words
    if (not indices or any(type(i) is not int or not 0 <= i < len(words) for i in indices)
            or indices != tuple(sorted(set(indices)))):
        raise ValueError('원본 위 단어나 문구를 먼저 선택해 주세요.')
    selected = tuple(words[i] for i in indices)
    text = selection_text(selected)
    if not text.strip():
        raise ValueError('선택한 OCR 문구가 비어 있습니다.')
    return Selection(source_id, page_index, version, indices, selected, sha256(page.image).hexdigest(), text)


def scope(review):
    """Snapshot of the current record's members, never a global selected-record pointer."""
    record = review.value()
    return {'shipment_id': record.id, 'row_scope': review.classification.row_scope,
            'items': [asdict(item) for item in record.items]}


def assignment(packet, selected, value, before, target):
    if capture(packet, selected.source_id, selected.page, selected.version, selected.indices) != selected:
        raise ValueError('원본이나 OCR 근거가 달라졌습니다. 현재 원본에서 다시 선택해 주세요.')
    if not value.strip():
        raise ValueError('하차지 입력 후보가 비어 있습니다.')
    # Keep every existing reader's core keys and meanings. No schema/table change.
    return {'field': 'unloading_place', 'source_id': selected.source_id, 'page': selected.page,
            'version': selected.version, 'word_indices': list(selected.indices), 'text': selected.text,
            'method': 'manual_selection', 'before': before, 'applied_value': value, 'scope': target}


def location(selected):
    points = [point for word in selected.words for point in word.polygon]
    return (f'{selected.page + 1}쪽 · ' + ('처음 OCR' if selected.version == 'initial' else '검수 OCR') +
            f' · {len(selected.indices)}단어 · 원본 위치 '
            f'({min(p[0] for p in points):.0f}, {min(p[1] for p in points):.0f})–'
            f'({max(p[0] for p in points):.0f}, {max(p[1] for p in points):.0f})')
