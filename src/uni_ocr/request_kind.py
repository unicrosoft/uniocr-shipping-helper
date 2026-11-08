"""Printed document titles define intake roles, without guessing company roles."""
from dataclasses import replace
import re
from request_tables import blocks,text
from request_layout import bounds


def identified_kind(page):
    titles=[re.sub(r'\s','',text(group)) for group in blocks(page)
            if bounds(group)[1]<page.height*.4]
    if any(re.match(r'^(?:생산[/·]?출고요청서|출고요청서?)',s) for s in titles):return 'request'
    if '발주서' in titles:return 'manual'
    if '거래명세서' in titles:return 'attachment'
    return None


def page_kind(page):
    return identified_kind(page) or 'request'


def source_pages(source):
    """Untitled PDF continuation pages inherit their own document's printed title."""
    kinds=[identified_kind(page) for page in source.pages]
    current=next((kind for kind in kinds if kind is not None),'request')
    for page,kind in zip(source.pages,kinds):
        current=kind or current
        yield page,current


def packet_kind(packet):
    kinds={kind for s in packet.sources for _,kind in source_pages(s)}
    if 'request' in kinds:return 'request'
    return 'manual' if 'manual' in kinds else 'attachment'


def classification_packet(packet):
    """Leave original packet intact; evidence keeps every page and its indices."""
    sources=[]
    for source in packet.sources:
        pages=tuple(p for p,kind in source_pages(source) if kind=='request')
        if pages:sources.append(replace(source,pages=pages))
    return replace(packet,sources=tuple(sources))
