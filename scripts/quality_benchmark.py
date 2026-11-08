"""P3 synthetic-only quality measurement. Does not edit product code or documents."""
import argparse
from collections import Counter
from functools import lru_cache
import hashlib
import importlib.metadata
import itertools
import json
import os
from pathlib import Path
import platform
import random
import statistics
import sys
import time
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PROJECT = Path(__file__).resolve().parents[1]
SEED = 20261025
MODES = ('baseline', 'contrast', 'region')
FONTS = {'malgun': Path('C:/Windows/Fonts/malgun.ttf'),
         'batang': Path('C:/Windows/Fonts/batang.ttc')}
TEXTS = {
    'small': [('한국어 문서를 확인하세요', 'Hello world invoice 2026'),
              ('접수 번호와 금액 확인', 'Payment due October 2026')],
    'faint': [('오늘 회의는 오후 세 시입니다', 'Korean English document copy'),
              ('계약 내용과 담당자 확인', 'Please check the scanned text')],
    'number': [('00001234567890', '010-1234-5678'),
               ('001890230567', '02-123-4567')],
    'amount': [('1,250,000원', '-12,345.67'),
               ('9,876,543원', '(98,765.40)')],
    'code': [('AB0O1IlL-S5B8Z2', 'ZX-9081-A0B1'),
             ('Model-O0I1lL-2026', 'S5B8Z2-AX09')],
}


def normalized(text):
    """NFC; ignore whitespace only. Case, punctuation and O/0 remain distinct."""
    return ''.join(c for c in unicodedata.normalize('NFC', text) if not c.isspace())


def edit_counts(expected, actual):
    """Deterministic Levenshtein alignment: substitution, deletion, insertion ties."""
    rows = [[0] * (len(actual)+1) for _ in range(len(expected)+1)]
    for i in range(len(expected)+1): rows[i][0] = i
    for j in range(len(actual)+1): rows[0][j] = j
    for i, a in enumerate(expected, 1):
        for j, b in enumerate(actual, 1):
            rows[i][j] = min(rows[i-1][j]+1, rows[i][j-1]+1, rows[i-1][j-1]+(a != b))
    i, j = len(expected), len(actual)
    counts = Counter(substitutions=0, deletions=0, insertions=0)
    pairs = Counter()
    while i or j:
        if i and j and rows[i][j] == rows[i-1][j-1]+(expected[i-1] != actual[j-1]):
            if expected[i-1] != actual[j-1]:
                counts['substitutions'] += 1
                pairs[(expected[i-1], actual[j-1])] += 1
            i -= 1; j -= 1
        elif i and rows[i][j] == rows[i-1][j]+1:
            counts['deletions'] += 1; i -= 1
        else:
            counts['insertions'] += 1; j -= 1
    return {'errors': rows[-1][-1], **counts,
            'substitution_pairs': [{'expected': a, 'actual': b, 'count': n} for (a,b),n in sorted(pairs.items())]}


def score(expected, actual, failed=False):
    reference, prediction = normalized(expected), normalized(actual)
    counts=edit_counts(reference,prediction)
    return {**counts, 'characters': len(reference),
            'cer': None if not reference else counts['errors']/len(reference),
            'exact': not failed and reference == prediction,
            'copy_exact': not failed and unicodedata.normalize('NFC',expected) == unicodedata.normalize('NFC',actual)}


def specs():
    cases = []
    for category, templates in TEXTS.items():
        for template, font, context, level in itertools.product(range(2), FONTS, ('compact','large'), range(3)):
            if category == 'small':
                size, ink, blur, paper = (10,14,18)[level], 20, 0, 'white'
            elif category == 'faint':
                size, ink, blur, paper = [(26,215,0,'shaded'),(26,20,1.2,'white'),(26,195,1.2,'noisy')][level]
            else:
                size, ink, blur, paper = [(24,20,0,'white'),(14,20,0,'white'),(24,195,.9,'noisy')][level]
            cases.append({'id':f'{category}-t{template+1}-{font}-{context}-l{level+1}',
                          'category':category, 'template':template+1, 'font':font,
                          'context':context, 'level':level+1, 'font_pixels':size,
                          'ink':ink, 'blur':blur, 'paper':paper, 'lines':list(templates[template])})
    for context,paper in itertools.product(('compact','large'),('white','shaded','noisy')):
        cases.append({'id':f'blank-{context}-{paper}', 'category':'blank', 'template':0,
                      'font':'malgun','context':context,'level':0,'font_pixels':24,
                      'ink':20,'blur':0,'paper':paper,'lines':[]})
    return cases


