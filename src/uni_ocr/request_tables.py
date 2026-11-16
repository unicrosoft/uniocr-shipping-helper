"""Conservative column/header and delivery-instruction reading, using source indices.

No form coordinates, date inference, OCR replacements or persisted state live here.
Unknown business roles and ambiguous schedules remain source text for review.
"""
import re
from dataclasses import replace
from statistics import median
from request_layout import FieldValue, bounds, clean, visual_rows


NEUTRAL_HEADERS = {'내용','비고','발주자','접수자','작업주문일','박스','비닐','파렛트적재수량','파렛트수','출고일','기타'}
QUANTITY = re.compile(r'^(\d+(?:[.,]\d+)?)\s*(박스|상자|개|box|BOX|kg)?$')
FOOTER = re.compile(r'^\s*\d+[.)]\s*(?:(?:배송일|[납남]품일|배송지|[납남]품지|도착지|차량|수작업|상차일|하차일)\s*[:：]|(?:자차|용차)\s*\d+(?:\.\d+)?\s*톤\s*$)')
from request_schedule import CLOCK,RANGE,WINDOW
ARRIVAL = re.compile(r'(?<![\d.])(?:'+RANGE+'|'+CLOCK+r')\s*(?:전|까지)?\s*도착(?:\s*(?:요망|요청))?')


def blocks(page):
    groups={}
    for i,w in enumerate(page.words):groups.setdefault(w.line,[]).append((i,w))
    return sorted((sorted(g,key=lambda e:e[1].order) for g in groups.values()),key=lambda g:(bounds(g)[1],bounds(g)[0]))


def text(entries):return clean(' '.join(w.text for _,w in entries))


def value(field,content,alias,entries):
    return FieldValue(field,content,alias,tuple(i for i,_ in entries),entries[0][1].line,
                      ' '.join(w.text for _,w in entries))


def destination_continuation(groups,position):
    """One adjacent aligned street-address line, never a phone/contact paragraph."""
    if position+1>=len(groups):return []
    current,following=groups[position:position+2]
    raw=text(following);a,b=bounds(current),bounds(following)
    height=max(1,a[3]-a[1],b[3]-b[1])
    if abs(a[0]-b[0])>2*height or not 0<=b[1]-a[3]<=1.5*height:return []
    from request_destination import REGION,ROAD
    if REGION.match(raw) and ROAD.search(raw) and not re.match(r'^\d+[.)]',raw):return following
    return []


