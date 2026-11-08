"""Bounded image rereads for damaged visit dates. Never replace page OCR words."""
from dataclasses import replace
from datetime import date
import hashlib,json,math,re
from PIL import Image
from request_layout import visual_rows,bounds

KEY='visit_date_rereads'
VERSION=1
MIN_CONFIDENCE=.90
MAX_TARGETS=4
TOKEN=re.compile(r'(?<!\d)(?:(\d{4})[./-])?(\d{1,2})[./-](\d{1,2})([^()\s]{0,4})\(([월화수목금토일])\)')
STRICT=re.compile(r'(?<!\d)(?:(\d{4})[./-])?(\d{1,2})[./-](\d{1,2})\(([월화수목금토일])\)')

def fingerprint(word):
    from request_document import word_data
    return hashlib.sha256(json.dumps(word_data((word,)),ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def targets(words):
    from visit_classification import PHRASE,UNCERTAIN
    result=[]
    for row in visual_rows(words):
        text=' '.join(w.text for _,w in row)
        if not PHRASE.search(text) or UNCERTAIN.search(text):continue
        for index,word in row:
            for match in TOKEN.finditer(word.text):
                # A complete literal date (including optional 일 suffix) is untouched.
                if match.group(4) in ('','일'):continue
                result.append((index,match.start(),match.end(),match.group()))
                if len(result)==MAX_TARGETS:return result
    return result

def crop_bounds(image,word,start,end):
    x0,y0,x1,y1=bounds([(0,word)]);height=y1-y0
    if height<=0 or x1<=x0 or not word.text:return None
    # Character ratios locate pixels only. They never determine a date value.
    left=x0+(x1-x0)*start/len(word.text);right=x0+(x1-x0)*end/len(word.text)
    horizontal=round(.45*height);vertical=round(.12*height)
    rect=(max(0,int(left)-horizontal),max(0,int(y0)-vertical),
          min(image.width,int(right)+horizontal),min(image.height,int(y1)+vertical))
    return rect if rect[2]-rect[0]>=8 and rect[3]-rect[1]>=8 else None

def literal(words):
    """One high-confidence date and weekday, with whitespace normalization only."""
    text='';spans=[]
    for word in words:
        value=re.sub(r'\s','',word.text);start=len(text);text+=value;spans.append((start,len(text),word))
    matches=list(STRICT.finditer(text))
    if len(matches)!=1:return ''
    match=matches[0];year,month,day,weekday=match.groups()
    touching=[w for start,end,w in spans if start<match.end() and end>match.start()]
    if not touching or any(w.confidence is None or not math.isfinite(w.confidence) or not MIN_CONFIDENCE<=w.confidence<=1 for w in touching):return ''
    try:date(int(year or '2000'),int(month),int(day))
    except ValueError:return ''
    return (year+'/' if year else '')+f'{int(month)}/{int(day)}({weekday})'

def compatible(original,confirmed):
    old=TOKEN.fullmatch(original);new=STRICT.fullmatch(confirmed)
    if not old or not new:return False
    oy,om,od,_,ow=old.groups();ny,nm,nd,nw=new.groups()
    supported=int(od)==int(nd) or (len(od)==1 and nd.startswith(od))
    return oy==ny and int(om)==int(nm) and supported and ow==nw

def run(image,page,plans,engine,source_hash,*,cancelled=lambda:False):
    from request_document import RequestError,word_data
    result=[]
    def cancel():
        if cancelled():raise RequestError('요청서 인식을 취소했습니다. 출고와 원문은 저장하지 않았습니다.')
    for index,start,end,original in plans:
        cancel();word=page.words[index];rect=crop_bounds(image,word,start,end)
        if rect is None:continue
        crop=image.crop(rect)
        if crop.width*crop.height*4>4_000_000:continue
        entry={'version':VERSION,'source_sha256':source_hash,'page':page.index,
               'image_sha256':hashlib.sha256(page.image).hexdigest(),'anchor':fingerprint(word),
               'original':original,'bounds':list(rect),'reads':[]}
        for scale in (1,2):
            cancel()
            try:
                sample=crop if scale==1 else crop.resize((crop.width*2,crop.height*2),Image.Resampling.LANCZOS)
                read=tuple(engine.recognize(sample))
                mapped=tuple(replace(w,polygon=tuple((x/scale+rect[0],y/scale+rect[1]) for x,y in w.polygon)) for w in read)
                entry['reads'].append({'scale':scale,'words':word_data(mapped)})
            except MemoryError:raise
            except Exception:
                entry['reads']=[];break  # Keep the original; a failed retry is never evidence.
            cancel()
        result.append(entry)
    return result

def confirmed(packet,source,page,entries,original):
    """Validate saved rereads against the unchanged source image and anchor words."""
    from request_document import read_words
    from types import SimpleNamespace
    values=set();anchors={fingerprint(w):w for _,w in entries}
    records=packet.engine.get(KEY,[]) if isinstance(packet.engine,dict) else []
    if not isinstance(records,list):return ''
    for entry in records:
        if not isinstance(entry,dict):continue
        if (entry.get('version')!=VERSION or entry.get('source_sha256')!=source.sha256 or entry.get('page')!=page.index or
            entry.get('image_sha256')!=hashlib.sha256(page.image).hexdigest() or entry.get('anchor') not in anchors or entry.get('original')!=original):continue
        try:
            anchor=anchors[entry['anchor']]
            expected=[list(crop_bounds(SimpleNamespace(width=page.width,height=page.height),anchor,m.start(),m.end()))
                      for m in TOKEN.finditer(anchor.text) if m.group()==original]
            if entry.get('bounds') not in expected:continue
            reads=entry['reads']
            if len(reads)!=2 or [r['scale'] for r in reads]!=[1,2]:continue
            decoded=[read_words(r['words']) for r in reads]
            left,top,right,bottom=entry['bounds']
            if any(not left-.01<=x<=right+.01 or not top-.01<=y<=bottom+.01 for words in decoded for word in words for x,y in word.polygon):continue
            choices=[literal(words) for words in decoded]
            if choices[0] and choices[0]==choices[1] and compatible(original,choices[0]):values.add(choices[0])
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return next(iter(values)) if len(values)==1 else ''
