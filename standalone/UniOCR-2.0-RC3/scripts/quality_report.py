"""Summarize every predeclared P3 case; never select the best OCR repetition."""
from collections import defaultdict
import csv
import html
import json
from pathlib import Path
import statistics

MODES=('baseline','contrast','region')
LABELS={'baseline':'기본 OCR','contrast':'대비 보정','region':'영역 재인식'}
CATEGORIES={'small':'작은 글자','faint':'흐린 글자','number':'번호','amount':'금액','code':'영문 혼합 코드','blank':'빈 화면 대조군'}


def median(values):
    return statistics.median(values)


def percentile(values, fraction):
    values=sorted(values);position=(len(values)-1)*fraction
    index=int(position);weight=position-index
    return values[index]*(1-weight)+values[min(index+1,len(values)-1)]*weight


def summarize(cases,trials,repeats):
    by_case=defaultdict(list)
    for row in trials:
        if row['case_id'] not in cases or row['mode'] not in MODES:raise ValueError('Unknown trial')
        by_case[(row['case_id'],row['mode'])].append(row)
    for case_id in cases:
        for mode in MODES:
            group=by_case[(case_id,mode)]
            if sorted(r['repetition'] for r in group)!=list(range(repeats)):
                raise ValueError('Incomplete or duplicate trials: '+case_id+' '+mode)
    records=[]
    for (case_id,mode),group in sorted(by_case.items()):
        group=sorted(group,key=lambda row:row['repetition'])
        records.append({'case_id':case_id,'category':cases[case_id]['category'],'mode':mode,
                        'mean_errors':statistics.mean(r['score']['errors'] for r in group),
                        'characters':group[0]['score']['characters'],
                        'median_ms':median([r['seconds']*1000 for r in group]),
                        'min_ms':min(r['seconds']*1000 for r in group),
                        'max_ms':max(r['seconds']*1000 for r in group),
                        'exact_runs':sum(r['score']['exact'] for r in group),
                        'copy_exact_runs':sum(r['score']['copy_exact'] for r in group),
                        'failed_runs':sum(r['failed'] for r in group),
                        'output_variants':len({r['text'] for r in group}),
                        'first_text':group[0]['text'],
                        'region_empty_runs':sum(r.get('empty_preserves_baseline',False) for r in group),
                        'merged_mean_errors':statistics.mean(r['merged_score']['errors'] for r in group) if all('merged_score' in r for r in group) else None})
    lookup={(r['case_id'],r['mode']):r for r in records}

    def aggregate(ids):
        result={'cases':len(ids),'characters':sum(lookup[(i,'baseline')]['characters'] for i in ids),'modes':{}}
        for mode in MODES:
            rows=[lookup[(i,mode)] for i in ids]
            errors=sum(row['mean_errors'] for row in rows)
            result['modes'][mode]={'mean_error_sum':errors,
                'cer_percent':None if not result['characters'] else 100*errors/result['characters'],
                'exact_percent':100*sum(row['exact_runs'] for row in rows)/(len(ids)*repeats),
                'copy_exact_percent':100*sum(row['copy_exact_runs'] for row in rows)/(len(ids)*repeats),
                'median_case_ms':median([row['median_ms'] for row in rows]),
                'p95_case_ms':percentile([row['median_ms'] for row in rows],.95),
                'failed_runs':sum(row['failed_runs'] for row in rows),
                'varying_cases':sum(row['output_variants']>1 for row in rows),
                'empty_region_cases':sum(row['region_empty_runs']>0 for row in rows)}
            if mode!='baseline':
                deltas=[row['mean_errors']-lookup[(row['case_id'],'baseline')]['mean_errors'] for row in rows]
                result['modes'][mode]['paired']={'better':sum(d<0 for d in deltas),'same':sum(d==0 for d in deltas),'worse':sum(d>0 for d in deltas)}
        merged=[lookup[(i,'region')]['merged_mean_errors'] for i in ids]
        result['merged_region_cer_percent']=None if not result['characters'] or any(v is None for v in merged) else 100*sum(merged)/result['characters']
        paired_times=[(lookup[(i,'baseline')]['median_ms']+lookup[(i,'region')]['median_ms']) for i in ids]
        result['estimated_base_plus_region_median_ms']=median(paired_times)
        return result

    text_ids=[i for i,c in cases.items() if c['category']!='blank']
    result={'complete':True,'repeats':repeats,'text_cases':len(text_ids),'blank_cases':len(cases)-len(text_ids),
            'overall':aggregate(text_ids),
            'categories':{category:aggregate([i for i in text_ids if cases[i]['category']==category]) for category in CATEGORIES if category!='blank'},
            'contexts':{context:aggregate([i for i in text_ids if cases[i]['context']==context]) for context in ('compact','large')},
            'blank':{}, 'cases':records}
    for mode in MODES:
        blank_groups=[by_case[(i,mode)] for i,c in cases.items() if c['category']=='blank']
        result['blank'][mode]={'false_positive_cases':sum(any(r['text'].strip() for r in group) for group in blank_groups),
                               'failed_runs':sum(r['failed'] for group in blank_groups for r in group)}
    return result


