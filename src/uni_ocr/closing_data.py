"""Read-only closing projections. No migrations, OCR execution, or business writes."""
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from datetime import datetime
import json
import sqlite3

from shipping_store import ShippingError, ShippingStore, STATUSES, TASK_STATES
from shipping_query import Inquiry, identifiers, read_snapshot,stamp_day
from uni_data.sqlite import connect
from uni_data.shipping_store import APPLICATION_ID, SCHEMA_VERSION
from uni_data import proof_review, jl_storage, jl_fares
from jl_dispatch import COMPANIES,METHODS,Confirmation,decode,amount,confirmation_issues

REPORTS={'pallet':'파레트 증빙·마감 현황표', 'gosok':'고쏙 사용자 저장 확정 운임 내역표',
         'jl':'제이엘 사용자 저장 확정 운임 내역표'}
BASES={'loading':'상차 예정일','unloading':'하차 예정일','confirmed':'배차 확정일'}
PALLETS={'unknown':'미확인','yes':'있음','no':'없음'}


@dataclass(frozen=True)
class ReportSpec:
    kind:str='pallet'
    basis:str='loading'
    start:str=''
    end:str=''
    company:str='all'

    def inquiry(self,companies=None):
        if self.kind not in REPORTS or self.basis not in BASES or (self.kind=='pallet' and self.basis=='confirmed'):
            raise ShippingError('출력 자료와 날짜 기준을 다시 선택해 주세요.')
        if not self.start or not self.end:
            raise ShippingError('조회 시작일과 종료일을 지정해 주세요.')
        result=Inquiry(company=self.company,method='all' if self.kind=='pallet' else self.kind,
            date_basis=self.basis,start=self.start,end=self.end,
            sort={'loading':'loading','unloading':'arrival','confirmed':'confirmed'}[self.basis])
        result.validate(companies)
        return result


class Cancelled(Exception):pass


def check_stop(stop):
    if stop is not None and stop.is_set():raise Cancelled()


class Reader:
    """Only the existing read methods; the connection itself refuses writes."""
    company_choices=ShippingStore.company_choices
    get=ShippingStore.get
    list=ShippingStore.list

    def __init__(self,path):
        self.connection=connect(path,readonly=True)
        try:
            if (self.connection.execute('PRAGMA application_id').fetchone()[0]!=APPLICATION_ID or
                    self.connection.execute('PRAGMA user_version').fetchone()[0]!=SCHEMA_VERSION):
                raise ShippingError('현재 출고 프로그램에서 자료 형식을 확인한 뒤 다시 조회해 주세요. 출력에서 형식을 변경하지 않습니다.')
        except Exception:
            self.connection.close();raise


@contextmanager
def opened(path,stop=None,*,reader_type=Reader):
    reader=None
    try:
        reader=reader_type(path)
        reader.connection.set_progress_handler(lambda: int(stop is not None and stop.is_set()),1000)
        check_stop(stop)
        with read_snapshot(reader):yield reader
    except sqlite3.Error as exc:
        check_stop(stop)
        raise ShippingError('출력 자료를 읽지 못했습니다. 기존 데이터는 변경하지 않았습니다. 다시 조회해 주세요.') from exc
    finally:
        if reader is not None:reader.connection.close()


def _json(value):
    try:return json.loads(value)
    except (ValueError,TypeError):raise ShippingError('저장된 출력 근거를 확인하지 못했습니다. 기존 자료는 유지합니다.') from None


def _task_caption(tasks,family,title):
    matching=[t for t in tasks if (family is not None and t.get('family')==family) or (not t.get('family') and t['title'].strip()==title)]
    if not matching:return '연결 업무 없음 · 확인 필요'
    return ' / '.join(dict.fromkeys(('제외' if t['excluded'] else TASK_STATES.get(t['state'],'확인 필요')) for t in matching))


