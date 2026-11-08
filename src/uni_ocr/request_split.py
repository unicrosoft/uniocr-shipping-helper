"""Explicit dispatch-table rows become independent drafts; ordinary item tables do not."""
from dataclasses import replace
from copy import deepcopy
from io import BytesIO
import re
from uuid import uuid4
from PIL import Image
import numpy as np
from shipping_store import Item
from request_document import RequestPacket,RequestError
from request_layout import bounds
from request_tables import table_sections,extract_instructions,text,value


def caption(header):return re.sub(r'\s','',text(header[0])).casefold()


def separator(pixels,left,right,cy,gap):
    """Look inside inferred cells, not at fixed form coordinates."""
    width=right-left
    x1=max(0,int(left+.12*width));x2=min(pixels.shape[1],int(right-.12*width))
    y1=max(0,int(cy-.35*gap));y2=min(pixels.shape[0],int(cy+.35*gap)+1)
    return x2>x1 and y2>y1 and bool(((pixels[y1:y2,x1:x2]<160).mean(axis=1)>.7).any())


def rows_on_page(page,dictionary=()):
    from request_classification import ALIASES,EXTRA_ALIASES
    aliases={**EXTRA_ALIASES,**ALIASES}
    rules={e.expression:e.target for e in dictionary if e.kind=='label'};aliases.update(rules)
    builtins=(set(ALIASES)|set(EXTRA_ALIASES))-set(rules)
    _,excluded=extract_instructions(page,aliases,rules)
    rows=[];sections=list(table_sections(page,aliases,excluded,builtins))
    all_consumed={i for s in sections for i in s['consumed']}
    for section in sections:
        band=section['band'];names=[caption(h) for h in band]
        if '출고일' not in names:continue
        date_col=names.index('출고일');remarks_col=names.index('기타') if '기타' in names else None
        date_field=band[date_col][2] or 'loading_date'
        columns=section['columns'];product_col=section['product_col'];quantity_col=section['quantity_col']
        anchors=section['anchors'];cuts=section['cuts'];active=[]
        for j,(box,match,entries) in enumerate(anchors):
            low,high=cuts[j],cuts[j+1]
            cells=[[e for e in col if low<=(bounds([e])[1]+bounds([e])[3])/2<high] for col in columns]
            if any(text(c).strip() in ('계','합계','총계','총합계') for c in cells):continue
            dates=cells[date_col]
            # A shipment table needs row-level date evidence. Incomplete rows still remain reviewable.
            active.append((j,box,match,entries,cells,dates))
        if not active or sum(bool(a[5]) for a in active)<min(2,len(active)):continue
        merged=False
        products=[e for a in active for e in a[4][product_col]]
        if products:
            box=bounds(products);height=section['height']
            if box[3]-box[1]<=2*height:
                with Image.open(BytesIO(page.image)) as image:pixels=np.asarray(image.convert('L'))
                edges=section['boundaries'];merged=True
                for first,second in zip(active,active[1:]):
                    a=(first[1][1]+first[1][3])/2;b=(second[1][1]+second[1][3])/2
                    if separator(pixels,edges[product_col],edges[product_col+1],(a+b)/2,b-a) or not separator(pixels,edges[quantity_col],edges[quantity_col+1],(a+b)/2,b-a):
                        merged=False;break
        for ordinal,(_,box,match,entries,cells,dates) in enumerate(active,1):
            product=products if merged else cells[product_col]
            fields=[]
            if product:
                fields=[value('item_name',text(product),band[product_col][1],band[product_col][0]+product),
                        value('item_quantity',match.group(1),band[quantity_col][1],band[quantity_col][0]+entries),
                        value('item_unit',match.group(2) or section['unit'],'',entries)]
            if dates:
                from request_schedule import dispatch_schedule,transport_value
                raw=text(dates)
                fields.append(value(date_field,raw,'출고일',band[date_col][0]+dates))
                # Respect approved caption overrides, including literal non-date roles.
                if not band[date_col][2]:
                    for key,content in dispatch_schedule(raw).items():
                        fields.append(value(key,content,'',band[date_col][0]+dates))
                    kind=transport_value(raw)
                    if kind:fields.append(value('transport',kind,'',dates))
            remarks=cells[remarks_col] if remarks_col is not None else []
            raw_notes=text(remarks)
            if raw_notes:
                fields.append(value('dispatch_note',raw_notes,'기타',band[remarks_col][0]+remarks))
                implicit=not band[remarks_col][2]
                driver=re.search(r'(?<![가-힣])([가-힣]{2,5})\s*기사(?:님)?(?:\s|$)',raw_notes) if implicit else None
                if driver:fields.append(value('driver',driver.group(1),'',remarks))
                # Separate destination line + explicitly titled contact, or destination before driver.
                groups={}
                for e in remarks:groups.setdefault(e[1].line,[]).append(e)
                lines=sorted(groups.values(),key=lambda g:bounds(g)[1])
                destination=''
                if implicit and len(lines)>1 and re.search(r'(?:기사|팀장|차장|주임)(?:님)?$',text(lines[-1])):
                    destination=text(lines[0])
                elif driver:destination=raw_notes[:driver.start()].strip()
                if destination:fields.append(value('unloading_place',destination,'',remarks))
            selected={i for c in cells for i,_ in c}|{i for i,_ in product}
            # Common header/footer plus this row; full original stays in the archive.
            included=(set(range(len(page.words)))-all_consumed)|selected|{i for h in band for i,_ in h[0]}
            scope={'page':page.index,'quantity_words':[i for i,_ in entries],
                   'table_words':sorted(i for h in band for i,_ in h[0]),'row':ordinal,'row_count':len(active)}
            rows.append((scope,sorted(included),fields))
    return rows