def build_report(root):
    protocol=json.loads((root/'protocol.json').read_text(encoding='utf-8'))
    completion=json.loads((root/'completion.json').read_text(encoding='utf-8'))
    cases={row['id']:row for row in (json.loads(line) for line in (root/'corpus.jsonl').read_text(encoding='utf-8').splitlines())}
    trials=[json.loads(line) for line in (root/'trials.jsonl').read_text(encoding='utf-8').splitlines()]
    if not completion['complete'] or len(cases)!=protocol['case_count'] or len(trials)!=len(cases)*3*protocol['repeats']:
        raise ValueError('Measurement is incomplete')
    result=summarize(cases,trials,protocol['repeats'])
    (root/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (root/'case-results.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream,fieldnames=['case_id','category','mode','mean_errors','characters','median_ms','min_ms','max_ms','exact_runs','copy_exact_runs','failed_runs','output_variants','first_text','region_empty_runs','merged_mean_errors'])
        writer.writeheader();writer.writerows(result['cases'])
    with (root/'trials.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream,fieldnames=['case_id','category','mode','repetition','order_position','seconds','expected','text','errors','characters','exact','copy_exact','failed'])
        writer.writeheader()
        for row in trials:
            writer.writerow({**{key:row[key] for key in ['case_id','category','mode','repetition','order_position','seconds','text','failed']},
                             'expected':cases[row['case_id']]['expected'],
                             **{key:row['score'][key] for key in ['errors','characters','exact','copy_exact']}})
    text=['# UniOCR P3 합성 자료 측정 결과','',
          f"텍스트 {result['text_cases']}개와 빈 화면 {result['blank_cases']}개, 각 경로 {result['repeats']}회 반복을 완료했습니다. CER는 낮을수록 좋습니다. 결과는 이 합성 집합에 한정됩니다.",'',
          '| 구분 | 기본 CER | 대비 CER | 영역 후보 CER |', '|---|---:|---:|---:|']
    for category,group in result['categories'].items():
        values=[f"{group['modes'][mode]['cer_percent']:.2f}%" for mode in MODES]
        text.append('| '+CATEGORIES[category]+' | '+' | '.join(values)+' |')
    text+=['','| 경로 | 전체 CER | 문자열 일치 | 공백/줄바꿈 포함 일치 | 케이스 중앙 시간 | p95 케이스 시간 |','|---|---:|---:|---:|---:|---:|']
    for mode,row in result['overall']['modes'].items():
        text.append(f"| {LABELS[mode]} | {row['cer_percent']:.2f}% | {row['exact_percent']:.2f}% | {row['copy_exact_percent']:.2f}% | {row['median_case_ms']:.1f} ms | {row['p95_case_ms']:.1f} ms |")
    text+=['','영역 시간은 기본 OCR이 끝난 후의 추가 처리 시간입니다. ROI는 정답을 그릴 때 고정했으며 수동으로 영역을 알려준 정보 이득을 포함합니다. 전체 화면과 동등한 자동 인식 조건이 아닙니다.',
           '영역 후보는 원문 그대로 평가했습니다. 앱에서 후보가 비어 있으면 기존 결과를 유지하는 점은 merged_region_cer_percent와 region_empty_runs에서 별도 확인합니다. 후보 적용을 자동 추천하지 않습니다.',
           '시간은 각 케이스의 6회 중앙값을 다시 집계한 값입니다. 모델 준비·최초 추론은 protocol.json에 별도로 있으며 파일 생성/저장·GUI·사람의 영역 선택 시간은 포함하지 않습니다.',
           '', '[전체 케이스 화면](report.html) · [케이스별 CSV](case-results.csv) · [실행별 CSV](trials.csv) · [프로토콜](protocol.json) · [원시 JSONL](trials.jsonl)']
    (root/'report.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    esc=lambda value:html.escape(str(value),quote=True)
    parts=['<!doctype html><html lang="ko"><meta charset="utf-8"><title>UniOCR P3 합성 자료 측정</title>',
           '<style>body{font:15px system-ui;margin:32px auto;max-width:1200px;padding:0 20px;color:#182334;background:#f7f9fc}table{border-collapse:collapse;width:100%;background:white}th,td{border:1px solid #cdd5e0;padding:9px;text-align:left}pre{white-space:pre-wrap;word-break:break-all;font:14px Consolas,monospace}details{margin:14px 0;padding:12px;background:white;border:1px solid #cdd5e0;border-radius:8px}summary{cursor:pointer;font-weight:600}img{max-width:100%;height:auto}small{color:#596579}.bad{color:#ab291b}.good{color:#08794b}</style>',
           '<h1>UniOCR P3 합성 자료 측정</h1><p>제품은 1.20 그대로입니다. 기본·대비·영역 재인식을 비교합니다. CER는 공백만 제외하며 대소문자·숫자·기호를 유지합니다.</p>',
           '<p>각 케이스는 6회 실행했습니다. 아래 원문은 첫 반복의 출력이며 최고 결과를 선택한 것이 아닙니다. 영역 후보는 사전에 지정한 ROI 조건이며, 시간은 기본 OCR 이후의 추가 처리 시간입니다.</p>',
           '<table><tr><th>구분</th><th>기본 CER</th><th>대비 CER</th><th>영역 후보 CER</th></tr>']
    for category,group in result['categories'].items():
        parts.append('<tr><td>'+CATEGORIES[category]+'</td>'+''.join(f"<td>{group['modes'][m]['cer_percent']:.2f}%</td>" for m in MODES)+'</tr>')
    parts.append('</table>')
    lookup={(r['case_id'],r['mode']):r for r in result['cases']}
    for category in CATEGORIES:
        parts.append('<h2>'+CATEGORIES[category]+'</h2>')
        for case_id,case in sorted(cases.items()):
            if case['category']!=category:continue
            base=lookup[(case_id,'baseline')]['mean_errors']
            flags=[]
            for mode in ('contrast','region'):
                delta=lookup[(case_id,mode)]['mean_errors']-base
                flags.append(f"{LABELS[mode]} {'개선' if delta<0 else '악화' if delta>0 else '동일'} {delta:+g}자")
            parts.append('<details><summary>'+esc(case_id)+' — '+esc(' · '.join(flags))+'</summary>')
            parts.append('<p>'+esc(f"{case['size']} · {case['font']} · 글꼴 {case['font_pixels']}px · 흐림 {case['blur']} · ink {case['ink']} · {case['paper']}")+'</p>')
            parts.append('<b>정답 원문</b><pre>'+esc(case['expected'])+'</pre><table><tr><th>경로</th><th>OCR 첫 반복 원문</th><th>평균 오류 수</th><th>중앙 시간</th></tr>')
            for mode in MODES:
                row=lookup[(case_id,mode)]
                parts.append('<tr><td>'+LABELS[mode]+'</td><td><pre>'+esc(row['first_text'])+f"</pre></td><td>{row['mean_errors']:g}</td><td>{row['median_ms']:.1f} ms</td></tr>")
            parts.append('</table><p><small>영역은 고정 ROI에서 얻은 후보입니다. 빈 후보를 원래 앱은 적용하지 않습니다. 아래는 정답 영역의 원본 픽셀이며 클릭하면 전체 합성 원본을 엽니다.</small></p><a href="'+esc(case['image'])+'"><img loading="lazy" src="'+esc(case['image_crop'])+'" alt="합성 원본 영역 '+esc(case_id)+'"></a></details>')
    parts.append('</html>')
    (root/'report.html').write_text('\n'.join(parts),encoding='utf-8')
    print(json.dumps({'complete':True,'report':str(root/'report.html'),'overall':result['overall']},ensure_ascii=False),flush=True)


if __name__=='__main__':
    import sys
    build_report(Path(sys.argv[1]).resolve())
