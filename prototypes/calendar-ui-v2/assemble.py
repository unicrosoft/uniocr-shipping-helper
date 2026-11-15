"""Package local synthetic screenshots and verify product sources stayed unchanged."""
import hashlib
from html import escape
import importlib.util
import json
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
LOCAL=ROOT/'.local/calendar-ui-v2'
spec=importlib.util.spec_from_file_location('review_manifest',ROOT/'scripts/module_manifest.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
before=json.loads((LOCAL/'before-source.json').read_text(encoding='utf-8'))
now=module.manifest(ROOT)
changed=[name for name in before.keys()|now.keys() if before.get(name)!=now.get(name)]
assert not changed,changed
exe=ROOT/'releases/Workdori-0.2.22-common-backup/업무돌이-0.2.22.exe'
with exe.open('rb') as stream:exe_hash=hashlib.file_digest(stream,'sha256').hexdigest()
assert exe_hash=='f4d41f717a5090855f7ee98c0b4c4d7a718457dfcd7fc30c7a2fe1de557801cd'
reports={}
for scale in ('100','200'):
    old=json.loads((LOCAL/f'before-{scale}/create.json').read_text(encoding='utf-8'))
    new=json.loads((LOCAL/f'review-{scale}/result.json').read_text(encoding='utf-8'))
    assert old['passed'] and old['frozen'] and not old['business_database_used'] and not old['errors']
    assert new['passed'] and new['platform']=='windows' and not new['errors']
    assert len(new['screens'])==20
    reports[scale]={'baseline_checks':len(old['checks']),'proposal_checks':len(new['checks']),
                    'proposal_screens':len(new['screens']),'passed':True}
    for source,destination in ((f'before-{scale}',f'before-{scale}'),(f'review-{scale}',f'after-{scale}')):
        target=HERE/'screenshots'/destination;target.mkdir(parents=True,exist_ok=True)
        for path in (LOCAL/source).glob('*.png'):
            shutil.copy2(path,target/path.name)
    folder=HERE/'verification';folder.mkdir(exist_ok=True)
    shutil.copy2(LOCAL/f'review-{scale}/result.json',folder/f'proposal-{scale}.json')
summary={'baseline':'Workdori 0.2.22','synthetic_only':True,'product_files_checked':len(now),
    'product_files_changed':changed,'official_exe_sha256':exe_hash,'official_exe_changed':False,
    'actual_business_database_opened':False,'new_exe_built':False,'native_windows_qt':reports,
    'limits':['Qt scale override, not Windows display settings or mixed-DPI hardware',
              'Proposal CRUD/save failure examples operate in RAM; production integration not performed',
              'Baseline captured before midnight Nov 13; proposal today marker Nov 14']}
(HERE/'verification/summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')

def image(file,label):
    assert (HERE/file).is_file(),file
    return '<figure><figcaption>'+escape(label)+'</figcaption><a href="'+file+'" target="_blank"><img loading="lazy" src="'+file+'" alt="'+escape(label)+'"></a></figure>'

html=['''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>업무돌이 0.2.22 · 달력 UI 2차 검토</title>
<style>body{margin:0;background:#171b23;color:#f1f3f8;font:16px/1.7 "Malgun Gothic",sans-serif}main{max-width:1600px;margin:auto;padding:28px}h1{font-size:28px}h2{font-size:22px;margin-top:36px}a{color:#8db6ff}nav{display:flex;gap:16px;flex-wrap:wrap}details{background:#222733;border:1px solid #3d4759;border-radius:8px;padding:14px;margin:14px 0}summary{cursor:pointer;font-weight:bold}.pair{display:grid;grid-template-columns:1fr 1fr;gap:14px}figure{margin:10px 0}figcaption{font-size:14px;color:#b7c1d0;margin-bottom:5px}img{width:100%;height:auto;display:block;border:1px solid #3d4759}.note{padding:14px;border-left:3px solid #699bf7;background:#222733}.scenario{margin:20px 0}small{color:#b7c1d0}@media(max-width:900px){.pair{grid-template-columns:1fr}main{padding:16px}}</style>
<main><h1>업무돌이 0.2.22 · 달력 UI 2차 시안</h1>
<p class="note">실제 Windows Qt 화면입니다. 합성 자료만 사용했습니다. 제품 코드·실제 DB·기존 EXE는 변경하지 않았습니다. 이미지를 누르면 원본 크기로 볼 수 있습니다.</p>
<nav><a href="#compare">기존 화면과 비교</a><a href="#scenes">많은 일정·긴 본문·빈 날짜</a><a href="#small">작은 창</a><a href="README.md">설계·검증 보고</a></nav>
<p>월력은 미완료 제목 2~3개와 완료 건수, 주력은 7열과 날짜별 독립 스크롤, 일력은 목록 35% / 상세 65%를 기준으로 정리했습니다.</p>
<p><small>기존 EXE 촬영은 11월 13일, 시안 촬영은 자정 이후 11월 14일입니다. 같은 합성 자료와 선택일(11월 15일)을 사용하며 ‘오늘’ 표시는 촬영 날짜에 따라 다릅니다.</small></p><h2 id="compare">0.2.22 기존 EXE ↔ 개선 시안 · 같은 합성 자료</h2>''']
for scale in ('100','200'):
    for theme,name in (('dark','다크'),('light','라이트')):
        html.append(f'<details {"open" if scale=="100" and theme=="dark" else ""}><summary>{name} · Qt {scale}% · 월력 / 주력 / 일력</summary>')
        for view,title_,after in (('month','월력','month-normal'),('week','주력','week-baseline'),('day','일력','day-baseline')):
            html.append('<h3>'+title_+'</h3><div class="pair">'+image(f'screenshots/before-{scale}/{theme}-{view}.png','기존 0.2.22 EXE')+image(f'screenshots/after-{scale}/{theme}-{after}.png','개선 시안 · 제품 미적용')+'</div>')
        html.append('</details>')
html.append('<h2 id="scenes">추가 합성 시나리오</h2><p>추가 시나리오는 기존 EXE와 같은 자료를 비교한 화면이 아닙니다. 주력의 일별 건수는 0 / 1 / 10 / 24 / 3 / 6 / 0건입니다.</p>')
for scale in ('100','200'):
    for theme,name in (('dark','다크'),('light','라이트')):
        html.append(f'<details><summary>{name} · Qt {scale}% · 많은 일정 / 완료 혼합 / 긴 본문 / 빈 날짜</summary>')
        for file,title_ in (('month-many','월력 · 24건인 날짜'),('week-density','주력 · 7열 · 완료/미완료 혼합'),('day-long','일력 · 긴 제목과 원문 본문'),('day-empty','일정이 없는 날짜')):
            html.append(image(f'screenshots/after-{scale}/{theme}-{file}.png',title_))
        html.append('</details>')
html.append('<h2 id="small">작은 창 · 640 × 480 논리 크기</h2><p>주력은 7열을 유지하며 가로로 스크롤합니다. 월력은 달력 아래 목록·상세를, 일력은 목록 아래 상세를 배치합니다. 본문만 스크롤하며 수정·삭제는 하단에 남습니다.</p>')
for scale in ('100','200'):
    for theme,name in (('dark','다크'),('light','라이트')):
        html.append(f'<details><summary>{name} · Qt {scale}% · 작은 창</summary>')
        for view,title_ in (('month','월력'),('week','주력 · 7열 유지'),('day','일력')):
            html.append(image(f'screenshots/after-{scale}/{theme}-small-{view}.png',title_))
        html.append('</details>')
html.append('<p class="note">제품 적용은 승인 후 별도 단계입니다. 이 시제품의 완료 체크는 메모리에만 반영되며, 등록·수정·삭제·백업은 실제 저장 기능과 연결하지 않았습니다.</p></main></html>')
(HERE/'index.html').write_text('\n'.join(html),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