def extract_instructions(page,aliases,custom_aliases=()):
    """Only a numbered delivery paragraph or explicit warnings section starts a footer."""
    groups=blocks(page);starts=[]
    for entries in groups:
        caption=re.sub(r'\s','',text(entries)).strip(':：')
        visit=re.match(r'^\s*\d+[.)].*(?:방문출고|방문상차)',text(entries))
        if FOOTER.match(text(entries)) or visit or (caption=='주의해야할사항' and aliases.get(caption)=='special'):
            starts.append((entries,caption))
    if not starts:return [],set()
    first=min(bounds(e)[1] for e,_ in starts)
    # A warnings caption can be vertically centred in a multi-line merged cell.
    notes=[e for e,c in starts if c=='주의해야할사항']
    if notes:
        anchor=notes[0];box=bounds(anchor);height=max(1,box[3]-box[1])
        nearby=[e for e in groups if bounds(e)[0]>box[2] and
                0<=box[1]-bounds(e)[1]<=1.5*height and text(e).startswith(('*','★','·','.'))]
        if nearby:first=min(first,min(bounds(e)[1] for e in nearby))
    entries=[(i,w) for row in visual_rows(page.words) for i,w in row if min(y for _,y in w.polygon)>=first]
    # Preserve all instructions, including non-label continuation lines and contact details.
    result=[]
    custom={a:aliases[a] for a in custom_aliases}
    from request_layout import label_pattern,row_values
    pattern,names=label_pattern(custom,set()) if custom else (None,None)
    loading_pattern,loading_names=label_pattern(aliases,set(aliases)-set(custom_aliases))
    for position,group in enumerate(groups):
        if bounds(group)[1]<first:continue
        raw=text(group)
        # Explicitly approved labels take precedence over all implicit delivery rules.
        approved=row_values(group,pattern,names,custom) if custom else []
        if not approved:
            for alias in sorted(custom,key=len,reverse=True):
                match=re.match(r'^\s*(?:\d+[.)]\s*)?'+re.escape(alias)+r'\s*[:：]\s*(.+)$',raw)
                if match:
                    approved=[value(custom[alias],match.group(1),alias,group)];break
        if approved:
            result.extend(approved);continue
        # Explicit standalone loading captions still belong to the preserved notes,
        # but must also feed their fields. Reuse normal label boundaries/evidence;
        # never interpret a caption mentioned inside prose or a remarks value.
        first_label=loading_pattern.search(raw)
        if first_label and not raw[:first_label.start()].strip(' *★·|'):
            explicit={next(loading_names[tag] for tag in loading_names if match.group(tag) is not None)
                      for match in loading_pattern.finditer(raw) if re.search(r'[:：]',match.group('separator'))}
            result.extend(v for v in row_values(group,loading_pattern,loading_names,aliases)
                          if v.field in ('loading_time','loading_place') and v.alias in explicit and v.value)
        schedule=re.match(r'^\s*(?:\d+[.)]\s*)?(상차일|하차일)\s*[:：]\s*(.+)$',raw)
        if schedule:
            from request_schedule import schedule_value
            parsed=schedule_value(schedule.group(2),schedule.group(1))
            if parsed:
                day,arrival=parsed
                result.append(value('loading_date' if schedule.group(1)=='상차일' else 'unloading_date',day,'',group))
                if arrival:result.append(value('arrival_request',arrival,'',group))
            elif re.search(r'\d+(?:\.\d+)?\s*톤',schedule.group(2)):
                from request_schedule import calendar_prefix
                fallback=calendar_prefix(schedule.group(2))
                wrong='하차' if schedule.group(1)=='상차일' else '상차'
                if fallback and wrong not in schedule.group(2):
                    result.append(value('loading_date' if schedule.group(1)=='상차일' else 'unloading_date',fallback[0],'',group))
        transport=re.fullmatch(r'\s*(?:\d+[.)]\s*)?차량\s*[:：]\s*(.+)',raw)
        if transport:
            from request_schedule import transport_value
            kind=transport_value(transport.group(1))
            if kind:result.append(value('transport',kind,'',group))
            if aliases.get('차량')=='vehicle' and '차량' not in custom_aliases:
                result.append(value('vehicle',transport.group(1),'차량',group))
        elif re.fullmatch(r'\s*\d+[.)]\s*(?:자차|용차)\s*\d+(?:\.\d+)?\s*톤\s*',raw):
            from request_schedule import transport_value
            kind=transport_value(raw)
            if kind:result.append(value('transport',kind,'',group))
        for match in ARRIVAL.finditer(raw):result.append(value('arrival_request',match.group(),'',group))
        destination=re.match(r'^\s*(?:\d+[.)]\s*)?(배송지|[납남]품지|도착지)\s*[:：]\s*(.+)$',raw)
        if destination:
            label=destination.group(1)
            address=ARRIVAL.sub('',destination.group(2)).strip(' ,;')
            following=destination_continuation(groups,position)
            if following:address+=' '+text(following)
            if address:result.append(value(aliases.get(label,'unloading_place'),address,label,group+following))
        delivery=re.match(r'^\s*\d+[.)]\s*(배송일|[납남]품일)\s*[:：]\s*(.+)$',raw)
        if delivery and '출발' not in delivery.group(2):
            from request_schedule import calendar_prefix
            parsed=calendar_prefix(delivery.group(2))
            if parsed and (delivery.group(1) in ('납품일','남품일') or ARRIVAL.search(delivery.group(2)) or '도착시간' in raw):
                result.append(value('unloading_date',parsed[0],'',group))
                # A separate literal arrival window is not an exact point or a lunch exclusion.
                if position+1<len(groups) and delivery.group(1) in ('납품일','남품일'):
                    following=groups[position+1];a,b=bounds(group),bounds(following)
                    height=max(1,a[3]-a[1],b[3]-b[1])
                    if abs(a[0]-b[0])<=2*height and 0<=b[1]-a[3]<=1.5*height and WINDOW.fullmatch(text(following)):
                        result.append(value('arrival_request',text(following),'',following))
            requested=re.search(r'도착시간\s*[:：]\s*(.+)',delivery.group(2))
            if requested and not ARRIVAL.search(raw):result.append(value('arrival_request',requested.group(1),'',group))
        dispatch_to=re.match(r'^\s*[*★·.]*\s*출\s*고\s*처\s*[:：]\s*(.+)$',raw)
        if dispatch_to:
            content=dispatch_to.group(1)
            place=re.split(r'\s*[/,]\s*(?=방문상차|\d+(?:\.\d+)?\s*톤|아주파?렛트)',content,maxsplit=1)[0].strip()
            if place:result.append(value(aliases.get('출고처','unloading_place'),place,'출고처',group))
            from request_schedule import transport_value
            kind=transport_value(content)
            if kind:result.append(value('transport',kind,'',group))
    if not any(v.field=='special' for v in result):result.insert(0,value('special',text(entries),'',entries))
    return result,{i for i,_ in entries}


