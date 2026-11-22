"""Synthetic ledger fixtures, used only with explicitly supplied QA stores."""
from uuid import uuid4
from monthly_closing_probe_data import seed as monthly_seed
from uni_data.reference_data import MASTER_FIELDS


def add_sale(s,v,*,day='2026-11-23',customer=None,amount='150000',tax='excluded'):
    r=s.get(v['source'].id);r.id=uuid4().hex;r.version=0;r.created_at='';r.tasks=[]
    if customer:
        r.customer=customer['name'];r.reference=s.references.select(r,customer_id=customer['id'])
    r=s.save(r);value=s.sales.candidate(r.id);value['day']=day
    for i,line in enumerate(value['lines']):line.update(tax=tax,manual_amount=amount if i==0 else '0')
    return s.sales.save(value,confirm=True)


def seed(s):
    v=monthly_seed(s)
    v['second_sale']=add_sale(s,v)
    v['same_name']=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name=v['customer']['name'],business_number='0000000001'),state='ready')
    v['same_name_sale']=add_sale(s,v,customer=v['same_name'],amount='70000')
    v['zero_sale']=add_sale(s,v,amount='0',tax='unknown')
    v['outside_sale']=add_sale(s,v,day='2026-12-01',amount='123456')
    return v