@lru_cache(maxsize=None)
def font_face(name, size):
    return ImageFont.truetype(str(FONTS[name]), size)


def render(spec):
    width,height = (1200,800) if spec['context']=='compact' else (3200,2400)
    if spec['paper']=='white':
        image = Image.new('RGB',(width,height),'white')
    else:
        # Fixed paper shading/noise, no adaptive tuning against OCR output.
        ramp = np.linspace(235,250,width,dtype=np.float32)[None,:]
        gray = np.broadcast_to(ramp,(height,width)).copy()
        if spec['paper']=='noisy':
            rng=np.random.default_rng(SEED)
            gray += rng.normal(0,2.5,(height,width)).astype(np.float32)
        image=Image.fromarray(np.clip(gray,0,255).astype(np.uint8)).convert('RGB')
    draw = ImageDraw.Draw(image)
    boxes=[]
    for row,line in enumerate(spec['lines']):
        xy=(180,160+row*int(spec['font_pixels']*1.8))
        box=draw.textbbox(xy,line,font=font_face(spec['font'],spec['font_pixels']))
        if not (0 <= box[0] < box[2] < width and 0 <= box[1] < box[3] < height):
            raise ValueError('Clipped synthetic text: '+spec['id'])
        boxes.append(box)
        draw.text(xy,line,font=font_face(spec['font'],spec['font_pixels']),fill=(spec['ink'],)*3)
    roi = (min(b[0] for b in boxes)-12,min(b[1] for b in boxes)-12,
           max(b[2] for b in boxes)+12,max(b[3] for b in boxes)+12) if boxes else (180,160,800,320)
    if spec['blur']:
        image=image.filter(ImageFilter.GaussianBlur(spec['blur']))
    return image,tuple(int(v) for v in roi)


def preserve_product():
    manifest=json.loads((PROJECT/'docs/source-1.20-manifest.json').read_text(encoding='utf-8'))
    hashes={}
    for name,record in manifest['files'].items():
        with (PROJECT/'src/uni_ocr'/name).open('rb') as stream:
            hashes[name]=hashlib.file_digest(stream,'sha256').hexdigest()
        if hashes[name]!=record['sha256']:
            raise RuntimeError('Product differs from 1.20 baseline: '+name)
    return hashes


def measure(ocr, image, mode, existing, roi):
    from core import selection_text
    from region import recognize_region, merge_region
    start=time.perf_counter_ns()
    try:
        if mode=='region':
            result=recognize_region(image,existing,roi,ocr)
            elapsed=(time.perf_counter_ns()-start)/1e9
            output=result.words
        else:
            output=ocr.recognize(image,enhance=mode=='contrast')
            elapsed=(time.perf_counter_ns()-start)/1e9
        data={'seconds':elapsed,'text':selection_text(output),'word_count':len(output),'failed':False}
        if mode=='region':
            data.update(effective_roi=list(result.bounds), empty_preserves_baseline=not result.words,
                        merged_text=selection_text(merge_region(existing,result)))
        return data
    except MemoryError:
        raise
    except Exception as exc:
        return {'seconds':(time.perf_counter_ns()-start)/1e9,'text':'','word_count':0,
                'failed':True,'error':type(exc).__name__+': '+str(exc)}


