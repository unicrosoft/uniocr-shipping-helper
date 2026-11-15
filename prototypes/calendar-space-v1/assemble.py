"""Assemble a local screenshot review, using synthetic prototype reports only."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
data={}
for scale in (100,200):
    folder=ROOT/f'.local/calendar-space-v1/qt{scale}-design'
    report=json.loads((folder/'result.json').read_text(encoding='utf-8'))
    assert report['product_source_unchanged'] and not report['errors'] and not report['failures']
    for sample in report['samples']:
        item=dict(sample)
        item['image']=f'../../.local/calendar-space-v1/qt{scale}-design/'+sample['capture']
        data[f"{scale}-{sample['theme']}-{sample['case']}-{sample['version']}"]=item

html='''<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>달력 공간 개선 · 제품 미적용 UI 시안</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#171b23;color:#f1f3f8;font:15px "Malgun Gothic",sans-serif}
body.light{background:#f3f5f9;color:#202735}main{max-width:1740px;margin:auto;padding:32px 24px}
header small{color:#8cb2fc}h1{font-size:28px;margin:10px 0}p{line-height:1.7;color:#a9b3c5}.light p{color:#5c687c}
.controls{display:flex;gap:16px;flex-wrap:wrap;margin:24px 0;padding:16px;background:#222733;border-radius:10px}.light .controls{background:#e8ecf3}
label{display:grid;gap:7px;font-size:13px}select{font:inherit;padding:9px;background:#303846;color:#f1f3f8;border:1px solid #536077;border-radius:6px}.light select{background:white;color:#202735}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:18px}.panel{min-width:0;border:1px solid #3d4759;border-radius:10px;overflow:hidden}.light .panel{border-color:#d6dde8}
.head{padding:16px;min-height:112px;background:#222733}.light .head{background:white}.head h2{font-size:17px;margin:0 0 10px}.info{font-size:13px;line-height:1.7;color:#a9b3c5}.light .info{color:#5c687c}
img{width:100%;height:auto;display:block}a{color:#91b6ff}.light a{color:#366ac5}.tag{display:inline-block;padding:3px 7px;border-radius:4px;background:#253750;color:#a8c5ff;font-size:12px}
aside{margin-top:22px;border-left:3px solid #699bf7;padding:1px 18px}ul{line-height:1.9;padding-left:22px}.note{font-size:13px}
@media(max-width:1050px){.compare{grid-template-columns:1fr}main{padding:20px 14px}}
</style>
<main><header><small>업무돌이 · 달력 공간 개선 / UI 시안 전용</small><h1>비율은 그대로, 고정 영역은 간결하게</h1>
<p>낮은 창에서 제목·안내·여백의 중복을 줄이는 안입니다. 목록 행 46px, 본문 14px, 넓은 배치의 초기 60:40과 하단 수정·삭제를 유지합니다.</p></header>
<div class="controls">
<label>비교 화면<select id="case"><option value="short">낮은 창 · 1500 × 480</option><option value="compact">작은 창 · 640 × 480</option><option value="wide">충분한 높이 · 1500 × 950</option><option value="minimum">극단적 낮은 창 · 1500 × 300 요청</option><option value="empty">일정 없는 날짜 · 1500 × 480</option><option value="single">일정 1건 · 1500 × 480</option></select></label>
<label>테마<select id="theme"><option value="dark">차콜 다크</option><option value="light">라이트</option></select></label>
<label>Qt 배율<select id="scale"><option value="100">100%</option><option value="200">200%</option></select></label>
</div>
<div class="compare"><section class="panel"><div class="head"><h2>현재 배치</h2><div id="before-info" class="info"></div></div><a id="before-link" target="_blank" rel="noopener"><img id="before" alt="현재 달력 배치 · 합성 자료"></a></section>
<section class="panel"><div class="head"><h2>제안 배치 <span class="tag">제품 미적용</span></h2><div id="after-info" class="info"></div></div><a id="after-link" target="_blank" rel="noopener"><img id="after" alt="달력 공간 개선 시안 · 합성 자료"></a></section></div>
<aside><h3>이번 시안에서 달라지는 것</h3><ul>
<li>높이가 620 논리 px 미만일 때만 제목·날짜 이동·보기·등록을 한 줄로 배치합니다.</li>
<li>선택 날짜와 완료 건수를 목록 제목 한 줄로 묶고 전체 설명은 툴팁으로 유지합니다.</li>
<li>상세 구역 이름을 하단 수정·삭제 옆으로 모으고, 버튼은 본문 밖에 고정합니다.</li>
<li>반복되는 하단 안내를 한 줄과 ‘안내’ 버튼으로 모읍니다. 안내 전문과 오류 사유를 다시 읽을 수 있습니다.</li>
<li>넓은 화면에서는 기존 배치를 사용합니다. 좁은 창의 목록/상세 좌우 배치도 유지합니다.</li></ul></aside>
<p class="note">그림을 누르면 원본 크기로 볼 수 있습니다. 위 비교는 같은 글꼴을 등록한 Qt offscreen 위젯 캡처이며, 물리 모니터에서 넓은 200% 창이 모두 보였다는 뜻이 아닙니다. 기존 검사 결과를 변경하지 않습니다.<br>
극단적으로 낮은 창은 여전히 60:40 공간 제약이 남습니다. UI 시안은 SQLite·네트워크를 차단하며 실제 등록·완료·삭제 저장을 연결하지 않았습니다. 정식 적용은 사용자 승인 후 별도 진행합니다.</p>
</main><script>
const data=__DATA__;
const labels={pass:'60:40 범위 유지',space_constraint:'공간 제약 남음',not_applicable:'좁은 좌우 배치 · 세로 비율 적용 대상 아님',fail:'기준 미충족',not_run:'미실행'};
function update(){const scale=document.getElementById('scale').value,theme=document.getElementById('theme').value,c=document.getElementById('case').value;document.body.className=theme;
for(const side of ['before','after']){const row=data[`${scale}-${theme}-${c}-${side}`],m=row.metrics,f=row.findings[1];
document.getElementById(side).src=row.image;document.getElementById(side+'-link').href=row.image;
document.getElementById(side+'-info').textContent=`실제 논리 크기 ${m.page_size.join(' × ')} · 완전히 보이는 행 ${m.complete_visible_rows}개 / 분할 ${m.split_sizes.join(' : ')} · ${labels[f.status]}`;}}
for(const id of ['case','theme','scale'])document.getElementById(id).addEventListener('change',update);update();
</script></html>'''
(HERE/'index.html').write_text(html.replace('__DATA__',json.dumps(data,ensure_ascii=False)),encoding='utf-8')
print('Local before/after gallery generated. No product files touched.')