def collect(reader,spec,stop=None,*,missing_date=False):
    """One read snapshot, all matched IDs; never reads proof original/OCR BLOBs."""
    companies=reader.company_choices()
    if missing_date:
        from shipping_query import undated_identifiers
        ids=undated_identifiers(reader,spec.inquiry(companies))
    else:ids=identifiers(reader,spec.inquiry(companies))
    check_stop(stop)
    records=[]
    for offset in range(0,len(ids),200):
        check_stop(stop);records.extend(reader.list(identifiers=ids[offset:offset+200]))
    by_id={r['id']:r for r in records}
    params=(json.dumps(ids),);clause=' IN (SELECT value FROM json_each(?))'
    c=reader.connection
    # identifiers() installs the existing inquiry_day function. Reuse its date
    # holds/reclassification rules for the other displayed schedule as well.
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    from uni_data.request_intake import projection
    intake_join,_=projection(c,known_tables=tables)
    archive_join=' LEFT JOIN request_bundles bundle ON bundle.shipment_id=s.id' if 'request_bundles' in tables else ''
    traces="COALESCE(json_extract(bundle.classification_json,'$.date_provenance'),'{}')" if archive_join else "'{}'"
    edits="COALESCE(intake.assignments_json,'[]')" if intake_join else "'[]'"
    args='s.loading_date,s.unloading_date,s.visit_date,'+traces+','+edits
    dates={r['id']:dict(r) for r in c.execute("SELECT s.id,inquiry_day('loading_date',"+args+") AS loading_verified,inquiry_day('unloading_date',"+args+") AS unloading_verified FROM shipments s"+intake_join+archive_join+' WHERE s.id'+clause,params)}
    tasks=defaultdict(list)
    for t in c.execute('SELECT t.*,p.family FROM tasks t LEFT JOIN proof_tasks p ON p.task_id=t.id WHERE t.shipment_id'+clause+' ORDER BY t.position',params):
        tasks[t['shipment_id']].append(dict(t))
    pallet={r['shipment_id']:dict(r) for r in c.execute('SELECT * FROM proof_pallets WHERE shipment_id'+clause,params)}
    proof_states=proof_review.summaries(reader,ids)
    from shipping_completion import summaries as completion
    complete=completion(reader,records,proof_states)
    files=defaultdict(list)
    for f in c.execute("SELECT f.id,f.shipment_id,f.name,f.revision,f.sha256,h.run_id,h.state,h.verified_at,h.verified_key,h.compared_key,h.outcome FROM proof_files f LEFT JOIN proof_review_heads h ON h.proof_id=f.id WHERE f.kind='pallet_slip' AND f.deleted_at='' AND f.shipment_id"+clause+' ORDER BY f.created_at,f.id',params):
        files[f['shipment_id']].append(dict(f))
    confirmations={r['shipment_id']:dict(r) for r in c.execute('SELECT * FROM jl_confirmations WHERE shipment_id'+clause,params)} if spec.kind!='pallet' else {}
    first_confirmed={r['shipment_id']:r['at'] for r in c.execute('SELECT shipment_id,MIN(at) AS at FROM jl_events WHERE action=? AND shipment_id'+clause+' GROUP BY shipment_id',('배차 완료 · 기사 배정 확인',*params))} if spec.kind!='pallet' else {}
    snapshots={};items=defaultdict(list)
    if spec.kind!='pallet':
        for r in c.execute('SELECT shipment_id,after_json FROM jl_events WHERE action=? AND shipment_id'+clause+' ORDER BY id',(jl_fares.SNAPSHOT_ACTION,*params)):
            try:
                value=_json(r['after_json'])
                if value.get('contract')==1 and value.get('confirmation_revision')==confirmations.get(r['shipment_id'],{}).get('revision'):
                    snapshots[r['shipment_id']]=value
            except (ShippingError,AttributeError):snapshots[r['shipment_id']]={}
        for i in c.execute('SELECT * FROM items WHERE shipment_id'+clause+' ORDER BY position',params):
            items[i['shipment_id']].append({k:i[k] for k in ('name','quantity','unit','specification','note')})
    result=[]
    for identity in ids:
        check_stop(stop);r=by_id[identity]
        if r['shipping_company'] not in companies or r['dispatch_method'] not in METHODS or r['status'] not in STATUSES:
            raise ShippingError('저장된 회사·배차 수단·출고 상태를 확인하지 못했습니다. 기존 자료는 유지합니다.')
        r.update(dates[identity])
        r.update(tasks=tasks[identity],pallet=pallet.get(identity,{}).get('state','unknown'),files=files[identity],
                 proof_status=proof_states.get(identity,{'warning':False,'reasons':[]}),
                 complete=complete.get(identity,{}).get('complete',False),
                 slip_task=_task_caption(tasks[identity],'slip','전표 마감'),
                 receipt_task=_task_caption(tasks[identity],None,'배차 접수'),fare=None,confirmation=None,
                 warnings=[],saved_condition=None,confirmation_date='')
        if r['pallet'] not in PALLETS:raise ShippingError('저장된 파레트 출고 구분을 확인하지 못했습니다. 기존 자료는 유지합니다.')
        if spec.kind!='pallet':
            entry=confirmations.get(identity)
            if entry:
                try:
                    value=decode(Confirmation,_json(entry['payload_json']))
                    price=amount(value.confirmed_fare)
                    if price is None or price!=entry['confirmed_fare_won']:raise ShippingError('운임 확인 필요')
                    r.update(fare=price,confirmation=asdict(value),confirmation_date=stamp_day(value.confirmed_at or first_confirmed.get(identity) or entry['recorded_at']))
                    r['warnings'].extend(confirmation_issues(value))
                    saved=snapshots.get(identity,{}).get('shipment')
                    if isinstance(saved,dict):
                        r['saved_condition']=saved
                        changed=[k for k in jl_fares.FIELDS if saved.get(k,'')!=r.get(k,'')]
                        if saved.get('items',[])!=items[identity]:changed.append('items')
                        if changed:
                            from uni_data.jl_review import CAPTIONS
                            r['warnings'].append('확정 후 출고 조건 변경 · '+', '.join(CAPTIONS.get(k,{'dispatch_note':'배차 메모'}.get(k,'운송 조건')) for k in changed))
                    else:r['warnings'].append('확정 당시 출고 조건 기록 확인 필요')
                except (ShippingError,ValueError,TypeError,KeyError):r['warnings'].append('확정 운임 저장값 확인 필요')
            else:r['warnings'].append('확정 운임 기록 없음')
        result.append(r)
    return {'companies':companies,'spec':spec,'created_at':datetime.now().astimezone().isoformat(timespec='seconds'),'rows':result}


