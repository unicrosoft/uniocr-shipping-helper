"""Read-only lookup of a saved 3.7 row against its unchanged archived OCR page."""
from dataclasses import dataclass
from io import BytesIO
import math
from statistics import median
from PIL import Image
import numpy as np
from request_layout import bounds
from request_tables import table_sections,extract_instructions,text
from shipping_store import ShippingError


@dataclass(frozen=True)
class RowLocation:
    source_id: str
    page: int
    row: int
    row_count: int
    box: tuple  # left, top, right, bottom in the archived image's native pixels


def _line(pixels,left,right,low,high,preferred):
    """Snap to a visible cell rule, otherwise retain a bounded OCR-derived cut."""
    x1=max(0,int(left+.12*(right-left)));x2=min(pixels.shape[1],int(right-.12*(right-left)))
    y1=max(0,int(math.ceil(low)));y2=min(pixels.shape[0],int(math.floor(high))+1)
    if x2>x1 and y2>y1:
        hits=np.flatnonzero((pixels[y1:y2,x1:x2]<160).mean(axis=1)>.7)+y1
        if len(hits):return float(min(hits,key=lambda y:abs(y-preferred)))
    return min(high,max(low,preferred))


def locate_row(packet,scope,dictionary=()):
    """No ordinal-only guesses, reclassification, network, writes, or OCR calls."""
    try:return _locate(packet,scope,dictionary)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError,MemoryError,ShippingError):return None


def _locate(packet,scope,dictionary):
    if not isinstance(scope,dict):return None
    if any(type(scope.get(k)) is not int for k in ('page','row','row_count')):return None
    if scope['page']<0 or not 1<=scope['row']<=scope['row_count']:return None
    sources=[s for s in packet.sources if s.id==scope.get('source_id')]
    if len(sources)!=1:return None
    pages=[p for p in sources[0].pages if p.index==scope['page']]
    if len(pages)!=1:return None
    page=pages[0]
    for key in ('quantity_words','table_words'):
        indices=scope.get(key)
        if (not isinstance(indices,list) or not indices or len(set(indices))!=len(indices) or
                any(type(i) is not int or not 0<=i<len(page.words) for i in indices)):return None
    from request_dictionary import validated_rules,DictionaryEntry
    from request_classification import ALIASES,EXTRA_ALIASES
    entries=tuple(DictionaryEntry(**r) if isinstance(r,dict) else r for r in dictionary)
    rules={r.expression:r.target for r in validated_rules(entries) if r.kind=='label'}
    aliases={**EXTRA_ALIASES,**ALIASES,**rules};builtins=(set(ALIASES)|set(EXTRA_ALIASES))-set(rules)
    _,excluded=extract_instructions(page,aliases,rules)
    matches=[]
    for section in table_sections(page,aliases,excluded,builtins):
        header={i for h in section['band'] for i,_ in h[0]}
        if header!=set(scope['table_words']):continue
        active=[]
        for j,anchor in enumerate(section['anchors']):
            lo,hi=section['cuts'][j:j+2]
            cells=[[e for e in c if lo<=(bounds([e])[1]+bounds([e])[3])/2<hi] for c in section['columns']]
            if not any(text(c).strip() in ('계','합계','총계','총합계') for c in cells):active.append((j,anchor))
        if len(active)!=scope['row_count']:continue
        j,anchor=active[scope['row']-1]
        if {i for i,_ in anchor[2]}!=set(scope['quantity_words']):continue
        lo,hi=section['cuts'][j:j+2]
        entries=[e for c in section['columns'] for e in c if lo<=(bounds([e])[1]+bounds([e])[3])/2<hi]
        matches.append((section,j,anchor,entries))
    if len(matches)!=1:return None
    section,j,anchor,entries=matches[0];anchors=section['anchors'];box=anchor[0]
    if not all(math.isfinite(v) for v in box) or box[2]<=box[0] or box[3]<=box[1]:return None
    with Image.open(BytesIO(page.image)) as image:
        if image.size!=(page.width,page.height):return None
        pixels=np.asarray(image.convert('L'))
    column=section['quantity_col'];left,right=section['boundaries'][column:column+2]
    low=anchors[j-1][0][3] if j else section['bottom']
    top=_line(pixels,left,right,low,box[1],section['cuts'][j])
    gaps=[(b[0][1]+b[0][3]-a[0][1]-a[0][3])/2 for a,b in zip(anchors,anchors[1:])]
    height=median(gaps) if gaps else 3*max(1,box[3]-box[1])
    high=anchors[j+1][0][1] if j+1<len(anchors) else min(page.height,section['end'],(box[1]+box[3]+height)/2)
    if low>box[1] or high<box[3]:return None
    preferred=section['cuts'][j+1]
    bottom=_line(pixels,left,right,box[3],high,preferred if math.isfinite(preferred) else high)
    row_box=bounds(entries) if entries else box
    rectangle=(max(0.,min(section['boundaries'][0],row_box[0])),max(0.,top),
               min(float(page.width),max(section['boundaries'][-1],row_box[2])),min(float(page.height),bottom))
    if not all(math.isfinite(v) for v in rectangle) or rectangle[2]<=rectangle[0] or rectangle[3]<=rectangle[1]:return None
    return RowLocation(sources[0].id,page.index,scope['row'],scope['row_count'],rectangle)
