"""Day schedules and all-period delivery work; metadata-only, no stored changes.

Other cards deliberately retain the legacy day membership and dispatch policy.
The same collector owns the visible cards and continuous-review identities.
"""
from uni_data.shipping_store import database_read
from uni_data.shipping_query import read_snapshot
from uni_data.shipping_trash import visible_clause
from shipping_dashboard import attach_context,project,needs_delivery
from shipping_priority import valid_day
from regional_calendar import ordered


def schedule_reasons(row,day):
    holds=row.get('dashboard_date_holds',row.get('dispatch_date_holds',()))
    fields=(('visit','visit_date'),) if row['shipment_type']=='visit' else (('loading','loading_date'),('unloading','unloading_date'))
    return tuple(reason for reason,field in fields if field not in holds and valid_day(row.get(field))==day)


def delivery_caption(row,day):
    visiting=row['shipment_type']=='visit'
    due=row['visit_date'] if visiting else row['unloading_date']
    return ('지난 미확인' if due<day else '선택일 미확인')+' · '+due+(' 방문' if visiting else ' 하차')


def caption(group,day):
    if group=='all':return day+' 일정 · 상차·하차·방문 기준'
    if group=='delivery':return day+'까지 전체 기간 · 배송·수령 미확인'
    from shipping_dashboard import CARDS
    return day+' 관련 · '+CARDS[group][0]+' · 기존 기준'


@database_read
def collect(store,day,sort,policy):
    if not valid_day(day):
        from shipping_store import ShippingError
        raise ShippingError('조회 날짜를 다시 선택해 주세요. 기존 자료는 변경하지 않았습니다.')
    with read_snapshot(store):
        legacy=store.list(on_date=day,dispatch_policy=policy)
        legacy_ids={row['id'] for row in legacy}
        rows={row['id']:row for row in legacy}
        visible=visible_clause(store.connection,'s')
        # Indexed date arms, not a load of every shipment/document in the archive.
        parts=["SELECT s.id FROM shipments s WHERE "+visible+" AND s.shipment_type='general' AND s."+field+'=?'
               for field in ('loading_date','unloading_date')]
        parts.append("SELECT s.id FROM shipments s WHERE "+visible+" AND s.shipment_type='visit' AND s.visit_date=?")
        values=[day]*3
        for kind,field in (('general','unloading_date'),('visit','visit_date')):
            parts.append("SELECT s.id FROM shipments s LEFT JOIN delivery_state d ON d.shipment_id=s.id WHERE "+visible+
                " AND s.shipment_type=? AND s.status!='cancelled' AND s."+field+"!='' AND s."+field+"<=? AND COALESCE(d.completed_at,'')=''")
            values.extend((kind,day))
        missing=[entry[0] for entry in store.connection.execute(' UNION '.join(parts),values) if entry[0] not in rows]
        for index in range(0,len(missing),200):
            rows.update((row['id'],row) for row in store.list(identifiers=missing[index:index+200],dispatch_policy=policy))
        values=list(rows.values())
        attach_context(store,values)
        from uni_data.proof_review import summaries
        from shipping_completion import summaries as completion_summaries
        proofs=summaries(store,[r['id'] for r in values])
        completed=completion_summaries(store,values,proofs)
        for row in values:
            row['proof_status']=proofs.get(row['id'],{'warning':False,'reasons':[],'caption':''})
            row['work_complete']=completed.get(row['id'],{}).get('complete',False)
        values=ordered(values,day,sort,policy.now)
        groups=project([r for r in values if r['id'] in legacy_ids],day)
        groups['all']=[];groups['delivery']=[]
        for row in values:
            reasons=schedule_reasons(row,day)
            if reasons:groups['all'].append(dict(row,date_reasons=reasons))
            if needs_delivery(row,day):
                groups['delivery'].append(dict(row,date_reasons=reasons,delivery_scope_caption=delivery_caption(row,day)))
        return groups