def run(root, repeats):
    if repeats<6 or repeats%6:
        raise ValueError('Use a positive multiple of 6 repetitions for balanced mode order.')
    if not root.is_relative_to(PROJECT/'verification'):
        raise ValueError('Synthetic benchmark output must be inside this project verification folder.')
    root.mkdir(parents=True,exist_ok=False)
    (root/'fixtures').mkdir()
    before=preserve_product()
    sys.path.insert(0,str(PROJECT/'src/uni_ocr'))
    from core import LocalOCR, install_offline_guard
    install_offline_guard()
    plan=specs()
    random.Random(SEED).shuffle(plan)
    schedule=list(itertools.permutations(MODES))
    started=time.perf_counter()
    ocr=LocalOCR()
    initialization=time.perf_counter()-started
    warm_spec=dict(specs()[0],id='warmup',font_pixels=28,lines=['한국어 워밍업 문서','Offline OCR warmup 2026'])
    warm_image,warm_roi=render(warm_spec)
    started=time.perf_counter();warm_words=ocr.recognize(warm_image);first_inference=time.perf_counter()-started
    warmups=[measure(ocr,warm_image,mode,warm_words,warm_roi) for mode in MODES]
    if any(item['failed'] for item in warmups):raise RuntimeError('Warmup failed')
    env={'python':sys.version,'platform':platform.platform(),'processor':os.environ.get('PROCESSOR_IDENTIFIER',''),
         'logical_cpu_count':os.cpu_count(),'dependency_versions':{},'font_sha256':{},
         'product_source_hashes':before,'onnx_threads':{'intra_op':4,'inter_op':1}}
    for line in (PROJECT/'src/uni_ocr/requirements-lock.txt').read_text().splitlines():
        if line and not line.startswith('#'):
            name,version=line.split('==');actual=importlib.metadata.version(name)
            if version!=actual:raise RuntimeError('Dependency version drift: '+name)
            env['dependency_versions'][name]=actual
    for name,path in FONTS.items():
        with path.open('rb') as stream:env['font_sha256'][name]=hashlib.file_digest(stream,'sha256').hexdigest()
    (root/'environment.json').write_text(json.dumps(env,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    protocol={'seed':SEED,'case_count':len(plan),'text_cases':120,'blank_cases':6,'repeats':repeats,
              'mode_orders':[list(order) for order in schedule], 'score_policy':'NFC; CER ignores whitespace only; case and punctuation preserved',
              'region_policy':'GT text bounds +12 pixels predeclared; production whole-word expansion and 8 pixel padding; baseline words supplied',
              'timing_policy':'warm model; inference/preprocessing/region geometry included; input generation/load, output scoring, GUI, human ROI selection excluded',
              'model_initialization_seconds':initialization,'first_inference_seconds':first_inference,
              'warmup_seconds':{mode:item['seconds'] for mode,item in zip(MODES,warmups)}}
    (root/'protocol.json').write_text(json.dumps(protocol,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    count=0
    run_start=time.perf_counter()
    with (root/'corpus.jsonl').open('w',encoding='utf-8') as corpus, (root/'trials.jsonl').open('w',encoding='utf-8') as trials:
        for case_number,spec in enumerate(plan,1):
            image,roi=render(spec)
            pixels=hashlib.sha256(image.tobytes()).hexdigest()
            image_path=root/'fixtures'/(spec['id']+'.png')
            image.save(image_path)
            crop_path=root/'fixtures'/(spec['id']+'-roi.png')
            image.crop(roi).save(crop_path)
            expected='\n'.join(spec['lines'])
            case={**spec,'expected':expected,'roi':list(roi),'image':image_path.relative_to(root).as_posix(),
                  'pixels_sha256':pixels,'size':list(image.size)}
            case['image_crop']=crop_path.relative_to(root).as_posix()
            # Real baseline context is needed by production region expansion.
            start=time.perf_counter()
            try:
                reference=ocr.recognize(image)
            except MemoryError:
                raise
            except Exception as exc:
                reference=[]
                case['baseline_context_error']=type(exc).__name__+': '+str(exc)
            case['baseline_context_seconds']=time.perf_counter()-start
            corpus.write(json.dumps(case,ensure_ascii=False)+'\n');corpus.flush()
            order_offset=(case_number-1)%len(schedule)
            for repetition in range(repeats):
                order=schedule[(repetition+order_offset)%len(schedule)]
                for position,mode in enumerate(order):
                    result=measure(ocr,image,mode,reference,roi)
                    result.update(case_id=spec['id'],category=spec['category'],mode=mode,
                                  repetition=repetition,order_position=position,
                                  score=score(expected,result['text'],result['failed']))
                    if 'merged_text' in result:result['merged_score']=score(expected,result['merged_text'])
                    trials.write(json.dumps(result,ensure_ascii=False)+'\n');trials.flush();count+=1
            if hashlib.sha256(image.tobytes()).hexdigest()!=pixels:raise RuntimeError('Input pixels changed: '+spec['id'])
            print(json.dumps({'completed_cases':case_number,'total_cases':len(plan),'trials':count,
                              'last_case':spec['id'],'elapsed_seconds':round(time.perf_counter()-run_start,1)},ensure_ascii=False),flush=True)
    if preserve_product()!=before:raise RuntimeError('Product source changed during benchmark')
    completion={'complete':True,'cases':len(plan),'trials':count,'elapsed_seconds':time.perf_counter()-run_start,
                'product_source_unchanged':True}
    (root/'completion.json').write_text(json.dumps(completion,indent=2)+'\n',encoding='utf-8')
    from quality_report import build_report
    build_report(root)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--repeats',type=int,default=6)
    args=parser.parse_args()
    run(args.output.resolve(),args.repeats)


if __name__=='__main__':main()
