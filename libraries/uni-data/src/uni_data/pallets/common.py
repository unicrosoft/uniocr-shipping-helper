"""Shared validation and provenance for explicitly owned pallet services."""
from copy import deepcopy
from datetime import date
import hashlib
import json
import re
from uuid import uuid4
from ..shipping_store import ShippingError,timestamp,database_read

MAX_JSON=4*1024*1024
UNCHANGED=object()


def text(value):
    if not isinstance(value,str) or '\x00' in value:raise ShippingError('입력한 글자를 다시 확인해 주세요.')
    return value


def pack(value):
    try:result=json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False)
    except (ValueError,TypeError,OverflowError) as exc:raise ShippingError('저장할 파레트 입력 내용을 확인하지 못했습니다. 입력은 유지합니다.') from exc
    if len(result.encode('utf-8'))>MAX_JSON:raise ShippingError('파레트 기록의 내용이 너무 큽니다. 입력을 나누어 주세요.')
    return result


def unpack(value):
    try:
        if not isinstance(value,str) or len(value.encode('utf-8'))>MAX_JSON:raise ValueError()
        def invalid_constant(_):raise ValueError('Invalid JSON constant')
        data=json.loads(value,parse_constant=invalid_constant)
        if not isinstance(data,dict):raise ValueError()
        return data
    except (ValueError,TypeError,UnicodeError) as exc:raise ShippingError('파레트 기록의 저장 내용을 확인하지 못했습니다. 기존 자료는 보존합니다.') from exc


def number(raw,*,zero=False):
    text(raw)
    if not re.fullmatch(r'[0-9]{1,100}',raw):raise ShippingError('수량은 확인한 정수로 입력해 주세요. 미정이나 표현식을 추측하지 않습니다.')
    n=int(raw)
    if not zero and n==0:raise ShippingError('이동 수량은 1장 이상으로 입력해 주세요.')
    return n


def day(raw,*,optional=False):
    text(raw)
    if optional and not raw:return ''
    try:
        normalized=raw.replace('.','-')
        if date.fromisoformat(normalized).isoformat()!=normalized:raise ValueError()
        return normalized
    except ValueError:raise ShippingError('날짜를 연도·월·일까지 확인해 주세요. 미정인 날짜는 임시 저장할 수 있습니다.') from None


def operation(value=None):
    value=uuid4().hex if value is None else value
    if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{32}',value):raise ShippingError('저장 작업 정보를 확인하지 못했습니다. 입력을 유지하고 다시 열어 주세요.')
    return value


def reason(value):
    if not text(value).strip():raise ShippingError('정정·취소 사유를 입력해 주세요. 이전 기록은 보존합니다.')
    return value


def identity(snapshot):
    return {k:snapshot[k] for k in ('company_id','customer_id','place_id','company_business','customer_business','place_address')}


def master_snapshot(owner,company_id,customer_id,place_id,*,active=True):
    refs=owner.references
    company=refs.get('companies',company_id);customer=refs.get('customers',customer_id);place=refs.get('places',place_id)
    if place['customer_id']!=customer_id:raise ShippingError('선택한 거래처의 납품 장소를 선택해 주세요.')
    if any(r['state']!='ready' for r in (company,customer,place)):raise ShippingError('정식 저장한 업체·거래처·장소를 선택해 주세요.')
    if active and any(not r['active'] for r in (company,customer,place)):
        raise ShippingError('사용 중인 업체·거래처·장소만 새 계정이나 신규 출고에 사용할 수 있습니다.')
    return dict(company_id=company_id,customer_id=customer_id,place_id=place_id,
        company_revision=company['revision'],customer_revision=customer['revision'],place_revision=place['revision'],
        company_name=company['display_name'],customer_name=customer['name'],place_name=place['name'] or place['address'],
        company_business=company['business_key'],customer_business=customer['business_key'],place_address=place['address'],
        active=bool(company['active'] and customer['active'] and place['active']))


