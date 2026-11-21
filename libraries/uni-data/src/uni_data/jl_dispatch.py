"""Local dispatch drafts. No OCR mutation, network, routing or automatic fare estimates."""
from dataclasses import dataclass,fields
from datetime import date,datetime
from decimal import Decimal,InvalidOperation
import re

COMPANIES={'':'미지정','jiwoo':'(주)지우','hyundai':'(주)현대크린상사'}
METHODS={'unknown':'미지정','jl':'제이엘','gosok':'고쏙'}
PROFILE_COLUMNS=('shipping_company','dispatch_method')


@dataclass
class Draft:
    customer:str=''
    loading_place:str=''
    unloading_place:str=''
    pallet_kind:str=''
    pallet_specification:str=''
    pallet_quantity:str=''
    boxes:str=''
    vehicle:str=''
    goods:str=''
    destination_phone:str=''
    loading_date:str=''
    loading_time:str=''
    unloading_date:str=''
    unloading_time:str=''
    delivery:str=''
    reference_fare:str=''
    payment:str=''
    special:str=''
    include_company:bool=False
    date_confirmed:bool=False
    date_basis:str=''
    body:str=''


@dataclass
class Confirmation:
    driver:str=''
    vehicle:str=''
    phone:str=''
    confirmed_fare:str=''
    payment:str=''
    note:str=''
    confirmed_at:str=''


def decode(cls,data):
    from .shipping_store import ShippingError
    if not isinstance(data,dict) or set(data)!={f.name for f in fields(cls)}:
        raise ShippingError('배차 기록의 형식을 확인하지 못했습니다. 원본과 기존 저장 내용은 유지합니다.')
    value=cls(**data)
    for f in fields(cls):
        item=getattr(value,f.name)
        if f.name in ('include_company','date_confirmed'):
            if type(item) is not bool:raise ShippingError('배차 확인 값을 다시 선택해 주세요.')
        elif not isinstance(item,str) or '\x00' in item:
            raise ShippingError('배차 입력 내용을 확인해 주세요.')
    return value


def amount(text):
    if not isinstance(text,str):return None
    match=re.fullmatch(r'\s*((?:0|[1-9]\d*)|(?:[1-9]\d{0,2}(?:,\d{3})+))\s*원?\s*',text)
    if not match:return None
    raw=match[1].replace(',','')
    if len(raw)>19:return None
    value=int(raw)
    return value if value<=9223372036854775807 else None


def quantity(text):
    if not isinstance(text,str) or not re.fullmatch(r'(?:0|[1-9]\d*)(?:\.\d+)?',text.strip()):return None
    try:
        value=Decimal(text.strip())
        return value if value>0 else None
    except InvalidOperation:return None


def phone(text):
    return isinstance(text,str) and bool(re.fullmatch(r'\+?[0-9 ()-]+',text.strip())) and 9<=len(re.sub(r'\D','',text))<=15


def exact_address(text):
    return bool(re.search(r'(?:로|길)\s*\d|(?:동|읍|면|리)\s*\d',text))


def seed(record):
    """Only reuse stored values. Leave ambiguous contacts/pallets/fares for the user."""
    values=[]
    for item in record.items:
        match=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(박스|box|BOX|상자)?\s*',item.quantity)
        if not match or (item.unit or (match[2] if match else '')) not in ('박스','box','BOX','상자'):
            values=[];break
        values.append(Decimal(match[1]))
    boxes=format(sum(values),'f') if values and sum(values)>0 else ''
    return Draft(destination_phone=(record.reference or {}).get('phone',''), customer=record.customer,loading_place=record.loading_place,unloading_place=record.unloading_place,
        boxes=boxes,vehicle=record.vehicle,goods=' / '.join(dict.fromkeys(i.name for i in record.items)),
        loading_date=record.loading_date,loading_time=record.loading_time,
        unloading_date=record.unloading_date,unloading_time=record.unloading_time,delivery=record.arrival_request,special=record.special)