def box_quantity_unit(caption):
    caption=re.sub(r'\s','',caption).casefold()
    return {'수량(box)':'box','수량(박스)':'박스'}.get(caption,'')


def table_sections(page,aliases,excluded,builtin_aliases):
    """Read tables with at least three isolated captions including product and quantity.

    Other columns delimit cells but are never assigned guessed business meanings.
    Quantities anchor item rows, so merged customer cells and wrapped products work.
    """
    groups=[g for g in blocks(page) if not any(i in excluded for i,_ in g)]
    captions={re.sub(r'\s','',a):a for a in aliases if a in builtin_aliases}
    literal={clean(a):a for a in aliases if a not in builtin_aliases}
    headers=[]
    for group in groups:
        raw=text(group).strip(':：');caption=re.sub(r'\s','',raw)
        if raw in literal or caption in captions or caption in NEUTRAL_HEADERS or box_quantity_unit(caption):
            alias=literal.get(raw,captions.get(caption,''));field=aliases.get(alias,'')
            if box_quantity_unit(caption) and raw not in literal and caption not in captions:
                alias='수량';field=aliases.get(alias,'item_quantity')
            headers.append((group,alias,field))
    seen=set()
    for seed in headers:
        box=bounds(seed[0]);height=max(1,box[3]-box[1]);cy=(box[1]+box[3])/2
        band=[h for h in headers if abs((bounds(h[0])[1]+bounds(h[0])[3])/2-cy)<=.9*height]
        fields=[h[2] for h in band]
        if len(band)<3 or fields.count('item_name')!=1 or fields.count('item_quantity')!=1:continue
        if any(i in seen for h in band for i,_ in h[0]):continue
        band.sort(key=lambda h:bounds(h[0])[0])
        boxes=[bounds(h[0]) for h in band]
        if any(a[2]>b[0] for a,b in zip(boxes,boxes[1:])):continue
        centres=[(b[0]+b[2])/2 for b in boxes]
        boundaries=[float('-inf')]+[(a+b)/2 for a,b in zip(centres,centres[1:])]+[float('inf')]
        bottom=max(b[3] for b in boxes);h=median(b[3]-b[1] for b in boxes)
        # Keep outer-column limits finite so unrelated margins do not become cells.
        boundaries[0]=boxes[0][0]-h;boundaries[-1]=boxes[-1][2]+h
        columns=[[] for _ in band]
        unit=next((box_quantity_unit(text(hdr[0])) for hdr in band if hdr[2]=='item_quantity'),'')
        unit_entries=[]
        for group in groups:
            b=bounds(group);x=(b[0]+b[2])/2
            col=next((j for j in range(len(band)) if boundaries[j]<=x<boundaries[j+1]),None)
            explicit_unit={'(box)':'box','(박스)':'박스'}.get(re.sub(r'\s','',text(group)).casefold(),'')
            if col is not None and band[col][2]=='item_quantity' and explicit_unit and abs(b[1]-bottom)<h:
                unit=explicit_unit;unit_entries=group;bottom=max(bottom,b[3])
        eligible=[g for g in groups if (bounds(g)[1]+bounds(g)[3])/2>bottom and g!=unit_entries]
        # A separated next section is not part of this table.
        running=None;end=float('inf')
        for group in eligible:
            b=bounds(group)
            if (running is not None and b[1]-running>2.5*h) or text(group).startswith(('*','★')) or FOOTER.match(text(group)):
                end=b[1];break
            running=max(running or bottom,b[3])
        for group in eligible:
            b=bounds(group);x=(b[0]+b[2])/2
            if b[1]>=end:continue
            # The OCR detector can join a customer cell and a numeric-size product cell.
            # Split only with adjacent explicit headers, one block and a size/unit marker
            # close to that column boundary. Original OCR words are never replaced.
            if len(group)==1:
                i,word=group[0]
                marker=re.search(r'(?<!\d)\d+(?:[.,]\d+)?\s*(?:온스|[oO][zZ]|mm|cm|ml|㎖|kg|호)',word.text)
                if marker and marker.start()>0:
                    left=word.text[:marker.start()].strip();right=word.text[marker.start():].strip()
                    weights=[1 if ord(c)>255 else .55 for c in word.text]
                    split=b[0]+(b[2]-b[0])*sum(weights[:marker.start()])/sum(weights)
                    segmented=False
                    for j in range(len(band)-1):
                        edge=boundaries[j+1]
                        if (band[j][2]=='customer' and band[j+1][2]=='item_name' and left and right and
                                b[0]<edge<b[2] and abs(split-edge)<=max(h,.2*(centres[j+1]-centres[j]))):
                            columns[j].append((i,replace(word,text=left,polygon=((b[0],b[1]),(split,b[1]),(split,b[3]),(b[0],b[3])))))
                            columns[j+1].append((i,replace(word,text=right,polygon=((split,b[1]),(b[2],b[1]),(b[2],b[3]),(split,b[3])))))
                            segmented=True
                            break
                    if segmented:continue
            col=next((j for j in range(len(band)) if boundaries[j]<=x<boundaries[j+1]),None)
            if col is not None:columns[col].extend(group)
        # All recognised headers are removed from the fallback row parser, even for empty tables.
        consumed={i for header in band for i,_ in header[0]}|{i for i,_ in unit_entries}|{i for column in columns for i,_ in column}
        seen.update(consumed)
        product_col=next(j for j,hdr in enumerate(band) if hdr[2]=='item_name')
        quantity_col=next(j for j,hdr in enumerate(band) if hdr[2]=='item_quantity')
        quantity_groups={}
        for entry in columns[quantity_col]:quantity_groups.setdefault(entry[1].line,[]).append(entry)
        anchors=[]
        for group in quantity_groups.values():
            match=QUANTITY.fullmatch(text(group))
            if match:anchors.append((bounds(group),match,group))
        # A number and a unit are often separate OCR blocks; only numbers anchor rows.
        anchors.sort(key=lambda a:(a[0][1]+a[0][3])/2)
        centres_y=[(a[0][1]+a[0][3])/2 for a in anchors]
        if any(b-a<.65*h for a,b in zip(centres_y,centres_y[1:])):
            # More than one numeric value in the same cell is ambiguous.
            anchors=[];centres_y=[]
        cuts=[bottom-.2*h]+[(a+b)/2 for a,b in zip(centres_y,centres_y[1:])]+[end]
        yield {'band':band,'boxes':boxes,'columns':columns,'boundaries':boundaries,'bottom':bottom,'height':h,
               'end':end,'consumed':consumed,'anchors':anchors,'cuts':cuts,'unit':unit,'unit_entries':unit_entries,
               'product_col':product_col,'quantity_col':quantity_col}


