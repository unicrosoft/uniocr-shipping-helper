"""Opt-in annual fixture extensions. Never discovers a business storage path."""
from uuid import uuid4
from monthly_closing_probe_data import seed as monthly_seed


def seed(store):
    v=monthly_seed(store);v['extra_sales']=[]
    for day,amount in [('2026-01-15','111111'),('2026-02-28','222222'),('2026-12-31','333333'),('2024-02-29','444444'),('2027-01-01','555555')]:
        r=store.get(v['source'].id);r.id=uuid4().hex;r.version=0;r.created_at='';r.tasks=[];r=store.save(r)
        sale=store.sales.candidate(r.id);sale['day']=day;sale['lines'][0]['manual_amount']=amount
        sale['lines'][0]['tax']='excluded';sale['lines'][1]['tax']='included'
        v['extra_sales'].append(store.sales.save(sale,confirm=True))
    return v
