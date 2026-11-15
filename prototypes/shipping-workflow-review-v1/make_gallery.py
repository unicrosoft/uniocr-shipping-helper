"""Create a local, self-contained capture selector. No network resources."""
from pathlib import Path
import json

root=Path(__file__).resolve().parent
data=[]
for scale in ('1','2'):
    report=json.loads((root/'captures'/('scale-'+scale)/'result.json').read_text(encoding='utf8'))
    if not report['passed']:raise ValueError('Only verified captures can be shown')
    for screen in report['screens']:
        data.append({'scale':scale,**screen,'path':'captures/scale-'+scale+'/'+screen['file']})
template=r'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>출고도우미 일력 업무 화면 시안</title>
<style>
body{margin:0;background:#171b23;color:#f1f3f8;font:15px "Malgun Gothic",sans-serif}header{padding:20px 24px;background:#222733;position:sticky;top:0;z-index:1}h1{font-size:23px;margin:0 0 10px}p{color:#bac6db;line-height:1.7;margin:6px 0}select,a{background:#303846;color:#f1f3f8;border:1px solid #4b5971;padding:9px;border-radius:5px;margin:6px 12px 6px 0}a{display:inline-block;text-decoration:none}img{display:block;max-width:100%;height:auto;margin:auto}main{padding:16px 24px}#meta{padding:8px 0;color:#adbcce}#explain{max-width:1100px}#full{padding:0;border:0;color:#91b7ff}
</style>
<header><h1>출고도우미 일력 · 상세 · 업무 처리</h1><p>합성 자료만 사용한 승인 전 시안입니다. 제품·업무 DB·설정·기존 EXE는 변경하지 않았습니다.</p>
<select id="scale"><option value="1">1920×1080 / Qt 100%</option><option value="2">1920×1080 / Qt 200%</option></select>
<select id="theme"><option value="dark">차콜 다크</option><option value="light">라이트</option></select><select id="scene"></select>
<a href="DESIGN.md">조회 범위와 설계 문서</a></header>
<main><p id="explain">100%에서는 목록 / 상세 / 업무의 3열입니다. 200%에서는 목록을 유지하며 출고 상세와 업무 처리를 전환합니다. 좁은 창은 출고 선택 상자를 사용합니다. 증빙 노란색과 전체 업무 완료 회색은 서로 다른 상태입니다.</p><div id="meta"></div><a id="full" target="_blank">원본 크기로 보기</a><img id="image" alt="Windows Qt 시제품 화면"></main>
<script>
const screens=DATA;
const titles={'normal':'기본 · 특이사항 우선','proof':'긴급 + 증빙 경고 + 배차 경고','visit':'방문출고 · 배차 해당 없음','unknown':'일정 미확정 · 별도 조회','long':'긴 특이사항 · 원문 보존','legacy':'기존 9개 업무 유지','dispatch-scope':'배차 준비 · 기본 일정과 분리','all-scope':'전체 출고 · 미래 출고도 조회','next-day':'다음 날짜 · 익일 하차 조회','pallet-request':'파레트 전표 · 요청문 검토 사례','narrow-detail':'640×480 · 상세','narrow-work':'640×480 · 업무 처리'};
const scale=document.querySelector('#scale'),theme=document.querySelector('#theme'),scene=document.querySelector('#scene');
function key(x){return x.file.replace(/^(dark|light)-/,'').replace(/\.png$/,'')}
function title(k){let end=k.endsWith('-detail')?' / 상세 화면':k.endsWith('-work')?' / 업무 화면':'';let base=k.replace(/-(detail|work)$/,'');return titles[k]||((titles[base]||k)+end)}
function rebuild(){const old=scene.value;scene.innerHTML='';screens.filter(x=>x.scale===scale.value&&x.file.startsWith(theme.value+'-')).forEach(x=>{let o=document.createElement('option');o.value=key(x);o.textContent=title(o.value);scene.add(o)});if([...scene.options].some(x=>x.value===old))scene.value=old;render()}
function render(){const s=screens.find(x=>x.scale===scale.value&&x.file===theme.value+'-'+scene.value+'.png');if(!s)return;document.querySelector('#image').src=s.path;document.querySelector('#full').href=s.path;document.querySelector('#meta').textContent=(s.logical_size?'논리 '+s.logical_size.join('×')+' · 실제 이미지 '+s.pixel_size.join('×')+' · ':'')+'Windows Qt 시제품 렌더 캡처 / 저장·복사 미연결';}
scale.onchange=rebuild;theme.onchange=rebuild;scene.onchange=render;rebuild();
</script></html>'''
(root/'시안 보기.html').write_text(template.replace('DATA',json.dumps(data,ensure_ascii=False)),encoding='utf8')
print('Gallery:',len(data),'verified captures')
