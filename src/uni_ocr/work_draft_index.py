"""Read-only overview of explicitly supplied repositories. Never discover files."""
from contextlib import closing
from dataclasses import dataclass
import _uni_data_library
from uni_data.drafts import DraftStore,draft_path,DraftError

KINDS={'shipment':'출고','kpp':'KPP 출납','todo':'할 일','entry':'업무일지','event':'달력 일정',
       'place_form':'장소 입력 사본','price_form':'단가 입력 사본',
       'companies':'우리 업체','customers':'거래처','places':'납품 장소','products':'제품','prices':'현재 단가','aj':'AJ 전표'}


@dataclass
class DraftItem:
    family:str
    kind:str
    record:dict
    title:str
    detail:str
    timestamp:str
    status:str
    @property
    def key(self):return (self.family,self.kind,self.record['id'])
    @property
    def resumable(self):return self.record['state']=='draft'


def working_preview(row,reference_name=None):
    from work_drafts import form_values
    p=form_values(row);kind=row['kind']
    if kind=='shipment':
        r=p['record'];lines=['거래처: '+r['customer'],'하차지: '+r['unloading_place']]
        for i,item in enumerate(r['items'],1):lines.append(f'품목 {i}: '+item['name']+' · '+item['specification']+' · '+item['quantity']+' '+item['unit'])
        lines+=['특이사항: '+r['special'],'메모: '+r['memo']]
    elif kind=='kpp':
        v=p['fields'];lines=['출납 날짜: '+v['day'],'구분: '+{'out':'출고','return':'회수'}.get(v['kind'],'미선택'),
            '파레트: '+v['pallet_kind']+' · '+v['size'],'수량: '+v['quantity'],'메모: '+v['memo'],'정정 사유: '+p['why']]
        if reference_name:
            lines=['현재 연결 · '+caption+': '+reference_name(category,v[key]) for caption,category,key in
                   [('우리 업체','companies','company_id'),('거래처','customers','customer_id'),('납품 장소','places','place_id')]]+lines
    elif kind=='event':
        v=p['event'];lines=['일정명: '+v['title'],'기준 날짜: '+v['anchor'],'내용: '+v['details']]
    elif kind in ('place_form','price_form'):
        from reference_ui import CAPTIONS as REF_CAPTIONS
        from catalog_ui import CAPTIONS as CAT_CAPTIONS,TAX
        fields=p['fields'];captions=REF_CAPTIONS if kind=='place_form' else CAT_CAPTIONS
        lines=['연결 전 작성 사본 · 정상 자료에는 아직 반영되지 않았습니다.']
        if reference_name:
            lines.append('현재 연결 · 거래처: '+reference_name('customers',fields['customer_id']))
            if kind=='price_form':lines.append('현재 연결 · 제품: '+reference_name('products',fields['product_id']))
        lines += [captions[k]+': '+(TAX.get(v,v) if k=='tax' else v) for k,v in fields.items() if not k.endswith('_id')]
    else:lines=([('기록 날짜: '+p['day'])] if kind=='entry' else [])+[p['text']]
    return '\n'.join(lines)


class DraftIndex:
    def __init__(self,shipping,*,journal=None,calendar=None):
        self.shipping=shipping
        self.owners={'shipping':shipping.path}
        if journal is not None:self.owners['journal']=journal
        if calendar is not None:self.owners['calendar']=calendar

    def collect(self,*,include_applied=False):
        result=[];errors=[]
        names={}
        def reference_name(category,key):
            if not key:return '미선택'
            if (category,key) not in names:
                try:
                    r=self.shipping.catalog.get(category,key) if category=='products' else self.shipping.references.get(category,key)
                    names[(category,key)]=r.get('display_name') or r.get('name') or r.get('address') or '이름 미입력'
                except Exception:names[(category,key)]='연결 확인 필요'
            return names[(category,key)]
        for role,owner in self.owners.items():
            if not draft_path(owner,role).exists():continue
            try:
                with closing(DraftStore(owner,role,create=False)) as s:rows=s.all_entries(include_applied=include_applied)
                for row in rows:
                    state=row['state'];status='반영 결과 확인 필요' if state=='pending' else '정상 반영됨' if state=='applied' else '복원 후 재확인' if row['needs_recheck'] else '임시 작성'
                    try:detail=working_preview(row,reference_name)
                    except (DraftError,KeyError,TypeError,ValueError):detail='현재 입력창에서 형식을 확인해야 하는 보관본입니다. 자료는 유지합니다.'
                    result.append(DraftItem('working',row['kind'],row,row['title'] or '제목 미입력',detail,row['updated_at'],status))
            except DraftError:
                errors.append({'shipping':'출고·KPP','journal':'할 일·업무일지','calendar':'달력'}[role]+' 임시 보관 목록을 읽지 못했습니다. 자료는 유지합니다.')
        # These are already saved draft records, not separate working copies.
        from reference_ui import CAPTIONS as REF_CAPTIONS
        from catalog_ui import CAPTIONS as CAT_CAPTIONS
        from pallet_ui import AJ_CAPTIONS
        for family,kinds,repo,captions in [('reference',('companies','customers','places'),self.shipping.references,REF_CAPTIONS),
                                          ('catalog',('products','prices'),self.shipping.catalog,CAT_CAPTIONS)]:
            for kind in kinds:
                try:
                    for row in repo.list(kind):
                        if row['state']!='draft':continue
                        title=row.get('name') or row.get('address') or '이름 미입력'
                        if kind=='places':title=reference_name('customers',row['customer_id'])+' · '+title
                        if kind=='prices':
                            def name(repo,category,key):
                                try:return repo.get(category,key)['name'] or '이름 미입력'
                                except Exception:return '연결 확인 필요'
                            title=name(self.shipping.references,'customers',row['customer_id'])+' · '+name(self.shipping.catalog,'products',row['product_id'])+' · '+(row['amount']+'원' if row['amount'] else '금액 미입력')
                        detail='\n'.join(captions[k]+': '+str(v) for k,v in row.items() if k in captions and not k.endswith('_id'))
                        result.append(DraftItem(family,kind,row,title,detail,row.get('updated_at',''),'임시 자료 · 사용 중' if row['active'] else '임시 자료 · 사용 중지'))
                except Exception:
                    errors.append(KINDS[kind]+' 임시 자료 목록을 읽지 못했습니다. 다른 결과만 표시합니다.')
        try:
            for row in self.shipping.pallets.documents():
                if row['state']!='draft':continue
                fields=row['fields'];detail='\n'.join(AJ_CAPTIONS[k]+': '+v for k,v in fields.items())
                history=self.shipping.pallets.history(row['id'])
                result.append(DraftItem('aj','aj',row,fields['number'] or '전표번호 미입력',detail,history[-1]['at'] if history else '','임시 전표'))
        except Exception:errors.append('AJ 임시 전표 목록을 읽지 못했습니다. 다른 결과만 표시합니다.')
        result.sort(key=lambda x:(x.timestamp,x.key),reverse=True)
        return result,errors
