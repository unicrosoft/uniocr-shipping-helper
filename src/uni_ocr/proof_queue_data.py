"""Read-only queue projections over existing inquiry, calendar and proof decisions."""
from dataclasses import dataclass
from shipping_store import ShippingError
from shipping_query import identifiers,read_snapshot
from uni_data.shipping_store import database_read
from uni_data import proof_review


@dataclass(frozen=True)
class ReviewScope:
    mode:str
    day:str
    sort:str
    group:str
    policy:object
    inquiry:object=None
    caption:str=''


@database_read
def capture(store,scope):
    with read_snapshot(store):
        if scope.mode=='search':return identifiers(store,scope.inquiry,policy=scope.policy)
        if scope.mode!='day':raise ShippingError('검수할 조회 화면을 다시 선택해 주세요.')
        from regional_calendar import ordered
        from shipping_dashboard import attach_context,project
        rows=store.list(on_date=scope.day,dispatch_policy=scope.policy)
        rows=ordered(rows,scope.day,scope.sort,scope.policy.now)
        states=proof_review.summaries(store,[r['id'] for r in rows])
        for row in rows:row['proof_status']=states.get(row['id'],{})
        attach_context(store,rows)
        return tuple(dict.fromkeys(row['id'] for row in project(rows,scope.day)[scope.group]))


@database_read
def rows(store,identities):
    """Metadata only, in the immutable session order, including resolved records."""
    from shipping_completion import summaries as completion
    with read_snapshot(store):
        values=store.list(identifiers=identities)
        states=proof_review.summaries(store,identities)
        finished=completion(store,values,states)
        by_id={row['id']:row for row in values}
        result=[]
        for identity in identities:
            row=by_id.get(identity)
            if row is None:
                result.append({'id':identity,'customer':'현재 조회할 수 없는 출고','unavailable':True,
                               'proof_status':{'warning':False,'reasons':[],'caption':'휴지통·변경 상태 확인 필요'}})
                continue
            row['proof_status']=states.get(identity,{'warning':False,'reasons':[],'caption':''})
            row['work_complete']=finished.get(identity,{}).get('complete',False)
            result.append(row)
        return result


def distinct_reasons(row):
    return tuple(dict.fromkeys(row.get('proof_status',{}).get('reasons',())))


def short_reasons(row):
    reasons=distinct_reasons(row)
    return (*reasons[:2],*(('외 '+str(len(reasons)-2)+'건의 증빙 사유',) if len(reasons)>2 else ()))
