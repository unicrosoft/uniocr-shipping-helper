"""Explicit address choices and a plain request assembled only from saved information."""
import re
from shipping_store import ShippingError


def recommended_origin(items,rules,current=''):
    if current.strip() or rules is None:return ''
    return rules.sinnaero if any('상조용품' in re.sub(r'\s+','',item.name) for item in items) else ''


def request_text(record):
    if record.shipment_type=='visit':raise ShippingError('방문출고는 배차 요청 대상이 아닙니다.')
    address=record.loading_place.strip()
    if not address:raise ShippingError('배차 요청문을 복사하려면 상차지를 먼저 선택하거나 정확한 주소를 입력해 주세요.')
    if not re.search(r'(?:로|길)\s*\d|(?:동|읍|면|리)\s*\d',address):
        raise ShippingError('상차지에 권역명만 있거나 주소를 확인할 수 없습니다. 정확한 상차지 주소를 입력한 뒤 복사해 주세요.')
    lines=['배차 요청',('★ 긴급' if record.urgent else ''),'거래처: '+(record.customer or '미정'),
        '상차지: '+address,'하차지: '+(record.unloading_place or '미정'),
        '상차 예정: '+(' '.join(v for v in (record.loading_date,record.loading_time) if v) or '미정'),
        '하차 예정: '+(' '.join(v for v in (record.unloading_date,record.unloading_time) if v) or '미정'),
        '도착 요청: '+(record.arrival_request or '미정'),'운송: '+{'unknown':'미정','own':'자차','hired':'용차'}[record.transport]]
    if record.driver:lines.append('기사: '+record.driver)
    if record.vehicle:lines.append('차량: '+record.vehicle)
    lines.append('품목 및 수량:')
    lines.extend(' · '.join(v for v in (item.name,item.specification,item.quantity+' '+item.unit,item.note) if v.strip()) for item in record.items)
    if record.special:lines.extend(('특이사항:',record.special))
    if record.dispatch_note:lines.extend(('배차 메모:',record.dispatch_note))
    return '\n'.join(v for v in lines if v)
