"""Read-only operational completion, independent of the manually chosen status."""
from collections import defaultdict
import json
from uni_data.shipping_store import database_read


@database_read
def summaries(store,rows,proof_status):
    identities=[r['id'] for r in rows]
    if not identities:return {}
    c=store.connection;params=(json.dumps(identities),)
    metadata={r['id']:dict(r) for r in c.execute('''SELECT s.id,s.status,s.shipment_type,
        s.visit_dispatch_snapshot,COALESCE(d.completed_at,'') delivered,COALESCE(p.state,'unknown') pallet
        FROM shipments s LEFT JOIN delivery_state d ON d.shipment_id=s.id
        LEFT JOIN proof_pallets p ON p.shipment_id=s.id WHERE s.id IN (SELECT value FROM json_each(?))''',params)}
    tasks=defaultdict(list)
    for t in c.execute('''SELECT t.*,p.family FROM tasks t LEFT JOIN proof_tasks p ON p.task_id=t.id
        WHERE t.shipment_id IN (SELECT value FROM json_each(?)) ORDER BY t.position''',params):tasks[t['shipment_id']].append(dict(t))
    from uni_data.visit_shipping import snapshot
    result={}
    for row in rows:
        meta=metadata[row['id']];pending=[]
        dispatch_ids=set(snapshot(meta['visit_dispatch_snapshot'])) if meta['shipment_type']=='visit' else set()
        for task in tasks[row['id']]:
            if task['excluded'] or task['state']=='na':continue
            if meta['shipment_type']=='visit' and (task['title'].strip()=='배차 접수' or task['id'] in dispatch_ids):continue
            slip=task['family']=='slip' or task['title'].strip()=='전표 마감'
            if slip and meta['pallet']=='no':continue
            if task['state']!='done':pending.append(task['title'])
        proof=proof_status.get(row['id'],{})
        complete=bool(meta['status']!='cancelled' and meta['delivered'] and not pending
                      and meta['pallet']!='unknown' and not proof.get('warning',True))
        result[row['id']]={'complete':complete,'pending':pending}
    return result
