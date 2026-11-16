"""Read label/value relationships using OCR geometry without changing source words."""
from dataclasses import dataclass
import re
import unicodedata


def clean(text):return ' '.join(unicodedata.normalize('NFC',text).split())


def bounds(entries):
    points=[point for _,word in entries for point in word.polygon]
    return min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)


@dataclass(frozen=True)
class FieldValue:
    field: str
    value: str
    alias: str
    words: tuple
    line: int
    raw_line: str


def visual_rows(words):
    blocks={}
    for index,word in enumerate(words):blocks.setdefault(word.line,[]).append((index,word))
    blocks=[sorted(entries,key=lambda item:item[1].order) for entries in blocks.values()]
    blocks.sort(key=lambda entries:((bounds(entries)[1]+bounds(entries)[3])/2,bounds(entries)[0]))
    rows=[]
    for block in blocks:
        box=bounds(block);height=max(1,box[3]-box[1]);cy=(box[1]+box[3])/2
        if rows:
            anchor=bounds(rows[-1][0]);other=max(1,anchor[3]-anchor[1])
            overlap=min(box[3],anchor[3])-max(box[1],anchor[1])
            same=overlap>=.65*min(height,other) and abs(cy-(anchor[1]+anchor[3])/2)<=.45*max(height,other)
        else:same=False
        if same:rows[-1].append(block)
        else:rows.append([block])
    return [[entry for block in sorted(blocks,key=lambda block:bounds(block)[0]) for entry in block] for blocks in rows]


def label_pattern(aliases,builtin_aliases):
    patterns=[];names={}
    for number,alias in enumerate(sorted(aliases,key=lambda a:(len(a.replace(' ','')),a not in builtin_aliases),reverse=True)):
        tag='label'+str(number);names[tag]=alias
        # Only built-in Korean captions tolerate OCR letter spacing. Approved custom captions stay literal.
        if alias in builtin_aliases and re.fullmatch(r'[가-힣 /]+',alias):
            expression=r'\s*'.join(re.escape(char) for char in alias.replace(' ',''))
        else:expression=re.escape(alias)
        patterns.append('(?P<'+tag+'>'+expression+')')
    return re.compile(r'(?<![^\s|])(?:\d{1,2}[.)]\s*)?(?:'+'|'.join(patterns)+r')(?P<separator>\s*[:：|]\s*|\s+|$)'),names


def split_joined_item_unit(values,aliases):
    """Separate an explicit unit caption after a numeric quantity, keeping word evidence."""
    if aliases.get('단위')!='item_unit' or any(v.field=='item_unit' for v in values):return values
    result=[]
    for value in values:
        match=(re.fullmatch(r'([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)\s*(단\s*위)\s*[:：]\s*(\S(?:.*\S)?)',value.value)
               if value.field=='item_quantity' and value.alias=='수량' else None)
        if (not match or aliases.get(clean(match[2]),'item_unit')!='item_unit'
                or re.search(r'단\s*위\s*[:：]',match[3])):
            result.append(value);continue
        result.extend((FieldValue('item_quantity',match[1],value.alias,value.words,value.line,value.raw_line),
                       FieldValue('item_unit',match[3],clean(match[2]),value.words,value.line,value.raw_line)))
    return result


def split_joined_item_fields(values,aliases):
    """Split only a complete explicit item/quantity/unit chain, never source words."""
    units=[v for v in values if v.field=='item_unit']
    if (aliases.get('수량')!='item_quantity' or aliases.get('단위')!='item_unit'
            or any(v.field=='item_quantity' for v in values) or len(units)>1):
        return values
    suffix='' if units else r'(단\s*위)\s*[:：]\s*([^:：|]+)'
    result=[]
    for value in values:
        match=(re.fullmatch(r'(.+?)(수\s*량)\s*[:：]\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)\s*'
                           +suffix,value.value)
               if value.field=='item_name' else None)
        if not match:
            result.append(value);continue
        unit_caption,unit_value=(units[0].alias,units[0].value) if units else (match[4],match[5])
        if (not match[1].strip() or not unit_value.strip() or re.search(r'[:：|]',unit_value)
                or len(re.findall(r'수\s*량\s*[:：]',value.value))!=1
                or len(re.findall(r'단\s*위\s*[:：]',value.value))!=(0 if units else 1)
                or aliases.get(clean(match[2]),'item_quantity')!='item_quantity'
                or aliases.get(clean(unit_caption),'item_unit')!='item_unit'):
            result.append(value);continue
        result.extend((FieldValue('item_name',clean(match[1]),value.alias,value.words,value.line,value.raw_line),
                       FieldValue('item_quantity',match[3],clean(match[2]),value.words,value.line,value.raw_line)))
        if not units:
            result.append(FieldValue('item_unit',clean(unit_value),clean(unit_caption),value.words,value.line,value.raw_line))
    return result