def details(reader,row,spec,stop=None):
    """No original document bytes. OCR candidates stay literal and unconfirmed."""
    current=reader.get(row['id'])
    if current.version!=row['version']:
        raise ShippingError('조회 후 출고 정보가 바뀌었습니다. 다시 조회해 주세요. 기존 자료는 유지합니다.')
    data={'files':[],'events':[],'draft':None,'manual':None,'review':None,'warnings':[]}
    if spec.kind=='pallet':
        for f in row['files']:
            check_stop(stop)
            meta=reader.connection.execute('SELECT revision,deleted_at FROM proof_files WHERE id=? AND shipment_id=?',(f['id'],row['id'])).fetchone()
            head=reader.connection.execute('SELECT run_id,state,verified_at FROM proof_review_heads WHERE proof_id=?',(f['id'],)).fetchone()
            if not meta or meta['deleted_at'] or meta['revision']!=f['revision'] or not head or any(head[k]!=f[k] for k in ('run_id','state','verified_at')):
                raise ShippingError('조회 후 증빙이 바뀌었습니다. 다시 조회해 주세요.')
            # proof_review.read currently selects the original BLOB in file_row. Fetch
            # only OCR JSON here; comparison and expected-key use existing pure rules.
            run=reader.connection.execute('SELECT raw_json FROM proof_ocr_runs WHERE id=? AND proof_id=?',(f['run_id'],f['id'])).fetchone()
            raw=proof_review.validate_raw(_json(run['raw_json'])) if run and run['raw_json'] else None
            from uni_data.proof_comparison import compare
            comparison=compare(current,raw['pages'],kind='pallet_slip') if raw else None
            status=f['state'] or 'pending'
            expected=proof_review.key(reader,current,'pallet_slip')
            if (f['verified_at'] and f['verified_key']!=expected) or (f['compared_key'] and f['compared_key']!=expected):status='stale'
            candidates=[v for v in (comparison or {}).get('fields',[]) if v['field'].startswith('파레트 ')]
            data['files'].append({**f,'state':status,'candidates':candidates,'notice':(comparison or {}).get('missing',[])})
        data['events']=[dict(e) for e in reader.connection.execute('SELECT at,action,payload_json FROM proof_events WHERE shipment_id=? ORDER BY id',(row['id'],))]
        data['events'] += [dict(e) for e in reader.connection.execute('SELECT at,action,note FROM proof_review_events WHERE shipment_id=? ORDER BY id',(row['id'],))]
    else:
        try:
            draft,_=jl_storage.read(reader,row['id']);data['draft']=asdict(draft) if draft else None
            from uni_data import jl_review
            value,_=jl_review.read(reader,row['id']);data['manual']=value['manual'];data['review']=value
        except ShippingError:data['warnings'].append('요청문·참고 운임 기록 확인 필요')
        data['events']=[dict(e) for e in reader.connection.execute('SELECT at,action,before_json,after_json FROM jl_events WHERE shipment_id=? ORDER BY id',(row['id'],))]
    return data


def total(snapshot):
    rows=snapshot['rows']
    if snapshot['spec'].kind=='pallet':
        return f"출고 {len(rows)}건 · 첨부 전표 {sum(len(r['files']) for r in rows)}개 · 파레트 수량 합계 미산출"
    known=[r['fare'] for r in rows if r['fare'] is not None]
    value=f'{sum(known):,}원' if known else '미산출'
    return f'확정 운임 저장 {len(known)}건 / 금액 미저장 {len(rows)-len(known)}건 · 저장 확정 운임 단순 합계 {value} · 실제 청구·지급 합계 아님'
