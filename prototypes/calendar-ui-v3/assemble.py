"""Publish only synthetic review assets, while proving product/v2 files are unchanged."""
import ast
import hashlib
from html import escape
import importlib.util
import json
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];LOCAL=ROOT/'.local/calendar-ui-v3'
V2=ROOT/'prototypes/calendar-ui-v2'
spec=importlib.util.spec_from_file_location('review_manifest',ROOT/'scripts/module_manifest.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
before=json.loads((LOCAL/'before-source.json').read_text(encoding='utf-8'));now=module.manifest(ROOT)
changed=[name for name in before.keys()|now.keys() if before.get(name)!=now.get(name)]
assert not changed,changed
before_v2=json.loads((LOCAL/'before-v2.json').read_text(encoding='utf-8'))
after_v2={str(p.relative_to(V2)):hashlib.sha256(p.read_bytes()).hexdigest() for p in V2.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
assert before_v2==after_v2,'Previous proposal must be preserved'
def class_ast(path,name):
    return ast.dump(next(n for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.ClassDef) and n.name==name),include_attributes=False)
for name in ('MonthDelegate','MonthBoard','WeekBoard'):
    assert class_ast(V2/'preview.py',name)==class_ast(HERE/'preview.py',name),name
exe=ROOT/'releases/Workdori-0.2.22-common-backup/업무돌이-0.2.22.exe'
with exe.open('rb') as stream:exe_hash=hashlib.file_digest(stream,'sha256').hexdigest()
assert exe_hash=='f4d41f717a5090855f7ee98c0b4c4d7a718457dfcd7fc30c7a2fe1de557801cd'
reports={};native_new=0;native_reference=0
for scale in ('100','200'):
    d=json.loads((LOCAL/f'final-{scale}/result.json').read_text(encoding='utf-8'))
    assert d['passed'] and not d['errors'] and d['platform']=='windows'
    native_new+=sum(not s['reference'] for s in d['screens']);native_reference+=sum(s['reference'] for s in d['screens'])
    reports[scale]={'passed':True,'checks':len(d['checks']),'new_screens':sum(not s['reference'] for s in d['screens']),
                    'v2_reference_screens':sum(s['reference'] for s in d['screens']),'measurements':d['measurements']}
    target=HERE/'captures'/scale;target.mkdir(parents=True,exist_ok=True)
    for image in (LOCAL/f'final-{scale}').glob('*.png'):shutil.copy2(image,target/image.name)
    verification=HERE/'verification';verification.mkdir(exist_ok=True)
    shutil.copy2(LOCAL/f'final-{scale}/result.json',verification/f'ui-{scale}.json')
    old_report=json.loads((ROOT/f'.local/calendar-ui-v2/before-{scale}/create.json').read_text(encoding='utf-8'))
    assert old_report['passed'] and old_report['frozen'] and not old_report['business_database_used']
    target=HERE/'captures'/f'product-{scale}';target.mkdir(parents=True,exist_ok=True)
    for theme in ('dark','light'):
        for view in ('month','week','day'):
            shutil.copy2(V2/f'screenshots/before-{scale}/{theme}-{view}.png',target/f'{theme}-{view}.png')
summary={'baseline':'Workdori 0.2.22','stage':'UI proposal 3 only','synthetic_only':True,
    'product_files_checked':len(now),'product_files_changed':changed,'prior_proposal_unchanged':True,
    'month_cells_and_week_board_unchanged':True,'official_exe_sha256':exe_hash,'official_exe_changed':False,
    'actual_business_database_opened':False,'new_exe_built':False,'native_new_screens':native_new,
    'native_v2_comparison_screens':native_reference,'prior_actual_exe_screens_reused':12,'windows_qt':reports,
    'unverified':['Windows display settings and mixed-DPI monitors','Production editor, storage failure, restart and repeat-rule integration'],
    'reference_notes':['Actual EXE references reused from prior synthetic verification; EXE hash rechecked, not re-executed this turn',
                       'V2 references newly rendered unchanged source with the same synthetic long title/body as V3',
                       'Actual EXE was captured Nov 13; proposal today marker is Nov 14']}
(HERE/'verification/summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')

def image(path,caption):
    assert (HERE/path).is_file(),path
    return f'<figure><figcaption>{escape(caption)}</figcaption><a href="{path}" target="_blank"><img loading="lazy" src="{path}" alt="{escape(caption)}"></a></figure>'

def pair(scale,theme,left,right,left_caption,right_caption):
    return '<div class="pair">'+image(f'captures/{scale}/{theme}-{left}.png',left_caption)+image(f'captures/{scale}/{theme}-{right}.png',right_caption)+'</div>'

html=['''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>업무돌이 0.2.22 · 달력 3차 UI 시안</title><style>
body{margin:0;background:#171b23;color:#f1f3f8;font:16px/1.7 "Malgun Gothic",sans-serif}main{max-width:1640px;margin:auto;padding:28px}h1{font-size:28px}h2{font-size:22px;margin-top:36px}h3{font-size:18px}a{color:#8db6ff}nav{display:flex;gap:16px;flex-wrap:wrap}details{background:#222733;border:1px solid #3d4759;border-radius:8px;padding:14px;margin:14px 0}summary{cursor:pointer;font-weight:bold}.pair{display:grid;grid-template-columns:1fr 1fr;gap:14px}figure{margin:10px 0}figcaption{font-size:14px;color:#b7c1d0;margin:5px 0}img{width:100%;height:auto;display:block;border:1px solid #3d4759}.note{padding:14px;border-left:3px solid #699bf7;background:#222733}small{color:#b7c1d0}@media(max-width:900px){.pair{grid-template-columns:1fr}main{padding:16px}}</style>
<main><h1>업무돌이 0.2.22 · 달력 3차 UI 시안</h1>
<p class="note">승인 전 검토용입니다. 제품 코드·실제 업무 DB·사용자 일정·정식 EXE는 변경하지 않았습니다. 아래는 합성 자료로 촬영한 실제 Windows Qt 화면입니다. 이미지를 누르면 원본 크기로 볼 수 있습니다.</p>
<nav><a href="#proposal">3차 시안</a><a href="#comparison">2차와 비교</a><a href="#product">기존 0.2.22 EXE와 비교</a><a href="#scroll">클릭·스크롤 전후</a><a href="#small">작은 창</a><a href="README.md">설계·검증 보고</a></nav>
<p>월력 오른쪽은 목록 60%·상세 40%, 주력은 너비를 바꾸지 않는 상세 접기/펼치기, 일력은 2줄 제목과 체크/선택 분리가 핵심입니다. 원문 전체는 상세 문서에서 줄바꿈하고 스크롤로 확인합니다.</p>
<h2 id="proposal">월력·주력·일력</h2>''']
for scale in ('100','200'):
    for theme,label in (('dark','다크'),('light','라이트')):
        html.append(f'<details {"open" if scale=="100" and theme=="dark" else ""}><summary>{label} · Qt {scale}% · 3차 시안</summary>')
        for file,caption in (('month-many','월력 · 하루 24건 / 목록과 상세 분리'),('month-long','월력 · 매우 긴 제목과 원문 상세'),
            ('month-long-body','월력 · 상세 본문만 스크롤'),('week-collapsed','주력 · 상세 접힘 / 수정·삭제 접근 유지'),
            ('week-expanded','주력 · 상세 펼침 / 원문 제목과 본문'),('week-expanded-body','주력 · 읽기 폭 제한 / 본문 스크롤'),
            ('day-long','일력 · 목록 최대 2줄 / 상세 전체 제목'),('day-mixed','일력 · 완료와 미완료 혼합'),('day-empty','일력 · 빈 날짜')):
            html.append(image(f'captures/{scale}/{theme}-{file}.png',caption))
        html.append('</details>')
html.append('<h2 id="comparison">2차 시안 → 3차 시안 · 같은 합성 자료</h2><p>2차 시안 코드는 그대로 두고, 3차와 같은 긴 제목·본문을 메모리에 넣어 새로 촬영했습니다. 저장 자료를 변경한 비교가 아닙니다.</p>')
for scale in ('100','200'):
    for theme,label in (('dark','다크'),('light','라이트')):
        html.append(f'<details><summary>{label} · Qt {scale}% · 2차/3차 전후</summary>')
        for old,new,caption in (('v2-month','month-long','월력 오른쪽 패널'),('v2-week','week-expanded','주력 펼친 상세'),('v2-day','day-long','일력 긴 제목')):
            html.append('<h3>'+caption+'</h3>'+pair(scale,theme,old,new,'2차 시안 · 변경 없음','3차 시안 · 제품 미적용'))
        html.append('</details>')
html.append('<h2 id="product">기존 0.2.22 실제 EXE → 3차 시안</h2><p>기존 EXE 캡처는 앞선 합성 검증 자료를 재사용했습니다. 이번에는 EXE를 다시 실행하지 않았으며 동일 파일인지 해시로 확인했습니다. 양쪽 모두 같은 514개 합성 회차와 선택일 11월 15일입니다. 오늘 표시만 촬영일(기존 11월 13일 / 시안 11월 14일)에 따라 다릅니다.</p>')
for scale in ('100','200'):
    for theme,label in (('dark','다크'),('light','라이트')):
        html.append(f'<details><summary>{label} · Qt {scale}% · 실제 EXE/3차</summary>')
        for view,caption in (('month','월력'),('week','주력'),('day','일력')):
            html.append('<h3>'+caption+'</h3><div class="pair">'+image(f'captures/product-{scale}/{theme}-{view}.png','기존 0.2.22 EXE · 이전 합성 캡처')+image(f'captures/{scale}/{theme}-baseline-{view}.png','3차 시안 · 같은 합성 자료')+'</div>')
        html.append('</details>')
html.append('<h2 id="scroll">선택·완료·날짜 이동의 구분</h2><p>행 클릭은 선택만 합니다. 체크박스는 체크한 회차만 완료/해제하며 선택과 스크롤을 바꾸지 않습니다. 날짜를 바꾸면 새 목록을 맨 위부터 보여주고 존재하지 않는 선택은 비웁니다.</p>')
for scale in ('100','200'):
    for theme,label in (('dark','다크'),('light','라이트')):
        html.append(f'<details><summary>{label} · Qt {scale}% · 동작 전후</summary>')
        html.append(pair(scale,theme,'check-scroll-before','check-scroll-after','다른 행의 체크박스를 누르기 전','완료만 변경 / 기존 선택·스크롤 유지'))
        html.append(pair(scale,theme,'date-scroll-before','date-scroll-reset','11월 12일 · 아래로 스크롤한 목록','11월 13일 · 맨 위 / 선택 없음'))
        html.append('</details>')
html.append('<h2 id="small">작은 창 · 640×480 논리 px</h2><p>주력은 7열을 절대 여러 행으로 바꾸지 않습니다. 가로 스크롤과 날짜별 세로 스크롤을 유지합니다. 상세 접힘/펼침 모두 수정·삭제에 접근할 수 있습니다. 작은 창의 매우 긴 제목과 본문은 상세 문서 안에서 스크롤합니다.</p>')
for scale in ('100','200'):
    for theme,label in (('dark','다크'),('light','라이트')):
        html.append(f'<details><summary>{label} · Qt {scale}% · 작은 창</summary>')
        for file,caption in (('small-month','월력 · 달력 아래 목록/상세'),('small-week','주력 · 상세 펼침'),('small-week-collapsed','주력 · 상세 접힘'),('small-day','일력 · 목록 위/상세 아래')):
            html.append(image(f'captures/{scale}/{theme}-{file}.png',caption))
        html.append('</details>')
html.append('<p class="note">시제품의 체크 상태는 메모리에서만 바뀝니다. 실제 편집기·저장·반복 수정/삭제·미저장 입력 보호 연결은 사용자 승인 후 기존 구현을 재사용하여 검증합니다. 이번에 정식 EXE를 만들거나 교체하지 않았습니다.</p></main></html>')
(HERE/'index.html').write_text('\n'.join(html),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