def classify_many(packet,dictionary=()):
    from request_dates import with_reference,estimated,reference_date,estimate_warning,provenance
    packet=with_reference(packet)
    from request_kind import classification_packet,packet_kind
    if packet_kind(packet)!='request':return ()
    from request_classification import classify,Candidate
    from request_dates import resolve
    from request_classification import date_value,time_value
    from request_schedule import schedule_value
    base=classify(packet,dictionary);drafts=[]
    for source in classification_packet(packet).sources:
        for page in source.pages:
            for scope,indices,fields in rows_on_page(page,dictionary):
                scoped=replace(page,words=tuple(page.words[i] for i in indices))
                part=RequestPacket((replace(source,pages=(scoped,)),),packet.engine)
                draft=classify(part,dictionary,_years=base.year_context,_word_indices=indices)
                # Map filtered indices back to the unchanged full OCR page.
                draft.candidates={key:[replace(c,words=tuple(indices[i] for i in c.words)) for c in values]
                                  for key,values in draft.candidates.items() if not key.startswith('item_')}
                for origin in draft.date_provenance.get('visit_date',{}).get('origins',[]):
                    origin['words']=[indices[i] for i in origin['words']]
                draft.record.items=[]
                data={f.field:f.value for f in fields}
                if data.get('item_name'):
                    draft.record.items=[Item(data['item_name'],data['item_quantity'],data['item_unit'])]
                for found in fields:
                    raw_line=' '.join(page.words[i].text for i in dict.fromkeys(found.words))
                    rules=tuple(e.id for e in dictionary if e.kind=='label' and e.expression==found.alias)
                    draft.candidates[found.field]=[Candidate(found.field,found.value,source.id,page.index,found.line,found.words,raw_line,found.value if rules else '',rules)]
                    if found.field in ('driver','dispatch_note','unloading_place'):setattr(draft.record,found.field,found.value)
                    if found.field=='transport':draft.record.transport={'자차':'own','용차':'hired'}[found.value]
                date_fields=[f for f in fields if f.alias=='출고일']
                raw_day=date_fields[0].value if date_fields else ''
                for key,kind in (('loading_date','상차일'),('unloading_date','하차일')):
                    parsed=schedule_value(data[key],kind) if key in data else None
                    if parsed:
                        draft.year_estimates.pop(key,None)
                        day,clock,used=resolve(parsed[0],base.year_context[source.id],date_value,time_value,
                            reference=reference_date(packet),field=key)
                        setattr(draft.record,key,day);setattr(draft.record,key.replace('_date','_time'),clock if day else '')
                        if day and used and estimated(base.year_context[source.id]):draft.year_estimates[key]=reference_date(packet).isoformat()
                notes=f'표 출고 {scope["row"]}/{scope["row_count"]}행 · 출고일 원문: '+(raw_day or '미확인')
                if data.get('dispatch_note'):notes+='\n기타: '+data['dispatch_note']
                draft.record.special=notes+('\n'+draft.record.special if draft.record.special else '')
                if not draft.record.loading_date and draft.record.shipment_type!='visit':draft.warnings.append('loading_date: 출고일의 명시된 연도와 날짜를 확인해 주세요. 현재 날짜로 확정하지 않았습니다.')
                if not draft.record.items:draft.warnings.append('items: 이 행의 품목 연결을 확인해 주세요. 다른 행에서 임의로 가져오지 않았습니다.')
                filled={f.field for f in fields if f.field not in ('loading_date','unloading_date') and not f.field.startswith('item_')}
                if draft.record.items:filled.add('items')
                if draft.record.loading_date:filled.add('loading_date')
                if draft.record.unloading_date:filled.add('unloading_date')
                draft.warnings=[w for w in draft.warnings if w.split(':',1)[0] not in filled]
                for key,reference in draft.year_estimates.items():
                    notice=estimate_warning(key,getattr(draft.record,key),reference)
                    if notice not in draft.warnings:draft.warnings.append(notice)
                for key in ('request_date','loading_date','unloading_date'):
                    entry=provenance(key,getattr(draft.record,key),draft.candidates.get(key,[]),base.year_context,reference_date(packet),date_value,time_value)
                    draft.date_provenance[key]=entry
                    if entry['reason']=='year_boundary':
                        notice=key+': 연도 확인 필요 — 12월 접수의 연도 없는 1월 일정입니다. 올해나 다음 해로 자동 확정하지 않았습니다.'
                        if notice not in draft.warnings:draft.warnings.append(notice)
                draft.row_scope={'source_id':source.id,**scope};drafts.append(draft)
    return tuple(drafts) if drafts else (base,)


