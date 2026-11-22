"""Synthetic-only fixtures for explicit monthly report tests/probes."""
from closing_probe import seed as seed_legacy
from shipping_store import Shipment,Item
from uni_data.reference_data import MASTER_FIELDS
from uni_data import shipment_calculation as calc,proof_storage,proof_review,jl_storage


def seed(store):
    old=seed_legacy(store)
    cancelled_transport=store.get(old['g'].id);cancelled_transport.status='cancelled';cancelled_transport.cancel_reason='합성 원출고 취소 표시';store.save(cancelled_transport)
    urgent=store.get(old['j'].id);urgent.urgent=True;store.save(urgent)
    c=store.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 월간 거래처',business_number='0000000000'),state='ready')
    pl=store.references.save('places',dict.fromkeys(MASTER_FIELDS['places'],'')|dict(customer_id=c['id'],address='합성 시험로 1',contact='합성 담당',phone='000-0000'),state='ready')
    def source(n,company='jiwoo'):
        r=Shipment(customer=c['name'],shipping_company=company,loading_date='2026-11-24',unloading_date='2026-11-25',
            loading_place='충북 음성군 합성 시험로 2',unloading_place=pl['address'],items=[Item('합성 종이컵 '+str(n),'65','박스','6.5온스','원문 품목 비고'),Item('합성 소주컵','2','박스')],memo='원출고 보존')
        r.reference=store.references.select(r,customer_id=c['id'],place_id=pl['id']);lines=[]
        for i,item in enumerate(r.items):
            line=calc.new_line(item);calc.confirm(line,c['id'],dict(unit_price='14000' if i==0 else '1000',manual_amount='900000' if i==0 else '',manual_confirm=True,note='당시 수기금액 보존'),customer={k:c[k] for k in calc.CUSTOMER});lines.append(line)
        r.calculation=dict(version=1,lines=lines,plan=None)
        return store.save(r)
    r=source(1);v=store.sales.candidate(r.id);v['day']='2026-11-22';v['lines'][0]['tax']='excluded';v['lines'][1]['tax']='included';sale=store.sales.save(v,confirm=True)
    cancelled_source=source(2);v=store.sales.candidate(cancelled_source.id);v['day']='2026-11-22';cancelled=store.sales.save(v,confirm=True);cancelled=store.sales.cancel(cancelled['id'],cancelled['revision'],'합성 판매 취소')
    draft_source=source(3);draft=store.sales.save(store.sales.candidate(draft_source.id))
    other=source(4,'hyundai');v=store.sales.candidate(other.id);v['day']='2026-11-22';other_sale=store.sales.save(v,confirm=True)
    raw=proof_storage.load(store,old['a'].id,old['slip'])
    proof=proof_storage.add(store,r,'pallet_slip',[raw])[0];run=proof_review.start(store,r,proof)
    proof_review.finish(store,r.id,proof,run,raw=proof_review.read(store,old['a'].id,old['slip'])['raw'])
    link=store.pallets.capture_source(r.id,proof)
    def aj(n,quantity='12',source_=None):
        return store.pallets.save_document(dict(number='TEST-AJ-'+str(n),pallet_type='AJ 1100형',sent_day='2026-11-17',quantity=quantity,direction='출고',sender='합성 발송처',destination='합성 납품처'),company_id='jiwoo',state='ready',source=source_)
    doc=aj(1,source_=link);doc=store.pallets.confirm_document(doc['id'],doc['revision'],'12')
    doc=store.pallets.confirm_document(doc['id'],doc['revision'],'12',actual=True,effective_day='2026-11-18',note='합성 상차 후 실제 확인')
    diff=aj(2,'10');diff=store.pallets.confirm_document(diff['id'],diff['revision'],'10');diff=store.pallets.confirm_document(diff['id'],diff['revision'],'8',actual=True,effective_day='2026-11-19',note='실제 수량 차이 확인')
    stale=aj(3,'4');stale=store.pallets.confirm_document(stale['id'],stale['revision'],'4',actual=True,effective_day='2026-11-20',note='합성 확인')
    stale=store.pallets.save_document({**stale['fields'],'quantity':'6'},identifier=stale['id'],revision=stale['revision'],company_id='jiwoo',state='ready',why='합성 기재 정정')
    bad=store.pallets.save_document(dict(number='TEST-AJ-미정',sent_day='일자 미정',quantity='1O'),company_id='jiwoo')
    unreviewed=store.pallets.save_document(dict(number='TEST-AJ-미검수',sent_day='2026-11-17',quantity='1O'),company_id='jiwoo',source=link)
    cancelled_aj=aj(4,'5');cancelled_aj=store.pallets.confirm_document(cancelled_aj['id'],cancelled_aj['revision'],'5',actual=True,effective_day='2026-11-21',note='합성 확인')
    cancelled_aj=store.pallets.cancel_document(cancelled_aj['id'],cancelled_aj['revision'],why='합성 취소')
    # Preserve an explicit zero separately from the missing-fare record.
    zero=store.save(Shipment(customer='합성 명시적 0원',shipping_company='jiwoo',dispatch_method='gosok',loading_date='2026-11-12'))
    for task in zero.tasks:
        if task.title=='배차 접수':task.state='done'
    zero=store.save(zero)
    from jl_dispatch import Confirmation
    jl_storage.save_confirmation(store,zero,Confirmation('합성 기사','1톤','010-0000-0000','0','선불',confirmed_at='2026-11-09T10:00:00'),0)
    return dict(legacy=old,customer=c,place=pl,source=r,sale=sale,cancelled=cancelled,draft=draft,other_sale=other_sale,
        aj=doc,difference=diff,stale=stale,undated_aj=bad,unreviewed_aj=unreviewed,cancelled_aj=cancelled_aj,zero=zero,proof=proof)
