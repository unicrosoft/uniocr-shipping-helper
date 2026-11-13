"""Make a local screenshot gallery and verify the untouched product boundary."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent;root=here.parents[1]
reports={scale:json.loads((here/f'captures/delivery-scale-{scale}/result.json').read_text(encoding='utf8')) for scale in (1,2)}
assert all(report['passed'] and len(report['screens'])==24 for report in reports.values())
baseline=json.loads((root/'.local/journal-ui-016-baseline.json').read_text(encoding='utf8'))
checked=[]
for name,expected in baseline.items():
    if not (name.startswith(('src/','libraries/')) or name.startswith('releases/Workdori-0.2.16-startup-fix/')):continue
    path=root/name
    with path.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
    assert actual==expected,'Product boundary changed: '+name
    checked.append(name)
result={'passed':True,'product_files_hash_matched':len(checked),'database_opened':False,
        'product_imported':False,'product_exe_rebuilt':False,'screenshots':48,
        'source_review_version':'0.2.16','release_version':'3.47 preserved','qt_scales':[1,2],
        'checks_per_scale':{str(k):len(v['checks']) for k,v in reports.items()},
        'unverified':['Windows display settings changes','physical mixed-DPI','IME','persistent save or restore','other PCs']}
(here/'boundary-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
titles={'normal':'기본 기록','many':'기록 32개','empty':'기록 없는 날짜','long':'긴 본문',
        'dirty':'미저장 수정','failure':'저장 실패 · 입력 유지','todos':'할 일 · 빠른 등록','todo-edit':'할 일 · 행 안에서 수정',
        'narrow-dirty':'640px · 미저장 수정','narrow-empty':'640px · 빈 날짜',
        'narrow-failure':'640px · 저장 실패','narrow-todos':'640px · 할 일'}
cards=[]
for scale,report in reports.items():
    for image in report['screens']:
        filename=image['file'];theme=image['theme'];name=filename.removeprefix(theme+'-').removesuffix('.png')
        location=f'captures/delivery-scale-{scale}/{filename}'
        size=' × '.join(map(str,image['logical_size']));pixels=' × '.join(map(str,image['pixel_size']))
        cards.append(f'<article data-theme="{theme}" data-scale="{scale}"><h2>{titles[name]}</h2><p>{size} 논리 px · {pixels} 이미지 px</p><a href="{location}" target="_blank"><img loading="lazy" src="{location}" alt="{titles[name]} {theme} {scale}배"></a></article>')
html='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>업무일지 UI 시안 · 0.2.16</title><style>
body{font-family:"Malgun Gothic",sans-serif;background:#171B23;color:#F1F3F8;margin:0;padding:28px;line-height:1.6}
header{max-width:1200px;margin:auto}h1{font-size:26px;margin:0}h2{font-size:17px;margin:0}p{color:#A9B3C5;margin:5px 0 14px}nav{display:flex;gap:12px;flex-wrap:wrap;padding:16px 0;position:sticky;top:0;background:#171B23;z-index:1}
select{font:inherit;background:#303846;color:#F1F3F8;border:1px solid #3D4759;padding:7px 12px;border-radius:6px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:22px;max-width:1500px;margin:auto}article{padding:16px;background:#222733;border-radius:10px}img{width:100%;height:auto;display:block;border-radius:5px}article[hidden]{display:none}a{color:#699BF7}small{color:#A9B3C5}
</style><header><h1>업무일지 · 균형형 UI 개선 시안</h1><p>제품에 연결하지 않은 PySide6 시제품의 실제 렌더링입니다. 합성 자료만 사용하며 DB·EXE·설정을 변경하지 않습니다.</p>
<nav><label>테마 <select id="theme"><option value="dark">차콜 다크</option><option value="light">라이트</option></select></label><label>배율 <select id="scale"><option value="1">Qt 100%</option><option value="2">Qt 200%</option></select></label></nav>
<p>왼쪽 기록 · 오른쪽 본문 · 하단 고정 저장/삭제. 640px에서도 좌우 구성을 유지합니다. 첫 줄은 목록 미리보기이며 별도의 제목 항목을 추가하지 않습니다.<br>200%는 현재 화면 작업 영역에 맞춰 일반 창을 928×480 논리 px로 캡처했습니다. Windows 설정 자체를 변경하거나 물리 혼합 DPI를 검사한 결과는 아닙니다.</p></header><main>'''+''.join(cards)+'''</main><script>
function update(){document.querySelectorAll('article').forEach(x=>x.hidden=x.dataset.theme!==document.querySelector('#theme').value||x.dataset.scale!==document.querySelector('#scale').value)}
document.querySelectorAll('select').forEach(x=>x.addEventListener('change',update));update();</script></html>'''
(here/'index.html').write_text(html,encoding='utf8')
print(json.dumps(result,ensure_ascii=False))