def row_values(entries,pattern,names,aliases):
    chunks=[];spans=[];cursor=0
    for index,word in entries:
        text=clean(word.text)
        if not text:continue
        if chunks:cursor+=1
        spans.append((cursor,cursor+len(text),index,word));chunks.append(text);cursor+=len(text)
    text=' '.join(chunks);raw=' '.join(word.text for _,word in entries)
    matches=[];special_line=None;special_end=None
    for match in pattern.finditer(text):
        alias=next(names[tag] for tag in names if match.group(tag) is not None)
        span_index=next(i for i,span in enumerate(spans) if span[0]<=match.start()<span[1])
        start,_,_,word=spans[span_index]
        explicit=bool(match.group('separator').strip())
        first=not text[:match.start()].strip(' |')
        block_start=word.order==0 and match.start()==start
        wide_gap=False
        if span_index and match.start()==start:
            previous=spans[span_index-1][3]
            left=bounds([(0,word)]);right=bounds([(0,previous)])
            wide_gap=left[0]-right[2]>=1.5*max(1,min(left[3]-left[1],right[3]-right[1]))
        if not (explicit or first or block_start or wide_gap):continue
        if special_line is not None:
            # A caption inside a separately detected remarks value is still remarks.
            # Only a distinct, well-separated cell after actual notes may start another field.
            if (word.line==special_line or not (block_start and wide_gap) or
                    not text[special_end:match.start()].strip(' |')):continue
        if aliases[alias]=='special':special_line=word.line;special_end=match.end()
        matches.append((match,alias,word.line))
    result=[]
    for position,(match,alias,line) in enumerate(matches):
        end=matches[position+1][0].start() if position+1<len(matches) else len(text)
        # An inline value must not absorb a far-away unlabelled cell (e.g. a date stamp).
        for n,(start,stop,index,word) in enumerate(spans):
            if not (match.end()<start<end and n and word.order==0):continue
            left=bounds([(0,word)]);right=bounds([(0,spans[n-1][3])])
            if left[0]-right[2]>=3*max(1,left[3]-left[1],right[3]-right[1]) and text[match.end():start].strip(' |'):
                end=start;break
        value=text[match.end():end].strip(' |')
        indices=tuple(index for start,stop,index,_ in spans if stop>match.start() and start<end)
        result.append(FieldValue(aliases[alias],value,alias,indices,line,raw))
    return split_joined_item_unit(split_joined_item_fields(result,aliases),aliases)


def extract_rows(page,aliases,builtin_aliases,excluded=()):
    """Pair same-row blocks, or one isolated label with a close aligned value below."""
    pattern,names=label_pattern(aliases,builtin_aliases)
    rows=[[e for e in row if e[0] not in excluded] for row in visual_rows(page.words)]
    rows=[row for row in rows if row]
    parsed=[row_values(entries,pattern,names,aliases) for entries in rows]
    consumed=set()
    for position,values in enumerate(parsed):
        if position in consumed:continue
        if len(values)==1 and not values[0].value and position+1<len(rows) and not parsed[position+1]:
            label_box=bounds(rows[position]);value_box=bounds(rows[position+1])
            height=max(1,label_box[3]-label_box[1],value_box[3]-value_box[1])
            gap=value_box[1]-label_box[3]
            value=clean(' '.join(word.text for _,word in rows[position+1])).strip(' |')
            unknown_caption=re.match(r'^[가-힣A-Za-z][^:：]{0,20}[:：]',value)
            if (0<=gap<=1.5*height and abs(label_box[0]-value_box[0])<=1.5*height and not unknown_caption
                    and not (values[0].field=='special' and special_boundary(value))):
                old=values[0]
                values=[FieldValue(old.field,value,old.alias,old.words+tuple(i for i,_ in rows[position+1]),old.line,
                    old.raw_line+'\n'+' '.join(word.text for _,word in rows[position+1]))]
                consumed.add(position+1)
        if len(values)==1 and values[0].field=='special':
            values=[extend_special(values[0],position,rows,parsed,consumed,page,excluded)]
        # A literal vehicle condition is separate from its conservatively parsed kind.
        for found in tuple(values):
            if found.field=='vehicle' and found.alias=='차량':
                from request_schedule import transport_value
                kind=transport_value(found.value)
                if kind:values.append(FieldValue('transport',kind,found.alias,found.words,found.line,found.raw_line))
        yield position,values


def extend_special(value,position,rows,parsed,consumed,page,excluded):
    """Nearby aligned prose only; keep source rows and stop at another data region."""
    from bisect import bisect_left
    barrier_y=sorted(bounds([(i,page.words[i])])[1] for i in excluded)
    anchor=rows[position]
    starts=[bounds([(i,w)])[0] for i,w in anchor if w.order==0]
    previous=rows[position]
    indices=list(value.words);content=value.value;raw=value.raw_line
    cursor=position+1
    # The existing label-only pairing already consumed the first value row.
    if cursor in consumed:
        previous=rows[cursor];cursor+=1
    while cursor<len(rows):
        row=rows[cursor]
        if parsed[cursor] or cursor in consumed:break
        line=' '.join(w.text for _,w in row)
        a,b=bounds(previous),bounds(row);height=max(1,a[3]-a[1],b[3]-b[1])
        barrier=bisect_left(barrier_y,a[3])
        if barrier<len(barrier_y) and barrier_y[barrier]<=b[1]:break
        if not 0<=b[1]-a[3]<=1.5*height or not any(abs(b[0]-x)<=1.5*height for x in starts):break
        if special_boundary(line):break
        # Isolated, widely separated OCR blocks can be table cells, not prose.
        if any(w.order==0 and bounds([(i,w)])[0]-bounds([row[n-1]])[2]>=3*height
               for n,(i,w) in enumerate(row) if n):break
        content+=('\n' if content else '')+line
        raw+='\n'+line;indices.extend(i for i,_ in row);consumed.add(cursor)
        previous=row;cursor+=1
    return FieldValue(value.field,content,value.alias,tuple(dict.fromkeys(indices)),value.line,raw)


def special_boundary(line):
    return bool(re.match(r'^\s*[가-힣A-Za-z][^:：]{0,20}[:：]',line)
        or re.search(r'\d{2,4}[- )]\d{3,4}[- ]\d{4}|@|https?://|[|\t]',line)
        or len(set(re.findall(r'품목|품명|규격|수량|단위|합계',line)))>=2)
