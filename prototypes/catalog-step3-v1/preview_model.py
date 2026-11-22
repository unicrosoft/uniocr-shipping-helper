"""Isolated design simulation. No persistence, product modules or business data."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import re
from uuid import uuid4


PRODUCTS = [
    dict(id='demo-a', name='합성 종이컵 A', spec='6.5온스', unit='박스', capacity=40,
         box_units='1,000', pallet_kind='합성 AJ', pallet_size='1,100 × 1,100', revision=1, active=True),
    dict(id='demo-b', name='합성 상조용품 B', spec='표준 구성', unit='박스', capacity=80,
         box_units='500', pallet_kind='합성 AJ', pallet_size='1,100 × 1,100', revision=1, active=True),
    dict(id='demo-c', name='합성 혼합용품 C', spec='기준 미정', unit='박스', capacity=None,
         box_units='', pallet_kind='', pallet_size='', revision=1, active=True),
]
CUSTOMER = dict(id='demo-customer', name='합성 거래처 A', business_number='000-00-00000')
PRICES = {'demo-a': dict(id='price-a', amount='15000', tax='unknown', revision=1),
          'demo-b': dict(id='price-b', amount='8000', tax='unknown', revision=1)}


def decimal(text):
    if not isinstance(text, str) or not re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?', text.strip()):
        raise ValueError('금액은 숫자로 직접 확인해 주세요. 미정은 0원으로 바꾸지 않습니다.')
    try:return Decimal(text.replace(',', '').strip())
    except InvalidOperation as exc:raise ValueError('금액을 확인해 주세요.') from exc


def boxes(item):
    if item['unit'].strip() != '박스':raise ValueError('박스 단위를 확인해 주세요. 단위를 자동 변환하지 않습니다.')
    value=decimal(item['quantity'])
    if value != value.to_integral_value():raise ValueError('계산할 박스 수를 정수로 확인해 주세요.')
    return int(value)


def money(value):
    if value is None:return '미정'
    integer, dot, fraction=format(Decimal(value),'f').partition('.')
    return format(int(integer),',')+(dot+fraction if dot else '')


def signature(item):return tuple(item[k] for k in ('name','specification','quantity','unit'))


def line(name, qty, spec='', unit='박스'):
    item=dict(name=name,quantity=qty,unit=unit,specification=spec,note='')
    return dict(key=uuid4().hex,item=item,original=deepcopy(item),binding=None,pending_input=None)


class PreviewModel:
    """Local draft and a detached memory save. Never simulates a successful DB save."""
    def __init__(self,scenario='normal'):
        self.customer=deepcopy(CUSTOMER);self.products=deepcopy(PRODUCTS);self.prices=deepcopy(PRICES)
        self.lines=[line('합성 종이컵 A','65','6.5온스'),line('합성 상조용품 B','80','표준 구성')]
        self.plan_override=None;self.saved=None;self.fail_save=False;self.events=[];self.removed=[]
        if scenario=='unlinked':self.lines=[line('원래 입력한 품목','65','원래 규격')]
        else:
            for i in range(2):self.choose_product(i,i);self.confirm(i,self.prices[self.products[i]['id']]['amount'],'','',False)
        if scenario=='changed':
            self.saved=deepcopy(self.value());self.prices['demo-a'].update(amount='20000',revision=2)
        elif scenario=='manual':
            self.confirm(0,'14000','900000','합성 직접 정정 예시',True);self.set_plan(3,0,'합성 준비수량 조정')
            self.saved=deepcopy(self.value())
            self.edit(0,'quantity','70')
        elif scenario=='missing':
            self.lines.append(line('수량 원문이 있는 기존 품목','2박스+낱개3','원래 규격'))
            self.lines[1]['binding']['product']['capacity']=None
            self.confirm(1,'8000','','',False)
        elif scenario=='mixed':
            self.lines[0]['binding']['applied']['tax']='included'
            self.lines[1]['binding']['applied']['tax']='excluded'
        elif scenario=='customer':
            self.saved=deepcopy(self.value());self.customer=dict(id='demo-other',name='합성 거래처 B',business_number='111-11-11111')
        elif scenario=='legacy':
            self.lines=[line('기존 품목 원문','2박스+낱개3','원래 규격')];self.saved=deepcopy(self.value())
        self.initial=deepcopy(self.value());self.events=[]

    def value(self):return deepcopy(dict(customer=self.customer,lines=self.lines,plan_override=self.plan_override))
    def dirty(self):return self.value()!=(self.saved if self.saved is not None else self.initial)

    def edit(self,index,field,value):
        self.lines[index]['item'][field]=value

    def choose_product(self,index,product_index):
        target=self.lines[index];before=deepcopy(target);p=deepcopy(self.products[product_index])
        if not p['active']:raise ValueError('사용 중인 정식 제품을 선택해 주세요.')
        old=target['binding'];applied=deepcopy(old.get('applied')) if old else None
        target['item'].update(name=p['name'],specification=p['spec'])
        if not target['item']['unit']:target['item']['unit']=p['unit']
        candidate=deepcopy(self.prices.get(p['id'])) if self.customer['id']==CUSTOMER['id'] else None
        target['binding']=dict(product=p,price=candidate,customer_id=self.customer['id'],
            applied=applied,confirmed_signature=None)
        self.events.append(dict(action='제품 후보 선택',before=before,after=deepcopy(target)))

    def state(self,index):
        r=self.lines[index];b=r['binding']
        if not b:return '기준 미연결'
        if b['customer_id']!=self.customer['id']:return '거래처 변경 · 재확인'
        if r.get('pending_input') is not None:return '계산 후보 검토 중'
        if b.get('confirmed_signature')!=signature(r['item']):return '입력 변경 · 계산 확인'
        return '행 검수 완료'

    def draft(self,index):
        r=self.lines[index];pending=r.get('pending_input')
        if pending:return pending['unit_price'],pending['manual_amount'],pending['note']
        b=r['binding'] or {};a=b.get('applied') or {};p=b.get('price') or {}
        unit=a.get('unit_price',p.get('amount',''))
        if b.get('confirmed_signature') is None and a.get('origin')!='manual':unit=p.get('amount',unit)
        return unit,a.get('manual_amount',''),a.get('note','')

    def set_draft(self,index,unit_price,manual_amount,note,manual_confirm):
        self.lines[index]['pending_input']=dict(unit_price=unit_price,manual_amount=manual_amount,note=note,manual_confirm=manual_confirm)

    def proposal(self,index,unit_price,manual_amount=''):
        r=self.lines[index];qty=boxes(r['item']);unit=decimal(unit_price)
        # Decimal's default precision must not round intermediate arithmetic.
        from decimal import localcontext
        with localcontext() as context:
            context.prec=max(28,len(str(qty))+len(unit.as_tuple().digits)+abs(unit.as_tuple().exponent)+8)
            calculated=Decimal(qty)*unit
        final=decimal(manual_amount) if manual_amount.strip() else calculated
        p=(r['binding'] or {}).get('product') or {};capacity=p.get('capacity')
        return dict(boxes=qty,unit_price=unit_price,calculated=format(calculated,'f'),final=format(final,'f'),
                    pallets=qty//capacity if capacity else None,loose=qty%capacity if capacity else None)

    def confirm(self,index,unit_price,manual_amount,note,manual_confirm):
        r=self.lines[index];b=r['binding'];result=self.proposal(index,unit_price,manual_amount)
        if b and b['customer_id']!=self.customer['id'] and not manual_confirm:
            raise ValueError('거래처가 바뀌었습니다. 현재 거래처의 단가를 다시 선택하거나 수기 단가를 직접 확인해 주세요.')
        if not b:
            if not manual_confirm:raise ValueError('기준정보 미연결입니다. 수기 단가를 직접 확인해 주세요.')
            b=dict(product=None,price=None,customer_id=self.customer['id'],applied=None);r['binding']=b
        price=b.get('price') or {}
        if not price and not manual_confirm:raise ValueError('현재 단가가 없습니다. 수기 단가를 직접 확인해 주세요.')
        before=deepcopy(b.get('applied'))
        if b['customer_id']!=self.customer['id']:b['price']=None;b['customer_id']=self.customer['id']
        b['applied']=result|dict(manual_amount=manual_amount,note=note,tax=(b.get('price') or {}).get('tax','unknown'),
                                 origin='manual' if manual_confirm or unit_price!=price.get('amount') else 'catalog')
        b['confirmed_signature']=signature(r['item'])
        r['pending_input']=None
        self.events.append(dict(action='이번 편집 행 계산 확인',before=before,after=deepcopy(b['applied'])))

    def current_candidate(self,index):
        b=self.lines[index]['binding'] or {};p=b.get('product') or {}
        return deepcopy(self.prices.get(p.get('id'))) if self.customer['id']==CUSTOMER['id'] else None

    def set_current_candidate(self,index):
        candidate=self.current_candidate(index)
        if not candidate:raise ValueError('이 거래처·제품의 확인된 현재 단가가 없습니다.')
        b=self.lines[index]['binding'];b['price']=candidate;b['customer_id']=self.customer['id']
        b['confirmed_signature']=None
        return candidate['amount']

    def summary(self):
        result=dict(boxes=0,pallets=0,loose=0,pending=0,loading_pending=0,groups={})
        for i,r in enumerate(self.lines):
            if self.state(i)!='행 검수 완료':result['pending']+=1;continue
            a=r['binding']['applied'];result['boxes']+=a['boxes']
            if a['pallets'] is None:result['loading_pending']+=1
            else:result['pallets']+=a['pallets'];result['loose']+=a['loose']
            tax=a['tax'];result['groups'][tax]=result['groups'].get(tax,Decimal(0))+Decimal(a['final'])
        return result

    def plan_basis(self):
        return sorted((r['key'],r['item']['quantity'],r['item']['unit'],
                       ((r['binding'] or {}).get('product') or {}).get('id',''),
                       str(((r['binding'] or {}).get('product') or {}).get('capacity')))
                      for r in self.lines)

    def set_plan(self,pallets,loose,note):
        self.plan_override=dict(pallets=pallets,loose=loose,note=note,basis=self.plan_basis())

    def plan_is_current(self):
        return bool(self.plan_override and self.plan_override['basis']==self.plan_basis() and self.summary()['pending']==0)

    def save(self):
        if self.fail_save:raise OSError('합성 저장 실패 · 메모리 원본과 입력 유지')
        self.saved=deepcopy(self.value());return deepcopy(self.saved)

    def add(self):self.lines.append(line('','','',''))
    def remove(self,index):self.removed.append((index,self.lines.pop(index)))
    def undo(self):
        if self.removed:
            index,value=self.removed.pop();self.lines.insert(min(index,len(self.lines)),value)
    def reorder(self,order):
        if sorted(order)!=list(range(len(self.lines))):raise ValueError('Invalid preview order')
        self.lines=[self.lines[i] for i in order]
