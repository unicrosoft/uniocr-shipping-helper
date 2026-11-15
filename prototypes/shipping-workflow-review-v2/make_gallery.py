"""Local before/after review gallery, with no external resources."""
import json
from pathlib import Path

root=Path(__file__).resolve().parent;shots=[];reports=[]
for scale in ('1','2'):
    report=json.loads((root/'captures'/('scale-'+scale)/'result.json').read_text(encoding='utf8'))
    if not report['passed']:raise ValueError('Only passing final captures can be presented')
    reports.append(report)
    for shot in report['screens']:shots.append(dict(scale=scale,**shot,path='captures/scale-'+scale+'/'+shot['file']))
html=r'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>출고도우미 3열 UI 세부 보완 전후 비교</title><style>
body{margin:0;background:#171b23;color:#f1f3f8;font:15px "Malgun Gothic",sans-serif}header{padding:20px 24px;background:#222733}h1{font-size:24px;margin:0 0 10px}p{line-height:1.7;color:#b8c4d7}select,a{background:#303846;border:1px solid #4c5b73;border-radius:5px;color:#f1f3f8;padding:9px;margin:6px 12px 6px 0}a{text-decoration:none;display:inline-block}main{padding:16px 24px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}.one{display:block}.one #before{display:none}img{width:100%;height:auto;display:block;border-radius:6px}figure{margin:0}figcaption{margin:6px 0 12px;color:#bcc6d6}figure a{display:block;padding:0;border:0;margin:0;background:none}#meta{color:#b8c4d7;margin-bottom:14px}table{border-collapse:collapse;margin:18px 0}td,th{padding:9px 18px;border:1px solid #4c5b73;text-align:left}small{color:#c1cde0}@media(max-width:850px){.pair{grid-template-columns:1fr}}
</style><header><h1>3열 UI 세부 보완 · 전후 비교</h1><p>비율과 정보 순서는 그대로입니다. 기존 시안 v1과 제품 파일은 보존했습니다. 합성 자료만 사용하며 실제 저장·배송 완료·복사는 연결하지 않았습니다.</p>
<select id="scale"><option value="1">100% / 1920×1080</option><option value="2">Qt 200% / 1920×1080</option></select>
<select id="theme"><option value="dark">다크</option><option value="light">라이트</option></select>
<select id="scene"></select><a href="README.md">변경 수치·검증·제한사항</a></header><main>
<div id="meta"></div><div id="frames" class="pair"><figure id="before"><figcaption>보완 전 · 보존한 v1 시제품</figcaption><a target="_blank"><img alt="보완 전"></a></figure><figure id="after"><figcaption id="caption">보완 후 · v2 시제품</figcaption><a target="_blank"><img alt="보완 후"></a></figure></div>
<table><tr><th>항목</th><th>전</th><th>후</th></tr><tr><td>오른쪽 업무명</td><td>14px</td><td>15px</td></tr><tr><td>오른쪽 안내</td><td>12px</td><td>13px</td></tr><tr><td>일반 폭 업무 행</td><td>34px</td><td>40px</td></tr><tr><td>주요 버튼 최소 높이</td><td>32px</td><td>38px</td></tr><tr><td>큰 거래처명</td><td>56px</td><td>56px 유지</td></tr></table>
<p>200%에서는 기존 상세/업무 화면 전환을 유지합니다. 좁은 창은 별도 스크롤로 조작에 접근합니다. 본문을 펼쳐도 오른쪽 업무 조작은 따라 움직이지 않습니다. 이미지 클릭으로 원본 크기를 확인할 수 있습니다.</p>
<small>Windows Qt 창 렌더 캡처입니다. Windows 표시 배율 설정 변경·제품 기능 연결·정식 EXE 검증을 의미하지 않습니다.</small>
<script>
const shots=DATA;const names={'compare':'같은 자료 · 전후 비교','short':'일반 출고 · 짧은 특이사항','urgent':'긴급 출고 · 여러 줄 특이사항','proof':'증빙 미해결 + 긴급 + 선택','completed':'완료된 출고','items':'세부 품목 펼침','auxiliary':'원본·메모·변경 이력 펼침','long-address':'긴 상차지·하차지','long':'매우 긴 특이사항','narrow-detail':'작은 창 · 상세','narrow-work':'작은 창 · 업무'};
const scale=document.querySelector('#scale'),theme=document.querySelector('#theme'),scene=document.querySelector('#scene');
function key(s){return s.file.replace(/^(dark|light)-/,'').replace(/\.png$/,'')}
function title(k){if(names[k])return names[k];let base=k.replace(/-(work|detail)$/,'');return (names[base]||base)+(k.endsWith('-work')?' / 업무 처리':' / 상세')}
function rebuild(){const old=scene.value;scene.innerHTML='';let first=document.createElement('option');first.value='compare';first.textContent=names.compare;scene.add(first);shots.filter(s=>s.scale===scale.value&&s.file.startsWith(theme.value+'-')&&!s.file.endsWith('-before.png')&&!s.file.endsWith('-after.png')).forEach(s=>{let o=document.createElement('option');o.value=key(s);o.textContent=title(o.value);scene.add(o)});if([...scene.options].some(o=>o.value===old))scene.value=old;render()}
function image(which,s){document.querySelector('#'+which+' img').src=s.path;document.querySelector('#'+which+' a').href=s.path;}
function render(){const prefix=theme.value+'-';const compare=scene.value==='compare';const find=k=>shots.find(s=>s.scale===scale.value&&s.file===prefix+k+'.png');const after=find(compare?'after':scene.value);if(!after)return;document.querySelector('#frames').className=compare?'pair':'one';image('after',after);if(compare)image('before',find('before'));document.querySelector('#caption').textContent=compare?'보완 후 · v2 시제품':title(scene.value);document.querySelector('#meta').textContent='논리 '+after.logical_size.join('×')+' · 물리 이미지 '+after.pixels.join('×')+' · 합성 자료 · 원본 크기 열기 가능';}
scale.onchange=rebuild;theme.onchange=rebuild;scene.onchange=render;rebuild();
</script></main></html>'''
(root/'전후 비교.html').write_text(html.replace('DATA',json.dumps(shots,ensure_ascii=False)),encoding='utf8')
print('Gallery:',len(shots),'verified before/after and scenario captures')