def extract_tables(page,aliases,excluded,builtin_aliases):
    result=[];consumed=set()
    for section in table_sections(page,aliases,excluded,builtin_aliases):
        band,columns,anchors,cuts=(section[k] for k in ('band','columns','anchors','cuts'))
        product_col,quantity_col,h,unit,unit_entries=(section[k] for k in ('product_col','quantity_col','height','unit','unit_entries'))
        consumed.update(section['consumed'])
        for header,column in zip(band,columns):
            _,alias,field=header
            if not column or not field or field.startswith('item_'):continue
            # Separate populated rows must not be merged into an invented customer name.
            portions=[[e for e in column if lo<=(bounds([e])[1]+bounds([e])[3])/2<hi]
                      for lo,hi in zip(cuts,cuts[1:])]
            for portion in portions:
                if portion:result.append([value(field,text(portion),alias,header[0]+portion)])
        for j,(b,match,group) in enumerate(anchors):
            cy=(b[1]+b[3])/2
            low,high=cuts[j],cuts[j+1]
            products=[e for e in columns[product_col] if low<=(bounds([e])[1]+bounds([e])[3])/2<high]
            if not products:continue
            units=[e for e in columns[quantity_col] if e not in group and
                   abs((bounds([e])[1]+bounds([e])[3])/2-cy)<=.5*h and e[1].text in ('박스','상자','개','box','BOX','kg')]
            item_unit=match.group(2) or text(units) or unit
            result.append([value('item_name',text(products),band[product_col][1],band[product_col][0]+products),
                value('item_quantity',match.group(1),band[quantity_col][1],band[quantity_col][0]+group),
                value('item_unit',item_unit,'',group+units+unit_entries)])
    return result,consumed
