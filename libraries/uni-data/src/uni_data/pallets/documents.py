"""AJ document, reviewed quantity and actual movement are independent revisions."""
from copy import deepcopy
from uuid import uuid4
from .common import database_read,ShippingError,timestamp,text,day,number,reason,operation,unpack,pack,UNCHANGED

AJ_FIELDS=('number','pallet_type','sent_day','arrival_day','quantity','direction','sender','destination','sender_contact','destination_contact','transport_company','vehicle','driver','phone','items','memo')
AJ_REQUIRED=('number','pallet_type','sent_day','quantity','direction','sender','destination')


def validate_document(v):
    if not isinstance(v,dict) or not {'fields','company','state','review','actual'}<=v.keys() or v.get('state') not in ('draft','ready','cancelled'):raise ShippingError('전표 저장 상태를 확인해 주세요.')
    fields=v.get('fields')
    if not isinstance(fields,dict) or set(fields)!=set(AJ_FIELDS):raise ShippingError('전표 입력 항목을 확인하지 못했습니다.')
    for value in fields.values():text(value)
    if v['company'] is not None and (not isinstance(v['company'],dict) or not {'id','name','business','revision'}<=v['company'].keys()):raise ShippingError('전표 업체의 보관 정보를 확인하지 못했습니다.')
    for key in ('review','actual'):
        confirmation=v[key]
        if confirmation is not None:
            if not isinstance(confirmation,dict) or not {'quantity','day','note','at','basis'}<=confirmation.keys() or not isinstance(confirmation['basis'],dict):raise ShippingError('전표 확인 이력을 읽지 못했습니다.')
            number(confirmation['quantity']);text(confirmation['note']);text(confirmation['at'])
            if key=='actual':day(confirmation['day'])
    if v['state']=='ready':
        if not v.get('company') or any(not fields[k].strip() for k in AJ_REQUIRED):raise ShippingError('정식 저장에는 우리 업체·전표번호·유형·발송일·수량·이동 방향·발송처·도착처가 필요합니다.')
        day(fields['sent_day']);day(fields['arrival_day'],optional=True);number(fields['quantity'])


