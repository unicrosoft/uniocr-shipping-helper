"""Embed only generated Qt screenshots; do not read original documents or user data."""
import base64
from io import BytesIO
import json
from pathlib import Path
from PIL import Image

root=Path(__file__).resolve().parents[2]
meta=json.loads((root/'.local/ogr-v2-native-latest.json').read_text(encoding='utf-8'))
assert all(r['passed'] and r['exit_code']==0 and not r['windows_fatal_diagnostic'] for r in meta['runs'])
cases={r['scale']:Path(r['path']) for r in meta['runs']}
specs=[
 ('기본 검수 · 다크 / Qt100%','1','dark-initial.png','요청서 QA-파레트 12판은 명시값입니다. 요청용 승인은 별도이며 실제 출고는 미확인입니다.'),
 ('수기 5박스 확정 · 라이트 / Qt100%','1','light-hand-confirmed.png','사용자가 판독과 동일 배차 포함을 확인한 예시입니다. 인쇄 864 + 수기 5 = 869박스이며 출처가 분리됩니다.'),
 ('요청문 검수 예시 · 다크 / Qt100%','1','dark-request.png','승인한 AJ 12p와 869box, 원문 전표처리 지시가 반영됩니다. 날짜 범위는 미확정이며 실제 복사·전송·접수는 연결하지 않았습니다.'),
 ('고배율 묶음·수량 · 다크 / Qt200%','2','dark-compact.png','하단 조작은 고정되어 있습니다. 원문 너비 맞춤 영역이 144 논리px로 제한되어 긴 원문은 스크롤해야 합니다.'),
 ('고배율 수기 검수 · 라이트 / Qt200%','2','light-hand-confirmed.png','Qt200%의 실제 독립 시안 화면입니다. 수기 값 수정은 확정 전까지 합계에 적용하지 않습니다.'),
 ('실제 수량 차이 · 합성 확인값 11판','1','actual-difference.png','요청서12 / 검수12 / 실제11판의 합성 예시입니다. 별도 확인값을 주입한 것이며 현재 제품에서 증빙을 읽어 확정한 결과가 아닙니다.'),
 ('작은 창 · 다크 / 640×480','1','dark-small.png','작은 창의 원문·검수 본문은 스크롤합니다. 핵심 확인 버튼은 하단에 남으며 입력은 같은 위젯에서 유지됩니다.'),
]
scenes=[]
for label,scale,name,caption in specs:
    image=Image.open(cases[scale]/name).convert('RGB')
    if image.width>1460:image.thumbnail((1460,1460),Image.Resampling.LANCZOS)
    image=image.quantize(colors=112)
    buffer=BytesIO();image.save(buffer,format='PNG',optimize=True)
    scenes.append(dict(label=label,caption=caption,image='data:image/png;base64,'+base64.b64encode(buffer.getvalue()).decode('ascii')))
template=(Path(__file__).parent/'gallery-template.html').read_text(encoding='utf-8')
target=root/'.local/previews/ocr-grouping-pallet-review.html'
target.parent.mkdir(parents=True,exist_ok=True)
html=template.replace('__OGR_CAPTURE_DATA__',json.dumps(scenes,ensure_ascii=False))
assert len(html.encode('utf-8'))<1_000_000
target.write_text(html,encoding='utf-8')
print(json.dumps({'path':str(target),'bytes':target.stat().st_size,'scenes':len(scenes)}))