def classify_for_review(packet,dictionary,scope):
    if scope is None:
        from request_classification import classify
        return classify(packet,dictionary)
    for draft in classify_many(packet,dictionary):
        if draft.row_scope and all(draft.row_scope.get(k)==scope.get(k) for k in ('source_id','page','quantity_words','table_words')):return draft
    raise RequestError('이 출고의 표 행을 다시 연결하지 못했습니다. 기존 값은 유지합니다. 원문 선택으로 수정해 주세요.')


def registration_evidence(packet,draft):
    """Each shipment owns an archive under the unchanged v1 schema. Bytes are unchanged."""
    from request_storage import RegistrationEvidence
    if draft.row_scope is None:return RegistrationEvidence(packet,draft.evidence())
    ids={source.id:uuid4().hex for source in packet.sources}
    data=deepcopy(draft.evidence())
    data['row_scope']['source_id']=ids[data['row_scope']['source_id']]
    for values in data['candidates'].values():
        for c in values:c['source_id']=ids[c['source_id']]
    for entry in data.get('date_provenance',{}).values():
        for key in ('origins','year_evidence'):
            for origin in entry[key]:origin['source_id']=ids[origin['source_id']]
    original=replace(packet,sources=tuple(replace(s,id=ids[s.id]) for s in packet.sources))
    return RegistrationEvidence(original,data)