class Documents:
    @database_read
    def document(self,identifier):
        row=self.c.execute('SELECT h.id,h.revision,r.payload_json FROM pallet_aj_documents h JOIN pallet_aj_revisions r ON r.document_id=h.id AND r.revision=h.revision WHERE h.id=?',(identifier,)).fetchone()
        if row is None:raise ShippingError('AJ 전표를 찾지 못했습니다.')
        v=unpack(row['payload_json']);validate_document(v)
        return dict(v,id=row['id'],revision=row['revision'])

    @database_read
    def documents(self):
        return [self.document(r[0]) for r in self.c.execute('SELECT id FROM pallet_aj_documents ORDER BY rowid')]

    def duplicate_documents(self,fields,company_id,*,exclude=None):
        number_=fields.get('number','').strip()
        return [d['id'] for d in self.documents() if d['id']!=exclude and d['state']!='cancelled' and number_ and d['fields']['number'].strip()==number_ and (d['company'] or {}).get('id','')==company_id]

    def company_snapshot(self,identifier):
        r=self.owner.references.get('companies',identifier)
        if r['state']!='ready' or not r['active']:raise ShippingError('사용 중인 정식 우리 업체를 선택해 주세요.')
        return dict(id=r['id'],name=r['display_name'],business=r['business_key'],revision=r['revision'])

    def save_document(self,values,*,company_id='',state='draft',identifier=None,revision=0,why='',operation_id=None,files=(),source=UNCHANGED):
        if type(revision) is not int or revision<0 or identifier is None and revision!=0:raise ShippingError('저장 이력을 다시 확인해 주세요.')
        op=operation(operation_id)
        if not isinstance(values,dict) or set(values)-set(AJ_FIELDS):raise ShippingError('전표 입력 항목을 다시 확인해 주세요.')
        fields={k:text(values.get(k,'')) for k in AJ_FIELDS}
        if state not in ('draft','ready'):raise ShippingError('임시 또는 정식 저장을 선택해 주세요.')
        with self.owner._transaction():
            if identifier is None and self.c.execute('SELECT 1 FROM pallet_aj_documents WHERE operation_id=?',(op,)).fetchone():raise ShippingError('이미 저장한 작업입니다. 목록에서 확인해 주세요.')
            old=self.document(identifier) if identifier else None
            if old and (old['revision']!=revision or old['state']=='cancelled'):raise ShippingError('이미 변경·취소된 전표입니다. 입력을 유지하고 다시 확인해 주세요.')
            if old:reason(why)
            company=(old['company'] if old and old['company'] and old['company']['id']==company_id else self.company_snapshot(company_id) if company_id else None)
            previous=self.source(identifier) if old else None
            if source is UNCHANGED:source=previous
            self.check_source(source,dict(company_id=company_id),previous)
            v=dict(fields=fields,company=company,state=state,review=deepcopy(old['review']) if old else None,actual=deepcopy(old['actual']) if old else None)
            validate_document(v)
            has_files=bool(files) or bool(source and source.get('proof_id')) or old and bool(self.files(identifier))
            if not company and not any(f.strip() for f in fields.values()) and not has_files and not source:raise ShippingError('내용이나 원본을 하나 이상 입력해 주세요.')
            identifier=identifier or uuid4().hex
            if old:self.c.execute('UPDATE pallet_aj_documents SET revision=revision+1 WHERE id=?',(identifier,))
            else:
                self.c.execute('INSERT INTO pallet_owners VALUES(?,?,?)',(identifier,'aj',timestamp()))
                self.c.execute('INSERT INTO pallet_aj_documents VALUES(?,?,?)',(identifier,1,op))
            self._insert_files(identifier,files);self.write_source(identifier,source,previous,copy_proof=True)
            self._write_document(identifier,revision+1,v,'전표 정정' if old else '전표 저장',why)
        return self.document(identifier)

    def document_basis(self,doc):
        return dict(fields=doc['fields'],company=doc['company'],files=self.file_basis(doc['id']),source=self.source(doc['id']))

    def document_health(self,doc):
        basis=self.document_basis(doc);warnings=[]
        for key,title in (('review','기재 수량 검수'),('actual','실제 이동 확인')):
            if not doc[key]:warnings.append(title+' 미확인')
            elif doc[key]['basis']!=basis:warnings.append(title+' 자료 변경 · 재확인 필요')
        if doc['actual'] and doc['review'] and number(doc['actual']['quantity'])!=number(doc['review']['quantity']):warnings.append('검수 수량과 실제 이동 수량 다름')
        link=self.source_health(basis['source'])
        if link:warnings.append(link)
        if doc['company']:
            try:
                r=self.owner.references.get('companies',doc['company']['id'])
                if r['business_key']!=doc['company']['business']:warnings.append('업체 연결 재확인 필요')
            except ShippingError:warnings.append('업체 연결 확인 필요')
        return warnings

    def _write_document(self,identifier,revision,value,action,why=''):
        self.c.execute('INSERT INTO pallet_aj_revisions VALUES(?,?,?,?,?)',(identifier,revision,timestamp(),action,pack(value)))
        self.event(identifier,action,dict(revision=revision,reason=why,quantity=value['fields']['quantity'],review=value['review'],actual=value['actual']))

    def confirm_document(self,identifier,revision,quantity,*,actual=False,effective_day='',note='',expected_basis=None):
        number(quantity)
        if actual:day(effective_day);reason(note)
        else:text(note)
        with self.owner._transaction():
            old=self.document(identifier)
            if old['revision']!=revision or old['state']!='ready':raise ShippingError('정식 저장한 최신 전표에서 확인해 주세요. 취소 전표는 확인할 수 없습니다.')
            basis=self.document_basis(old)
            if expected_basis is not None and basis!=expected_basis:raise ShippingError('확인 중 원본·연결 자료가 변경되었습니다. 입력을 유지하고 최신 자료를 다시 확인해 주세요.')
            v={k:deepcopy(v) for k,v in old.items() if k not in ('id','revision')}
            v['actual' if actual else 'review']=dict(quantity=quantity,day=effective_day if actual else '',note=note,at=timestamp(),basis=basis)
            self.c.execute('UPDATE pallet_aj_documents SET revision=revision+1 WHERE id=?',(identifier,))
            self._write_document(identifier,revision+1,v,'실제 이동 수량 확인' if actual else '기재 수량 검수')
        return self.document(identifier)

    def cancel_document(self,identifier,revision,*,why):
        reason(why)
        with self.owner._transaction():
            old=self.document(identifier)
            if old['revision']!=revision or old['state']=='cancelled':raise ShippingError('이미 변경·취소된 전표입니다. 다시 확인해 주세요.')
            v={k:deepcopy(v) for k,v in old.items() if k not in ('id','revision')};v['state']='cancelled'
            self.c.execute('UPDATE pallet_aj_documents SET revision=revision+1 WHERE id=?',(identifier,))
            self._write_document(identifier,revision+1,v,'전표 취소',why)
        return self.document(identifier)