class Base:
    def __init__(self,owner):self.owner=owner
    @property
    def connection(self):return self.owner.connection
    @property
    def c(self):
        if self.owner.connection is None:raise ShippingError('닫힌 파레트 자료입니다. 다시 열어 주세요.')
        return self.owner.connection
    def event(self,identifier,action,payload):
        self.c.execute('INSERT INTO pallet_events(entity_id,at,action,payload_json) VALUES(?,?,?,?)',(identifier,timestamp(),action,pack(payload)))
    def owner_kind(self,identifier,expected=None):
        row=self.c.execute('SELECT kind FROM pallet_owners WHERE id=?',(identifier,)).fetchone()
        if row is None or expected is not None and row[0]!=expected:raise ShippingError('현재 파레트 기록의 소유 관계를 확인하지 못했습니다.')
        return row[0]
    @database_read
    def history(self,identifier):
        return [dict(r,payload=unpack(r['payload_json'])) for r in self.c.execute('SELECT * FROM pallet_events WHERE entity_id=? ORDER BY id',(identifier,))]
    @database_read
    def source(self,identifier):
        self.owner_kind(identifier)
        row=self.c.execute('SELECT * FROM pallet_source_links WHERE owner_id=?',(identifier,)).fetchone()
        return (unpack(row['snapshot_json']) or None) if row else None
    def source_health(self,snapshot):
        if snapshot is None:return ''
        try:
            fresh=self.capture_source(snapshot['shipment_id'],snapshot.get('proof_id'))
            # Viewing or changing an unrelated memo does not invalidate evidence.
            relevant=lambda v:{k:x for k,x in v.items() if k!='shipment_version'}
            if relevant(fresh)!=relevant(snapshot):return '출고·증빙 자료 변경 · 연결 재확인 필요'
        except (ShippingError,KeyError):return '복원·삭제 등으로 연결 확인 필요'
        return ''
    @database_read
    def capture_source(self,shipment_id,proof_id=None):
        from ..shipping_trash import assert_visible
        assert_visible(self.c,shipment_id)
        record=self.owner.get(shipment_id)
        ref=record.reference or {}
        if not all(ref.get(k) for k in ('company_id','customer_id','place_id')):raise ShippingError('기존 출고의 업체·거래처·납품 장소 연결을 먼저 확인해 주세요.')
        snapshot=dict(shipment_id=record.id,shipment_version=record.version,company_id=ref['company_id'],customer_id=ref['customer_id'],place_id=ref['place_id'],
            customer=record.customer,loading_date=record.loading_date,unloading_date=record.unloading_date,
            loading_place=record.loading_place,unloading_place=record.unloading_place,shipment_status=record.status,
            master_identity=identity(master_snapshot(self.owner,ref['company_id'],ref['customer_id'],ref['place_id'],active=False)),
            place_address=ref['place_address'],items=[vars(i) for i in record.items],proof_id=proof_id)
        if proof_id:
            from ..proof_storage import listing
            meta=next((f for f in listing(self.owner,shipment_id) if f['id']==proof_id and f['kind']=='pallet_slip'),None)
            if meta is None:raise ShippingError('현재 출고에 첨부된 파레트 전표를 직접 선택해 주세요.')
            # Lists/provenance checks read metadata, not image/PDF BLOBs.
            # The explicit save below loads and validates bytes before copying.
            snapshot.update(proof_revision=meta['revision'],proof_name=meta['name'],proof_sha256=meta['sha256'])
            from ..proof_review import read
            review=read(self.owner,shipment_id,proof_id)
            snapshot['proof_ocr']=dict(raw=review['raw'],comparison=review['comparison'],run_id=review['run_id'],state=review['state'])
        return snapshot
    def check_source(self,snapshot,scope,previous=None):
        if snapshot is None:return
        if not isinstance(snapshot,dict):raise ShippingError('출고 연결 후보를 다시 선택해 주세요.')
        if any(scope.get(k) and scope[k]!=snapshot.get(k) for k in ('company_id','customer_id','place_id')):
            raise ShippingError('현재 기록과 같은 업체·거래처·장소의 출고를 연결해 주세요.')
        if snapshot==previous:return  # Preserve unchanged historical evidence even after source changes.
        try:fresh=self.capture_source(snapshot['shipment_id'],snapshot.get('proof_id'))
        except KeyError:raise ShippingError('출고 연결 근거가 없습니다. 다시 선택해 주세요.') from None
        if snapshot!=fresh:raise ShippingError('선택한 출고·증빙이 변경되었습니다. 입력을 유지하고 후보를 다시 선택해 주세요.')
        if any(scope.get(k) and scope[k]!=snapshot[k] for k in ('company_id','customer_id','place_id')):
            raise ShippingError('현재 기록과 같은 업체·거래처·장소의 출고를 연결해 주세요.')
    def write_source(self,identifier,snapshot,previous,*,copy_proof=False):
        if snapshot==previous:return
        row=self.c.execute('SELECT revision FROM pallet_source_links WHERE owner_id=?',(identifier,)).fetchone()
        self.c.execute('INSERT INTO pallet_source_links VALUES(?,?,?) ON CONFLICT(owner_id) DO UPDATE SET snapshot_json=excluded.snapshot_json,revision=excluded.revision',
                       (identifier,pack(snapshot or {}),(row[0]+1) if row else 1))
        if copy_proof and snapshot and snapshot.get('proof_id'):
            from ..proof_storage import load
            self._insert_files(identifier,(load(self.owner,snapshot['shipment_id'],snapshot['proof_id']),))
        self.event(identifier,'출고 연결 변경',dict(before=previous,after=snapshot))