def issues(draft,company,method,*,held_dates=(),companies=None):
    errors=[]
    if company not in (COMPANIES if companies is None else companies) or not company:errors.append('출고 회사')
    if method!='jl':errors.append('배차 수단을 제이엘로 선택')
    for field,caption in (('customer','상호'),('loading_place','상차지'),('unloading_place','하차지'),
            ('vehicle','차량 종류'),('goods','물품'),('payment','운임 지급 조건'),('special','특이사항 확인(없으면 없음)')):
        if not getattr(draft,field).strip():errors.append(caption)
    if draft.loading_place.strip() and not exact_address(draft.loading_place):errors.append('정확한 상차지 주소')
    if not phone(draft.destination_phone):errors.append('하차지 연락처')
    if not draft.pallet_quantity.strip() and not draft.boxes.strip():errors.append('화물 수량(파레트 또는 박스 수)')
    for value,caption in ((draft.pallet_quantity,'파레트 수량'),(draft.boxes,'박스 수')):
        if value.strip() and quantity(value) is None:errors.append(caption+'(양수)')
    if draft.pallet_quantity.strip() and not draft.pallet_kind.strip():errors.append('파레트 종류')
    if (draft.pallet_kind.strip() or draft.pallet_specification.strip()) and not draft.pallet_quantity.strip():errors.append('파레트 수량')
    if amount(draft.reference_fare) is None:errors.append('기존 운임비(0 이상의 정수 원)')
    try:
        if date.fromisoformat(draft.loading_date).isoformat()!=draft.loading_date:raise ValueError()
    except (ValueError,TypeError):errors.append('유효한 상차일')
    from .shipping_arrival import minute
    if minute(draft.loading_time) is None:errors.append('정확한 상차시간')
    if draft.unloading_date or 'unloading_date' in held_dates:
        try:
            if date.fromisoformat(draft.unloading_date).isoformat()!=draft.unloading_date:raise ValueError()
        except (ValueError,TypeError):errors.append('유효한 하차일')
    if draft.unloading_time and (not draft.unloading_date or minute(draft.unloading_time) is None):errors.append('유효한 하차일·시간')
    if held_dates and not draft.date_confirmed:errors.append('연도 확인 필요 날짜의 사용자 확인')
    return list(dict.fromkeys(errors))


def text(draft,company,*,companies=None):
    lines=[]
    if draft.include_company:lines.append('출고 회사 : '+(COMPANIES if companies is None else companies).get(company,'미지정'))
    lines.extend(('상호 : '+draft.customer,'상차지 : '+draft.loading_place,'하차지 : '+draft.unloading_place))
    if draft.pallet_quantity.strip():
        kind='AJ' if draft.pallet_kind.strip() in ('AJ','아주','아주파레트','아주파렛트') else draft.pallet_kind.strip()
        lines.append('파레트 : '+' '.join(v for v in (kind,draft.pallet_quantity.strip()+'p',draft.pallet_specification.strip().lower()) if v))
    if draft.boxes.strip():lines.append('박스 수 : '+draft.boxes.strip()+'box')
    lines.extend(('차량 : '+draft.vehicle,'물품 : '+draft.goods,'하차지 전화번호 : '+draft.destination_phone))
    lines.append((draft.loading_date+' '+draft.loading_time+' 상차').strip())
    if draft.unloading_date:lines.append('하차 예정 : '+draft.unloading_date+(' '+draft.unloading_time if draft.unloading_time else ''))
    if draft.delivery.strip():lines.append('하차일시 및 배송 조건 : '+draft.delivery)
    fare=amount(draft.reference_fare)
    lines.extend(('기존 운임비 : '+(f'{fare:,}원' if fare is not None else draft.reference_fare)+' *'+draft.payment,
        '특이사항 : '+draft.special,'배차부탁드립니다!'))
    return '\n\n'.join(lines)


def copy_issues(draft,company,method,*,held_dates=(),companies=None):
    result=issues(draft,company,method,held_dates=held_dates,companies=companies)
    if not draft.body.strip():result.append('요청문 본문 생성')
    # Free prose may be edited, but removing/changing essential values must not bypass validation.
    compact=lambda value:re.sub(r'\s','',value)
    required=[draft.customer,draft.loading_place,draft.unloading_place,draft.vehicle,draft.goods,
        draft.destination_phone,draft.loading_date,draft.loading_time,draft.payment,draft.special]
    required.extend((draft.unloading_date,draft.unloading_time))
    if amount(draft.reference_fare) is not None:required.append(f'{amount(draft.reference_fare):,}원')
    if draft.pallet_quantity.strip():
        required.append(draft.pallet_quantity.strip()+'p')
        required.append('AJ' if draft.pallet_kind.strip() in ('AJ','아주','아주파레트','아주파렛트') else draft.pallet_kind.strip())
        required.append(draft.pallet_specification.strip().lower())
    if draft.include_company:required.append((COMPANIES if companies is None else companies).get(company,'미지정'))
    if draft.boxes.strip() and not re.search(r'(?i)(?<![\d.])'+re.escape(draft.boxes.strip())+r'\s*(?:box|박스|상자)(?![A-Za-z\d])',draft.body):
        result.append('본문의 박스 수 일치(부분 숫자 일치 제외)')
    if draft.delivery.strip():required.append(draft.delivery)
    if draft.body.strip() and any(v.strip() and compact(v) not in compact(draft.body) for v in required):
        result.append('본문의 필수 정보 일치(입력칸 수정 후 요청문 다시 생성)')
    return result


def confirmation_issues(value):
    errors=[]
    for field,caption in (('driver','기사명'),('vehicle','차량정보')):
        if not getattr(value,field).strip():errors.append(caption)
    if not phone(value.phone):errors.append('기사 전화번호')
    if amount(value.confirmed_fare) is None:errors.append('확정 운임비(0 이상의 정수 원)')
    if value.confirmed_at:
        try:
            if 'T' not in value.confirmed_at and ' ' not in value.confirmed_at:raise ValueError()
            datetime.fromisoformat(value.confirmed_at)
        except ValueError:errors.append('배차 확정 시각')
    return errors
