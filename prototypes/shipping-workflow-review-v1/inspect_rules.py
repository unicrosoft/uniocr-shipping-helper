"""Exercise current pure functions against synthetic records, without opening any DB."""
import sys
import json
from pathlib import Path
from copy import deepcopy

root=Path(__file__).resolve().parent;repo=root.parent.parent
sys.path.insert(0,str(repo/'libraries/uni-data/src'))


def isolated(event,args):
    if event in {'sqlite3.connect','socket.connect','socket.bind'}:raise PermissionError('Read-only rule examination')


sys.addaudithook(isolated)
from uni_data.dispatch_calendar import annotate_day
from uni_data.jl_dispatch import seed,text
from uni_data.shipping_store import Shipment,Item
from model import samples,matching,DAY
checks=[]


def check(ok,name):
    checks.append({'name':name,'passed':bool(ok)})
    if not ok:raise AssertionError(name)


def current_row(source):
    return dict(id=source['id'],status=source['status'],shipment_type='visit' if source['visit'] else 'general',
                request_date=source['request'],loading_date=source['loading'],loading_time=source['load_clock'],
                unloading_date=source['unloading'],unloading_time=source['unload_clock'],
                visit_date=source['visit'],visit_start=source['visit_clock'],received_day=source['received'],
                arrival_request=source['arrival'],dispatch_states=[dict(state='pending',excluded=False)])


rows=samples();original=deepcopy(rows)
future=current_row(next(r for r in rows if r['id']=='f'))
old=annotate_day([deepcopy(future)],DAY)
check(len(old)==1 and set(old[0]['date_reasons'])=={'request','received'},'current exact calendar accepts future dates via request/intake date')
check('f' not in {r['id'] for r in matching(rows,DAY,'schedule')},'proposed schedule removes intake-only future record')
same=annotate_day([current_row(next(r for r in rows if r['id']=='a'))],DAY)
check(len(same)==1 and {'loading','unloading'}<=set(same[0]['date_reasons']),'current calendar already annotates both reasons without two rows')
unknown=next(r for r in rows if r['id']=='g')
check(bool(unknown['request']) and not unknown['loading'] and not unknown['unloading'],'undated counterexample has a request date and no transport dates')
check(not (not unknown['request'] and not unknown['loading'] and not unknown['unloading'] and not unknown['visit']),
      'current undated SQL truth condition misses request-dated unscheduled shipment')
check(len(matching(rows,DAY,'unknown'))==1,'proposed unscheduled route keeps the counterexample accessible')
h=annotate_day([current_row(next(r for r in rows if r['id']=='h'))],DAY)
check(len(h)==1 and 'dispatch' in h[0]['date_reasons'],'current pure legacy preparation annotation remains available on selected day')
special='파레트 전표 전달 필요\n원문 수량 미확인 · 임의 확정 금지'
record=Shipment(customer='합성 거래처',special=special,items=[Item('합성 종이컵','2','박스')])
draft=seed(record)
check(draft.special==special,'current JL seed preserves verbatim multiline special instructions')
check(not draft.pallet_quantity and not draft.pallet_kind,'current JL seed does not infer pallet quantities from special instructions')
check(special in text(draft,'jiwoo'),'current JL generation includes special instructions without rewriting them')
check(rows==original,'read-only comparison does not change synthetic source records')
(root/'current-rule-check.json').write_text(json.dumps(dict(passed=True,checks=checks,database_access=False,
    scope='current pure functions and proposal fixture membership only; SQL shape reviewed in source, no repository/database executed'),ensure_ascii=False,indent=2),encoding='utf8')
print('Current/proposal read-only checks:',len(checks),'passed; no DB access')
