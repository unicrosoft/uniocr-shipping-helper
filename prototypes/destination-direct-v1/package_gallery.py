import base64,json
from io import BytesIO
from pathlib import Path
from PIL import Image

root=Path(__file__).resolve().parents[2]
meta=json.loads((root/'.local/destination-native-latest.json').read_text(encoding='utf-8'))
assert all(r['passed'] and r['exit_code']==0 and not r['windows_fatal_diagnostic'] for r in meta['runs'])
paths={r['scale']:Path(r['path']) for r in meta['runs']}
specs=[
 ('원본 표시 · 하차지 미확정 / 다크100%','1','dark-empty.png','선택 전에는 적용할 수 없습니다. 적용 대상은 현재 검수의 품목 두 행이며 다른 출고에는 전파하지 않습니다.'),
 ('단어 선택 · OCR 원문과 후보 / 다크100%','1','dark-selected.png','기존 PageView에서 단어를 선택한 상태입니다. 인식 문구·페이지·위치를 보여주며 하차지 입력은 아직 바꾸지 않습니다.'),
 ('사용자 보정 · 원문과 수정 후보 / 라이트100%','1','light-corrected.png','이미지의 글자와 OCR 인식이 다를 때 후보만 고칩니다. 선택 OCR 문구와 단어 좌표는 유지합니다.'),
 ('현재 묶음에 적용 · 최종 미저장 / 라이트100%','1','light-applied.png','현재 두 품목의 공통 하차지 입력에만 반영했습니다. 초록 테두리는 적용 근거이며 원문 선택이나 DB 저장과 별개입니다.'),
 ('기존 하차지 교체 확인','1','overwrite-confirm.png','기존 값과 적용 후보를 비교합니다. 기본 선택은 기존 값 유지이며 교체 확인 전에는 입력을 바꾸지 않습니다.'),
 ('여러 페이지 · 여러 줄 선택 / 라이트100%','1','light-multiline.png','두 번째 페이지의 연속 문구를 드래그했습니다. 줄바꿈과 위치를 유지하며 후보 편집 전에는 임의로 주소를 완성하지 않습니다.'),
 ('페이지 이미지 표시 실패','1','unavailable-image.png','새 페이지를 표시하지 못하면 이전 후보와 입력을 보존하고 적용을 보류합니다. 실제 원본 파일을 손상시킨 검사가 아닌 합성 오류 예시입니다.'),
 ('고배율 적용 상태 / 다크200%','2','dark-applied.png','실제 Qt 배율2의 독립 시안입니다. 하단 적용 버튼은 고정되며 긴 원문과 오른쪽 비교 영역은 각각 스크롤합니다.'),
 ('작은 창 · 긴 미저장 후보 / 640×480','1','dark-small-long.png','긴 후보를 잘라 저장하지 않고 원문·입력을 따로 스크롤합니다. 선택 취소·닫기 시 미저장 입력 보호를 검토했습니다.'),
 ('품목별 후보가 다른 경우의 확인','1','group-conflict-confirm.png','서로 다른 원문 후보와 대상 품목을 표시합니다. 이는 묶음의 배차 접수나 서로 다른 확정 하차지의 강제 병합을 승인하는 동작이 아닙니다.'),
]
scenes=[]
for label,scale,name,caption in specs:
    image=Image.open(paths[scale]/name).convert('RGB')
    if image.width>1320:image.thumbnail((1320,1320),Image.Resampling.LANCZOS)
    image=image.quantize(colors=104);data=BytesIO();image.save(data,format='PNG',optimize=True)
    scenes.append({'label':label,'caption':caption,'image':'data:image/png;base64,'+base64.b64encode(data.getvalue()).decode('ascii')})
html=(Path(__file__).parent/'gallery-template.html').read_text(encoding='utf-8').replace('__DESTINATION_SCENES__',json.dumps(scenes,ensure_ascii=False))
assert len(html.encode('utf-8'))<1_000_000
target=root/'.local/previews/destination-direct-review.html'
target.parent.mkdir(parents=True,exist_ok=True)
target.write_text(html,encoding='utf-8');print(json.dumps({'path':str(target),'bytes':target.stat().st_size,'scenes':len(scenes)}))
