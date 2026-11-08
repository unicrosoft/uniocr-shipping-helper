"""Group existing results by reviewed capability; never remove tests or rerun the app."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def read_cases(path):
    root=ET.parse(path).getroot()
    if root.tag not in ('testsuites','testsuite'):
        raise ValueError('Unsupported JUnit report')
    cases=[]
    for case in root.findall('.//testcase'):
        module=case.get('classname','').rsplit('.',1)[-1]
        name=case.get('name','')
        if not module.startswith('test_') or not name.startswith('test_'):
            raise ValueError('Missing test identity')
        state=('error' if case.find('error') is not None else 'failed' if case.find('failure') is not None
               else 'skipped' if case.find('skipped') is not None else 'passed')
        cases.append({'id':module+'.'+name,'function':module+'.'+name.split('[',1)[0],'module':module,'state':state})
    if not cases or len({c['id'] for c in cases})!=len(cases):
        raise ValueError('Empty or duplicate test result identities')
    suites=[root] if root.tag=='testsuite' else list(root.findall('testsuite'))
    counts=Counter(c['state'] for c in cases)
    expected={'tests':len(cases),'failures':counts['failed'],'errors':counts['error'],'skipped':counts['skipped']}
    for key,value in expected.items():
        if sum(int(s.get(key,0)) for s in suites)!=value:
            raise ValueError('JUnit totals disagree with individual results: '+key)
    return cases


def group_results(catalog,cases):
    features=catalog['features'];by_id={f['id']:f for f in features}
    if not features or len(by_id)!=len(features) or len({f['title'] for f in features})!=len(features):
        raise ValueError('Duplicate or empty feature definitions')
    modules={};overrides={}
    for feature in features:
        if type(feature['counted']) is not bool:raise ValueError('Invalid counted flag')
        for module in feature['modules']:
            module='test_'+module
            if module in modules:raise ValueError('Module assigned more than once: '+module)
            modules[module]=feature['id']
    for rule in catalog['overrides']:
        if rule['feature'] not in by_id or rule['test'] in overrides:
            raise ValueError('Duplicate or unknown override: '+rule['test'])
        overrides[rule['test']]=rule['feature']
    grouped={key:[] for key in by_id}
    seen=set();used_overrides=set()
    for case in cases:
        if case['state'] not in ('passed','failed','error','skipped'):raise ValueError('Invalid result state')
        if case['id'] in seen:raise ValueError('Duplicate test result: '+case['id'])
        seen.add(case['id'])
        key=overrides.get(case['function'],modules.get(case['module']))
        if key is None:raise ValueError('Unclassified test; review its function first: '+case['id'])
        if case['function'] in overrides:used_overrides.add(case['function'])
        grouped[key].append(case)
    stale=set(overrides)-used_overrides
    if stale:raise ValueError('Catalog refers to absent tests: '+', '.join(sorted(stale)))
    result=[]
    for feature in features:
        evidence=grouped[feature['id']];states=Counter(c['state'] for c in evidence)
        status=('failed' if states['failed'] or states['error'] else 'unverified' if not states['passed']
                else 'partial' if states['skipped'] else 'passed')
        result.append({**feature,'status':status,'scenario_count':len(evidence),
            'function_count':len({c['function'] for c in evidence}),'outcomes':dict(states),'cases':evidence})
    return {'counted_features':sum(f['counted'] for f in result),
        'passed_features':sum(f['counted'] and f['status']=='passed' for f in result),
        'unverified_features':sum(f['counted'] and f['status'] in ('unverified','partial') for f in result),
        'failed_features':sum(f['counted'] and f['status']=='failed' for f in result),
        'raw_scenarios':len(cases),'features':result}


def attach_release(root,path,cases,report,catalog):
    evidence=read_json(path);counts=Counter(c['state'] for c in cases)
    totals={'tests':len(cases),'errors':counts['error'],'failures':counts['failed'],'skipped':counts['skipped']}
    if any(evidence['tests'][k]!=v for k,v in totals.items()):
        raise ValueError('Release and JUnit results do not match')
    native={}
    for family,record in evidence['native'].items():
        summary_path=(root/record['path']).resolve()
        if not summary_path.is_relative_to((root/'verification').resolve()):
            raise ValueError('Native evidence must be under verification/')
        summary=read_json(summary_path)
        if summary!=record['summary'] or summary.get('SHA256','').lower()!=evidence['exe_sha256'].lower():
            raise ValueError('Native evidence changed or belongs to another EXE: '+family)
        native[family]={'passed':summary['Passed'],'path':record['path'],
            'scales':[{'factor':s['Factor'],'checks':s['Checks'],'reopen_checks':s.get('ReopenChecks',0)} for s in summary['Scales']]}
    for feature in report['features']:
        missing=set(feature['native_families'])-native.keys()
        if missing:raise ValueError('Missing native evidence: '+', '.join(sorted(missing)))
        feature['legacy_ocr_related']=feature['id'] in catalog.get('legacy_feature_ids',[])
        if feature['legacy_ocr_related'] and not evidence['legacy_ocr']['passed']:feature['status']='failed'
        feature['native_evidence']=[{'family':key,**native[key]} for key in feature['native_families']]
        if any(not row['passed'] for row in feature['native_evidence']):feature['status']='failed'
        limitation=evidence.get('feature_limitations',{}).get(feature['id'])
        if limitation:
            if not isinstance(limitation,str):raise ValueError('Feature limitation must be human-readable text')
            feature['limitation']=limitation
            if feature['status']=='passed':feature['status']='partial'
    report['passed_features']=sum(f['counted'] and f['status']=='passed' for f in report['features'])
    report['failed_features']=sum(f['counted'] and f['status']=='failed' for f in report['features'])
    report['unverified_features']=sum(f['counted'] and f['status'] in ('unverified','partial') for f in report['features'])
    report['release']={'version':evidence['version'],'exe_sha256':evidence['exe_sha256'],
        'native_families':native,'legacy_ocr':evidence['legacy_ocr'],
        'migration':evidence.get('verified_313_migration'),'unverified':evidence['unverified']}


def markdown(report,junit):
    statuses={'passed':'통과','partial':'부분 확인 · 제한 참고','unverified':'미검증','failed':'실패'}
    lines=['# 기능별 테스트 집계','',
        f"현재 검증 목록을 기능별로 묶으면 **{report['counted_features']}건**입니다. 기록된 검사 조건에서 통과 {report['passed_features']}건, 실패 {report['failed_features']}건, 일부/전체 미검증 {report['unverified_features']}건입니다.",'',
        '같은 기능은 단위 검사·통합 검사·EXE 검사에 반복 등장해도 1건으로 집계합니다. 매개변수, 창 크기, 배율, 재실행, 실패 조건은 그 기능의 세부 시나리오입니다. 기존 검사 코드와 결과는 삭제하지 않았습니다.', '',
        f"기존 자동 검사 **{report['raw_scenarios']}개**는 실행된 세부 시나리오 수이며 서로 다른 기능 수가 아닙니다. 검증 도구 자체의 검사도 이 원래 실행 수에 남기되 제품 기능 수에서는 제외합니다.",'',
        '## 기능당 한 행','', '| 기능 | 결과 | 자동 검사 시나리오 | 관련 EXE 검증 |','|---|---|---:|---|']
    for feature in report['features']:
        if not feature['counted']:continue
        native=(', '.join(feature['native_families']) or '기존 UniOCR 통합 회귀에서 확인') if 'release' in report else '이번 집계에 연결하지 않음'
        lines.append(f"| {feature['title']} | {statuses[feature['status']]} | {feature['scenario_count']} | {native} |")
    for feature in report['features']:
        if feature.get('limitation'):lines+=['',feature['title']+' 제한: '+feature['limitation']]
    lines+=['','## 집계에서 제외한 검증 지원 검사','']
    for feature in report['features']:
        if not feature['counted']:lines.append(f"- {feature['title']}: {feature['scenario_count']}개 세부 검사, {statuses[feature['status']]}. 결과는 원래 실행 수에 보존합니다.")
    lines+=['','## 실행 근거와 한계','',f'- 자동 검사 원본: `{junit}`. 각 기능의 실제 검사 이름·매개변수·상태는 같은 이름의 JSON 목록에서 추적할 수 있습니다.']
    if 'release' in report:
        release=report['release']
        lines += [f"- 출고도우미 {release['version']}의 같은 EXE에서 기존 기능 묶음을 100%·200% Qt 배율로 실행한 결과를 연결했습니다. 배율별 반복을 새 기능으로 세지 않습니다.",
          f"- 기존 UniOCR {release['legacy_ocr']['checks']}개 검사는 통합 증거입니다. 이 숫자를 기능 수에 더하지 않습니다.",
          '- 원본 실행 기록과 배포본은 그대로 보존했습니다. 이번 집계 정리는 앱을 다시 실행하거나 실제 업무 데이터를 수정한 작업이 아닙니다.',
          '- 물리 혼합 DPI·다른 PC·실제 업무 DB 전환·전원/디스크 장애·전체 OCR 문자 정확도의 미검증 상태는 그대로입니다. 기능별 통과는 기존에 검사한 조건 안에서의 결과입니다.',
          f"- EXE SHA256: `{release['exe_sha256']}`."]
    if 'release' in report and report['release'].get('migration'):
        lines.append(f"- DB 전환 {len(report['release']['migration']['checks'])}개 검사는 관련 저장 기능의 증거이며 기능 수에 더하지 않습니다.")
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--junit',type=Path,required=True)
    parser.add_argument('--catalog',type=Path,default=Path('docs/test-feature-catalog.json'))
    parser.add_argument('--release-evidence',type=Path)
    parser.add_argument('--output',type=Path,required=True,help='New output stem; creates .json and .md without overwriting')
    args=parser.parse_args();root=Path(__file__).resolve().parents[1]
    for suffix in ('.json','.md'):
        if Path(str(args.output)+suffix).exists():raise FileExistsError('Preserve the existing report; choose a new output name')
    cases=read_cases(args.junit);catalog=read_json(args.catalog);report=group_results(catalog,cases)
    if args.release_evidence:attach_release(root,args.release_evidence,cases,report,catalog)
    report['inputs']={name:{'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()} for name,path in
        [('junit',args.junit),('catalog',args.catalog)]+([('release',args.release_evidence)] if args.release_evidence else [])}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    for suffix,contents in (('.json',json.dumps(report,ensure_ascii=False,indent=2)+'\n'),('.md',markdown(report,args.junit))):
        with Path(str(args.output)+suffix).open('x',encoding='utf-8') as target:target.write(contents)
    print(json.dumps({key:report[key] for key in ('counted_features','passed_features','failed_features','unverified_features','raw_scenarios')},ensure_ascii=False))


if __name__=='__main__':main()
