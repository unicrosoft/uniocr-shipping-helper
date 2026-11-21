# 5단계 — AJ·KPP UI 단독 검토

N08 AJ 전표 목록, N09 AJ 등록·수정, N10 KPP 관리의 **UI 모듈**이다. 현재 실제 제품에는 독립 AJ·KPP 관리 저장 기능이 없으므로 새 DB나 업무 규칙을 만들지 않았다. 기존 시제품은 보존했다.

## 화면 열기

이 폴더의 `실행.cmd`를 연다. 저장소의 개발 Python·PySide6 환경이 필요하며 배포용 EXE가 아니다. 모든 값은 합성 자료다. 저장은 실행 중 메모리에만 남으며 창을 새로 실행하면 초기 자료로 돌아간다. DB와 네트워크 연결은 차단한다.

- AJ: 검색 → 행 선택 → 전표 수정 → 저장 → 기존 AJ 확인창 → 선택 전표 목록·상세 갱신.
- 등록·수정 중 탭 전환·취소·창 닫기는 기존 미저장 확인을 거친다. `계속 편집`·×·Esc는 입력을 보존한다. `저장하고 이동`도 AJ 저장 확인을 추가로 거친다.
- `검수 시연`은 해당 전표의 문서 검수 상태만 바꾼다. 실제 출고·수량·전표 마감·KPP 잔량은 바꾸지 않는다.
- KPP 왼쪽 합계와 오른쪽 4개 탭은 기존 고정 합성 값이다. 날짜 UI는 재사용하지만 실제 기간 조회·잔량 계산 정책은 연결하지 않았다.

## 모듈 경계

`pallet_ui/`는 공통 `uni_ui.design`만 의존한다. `PalletPorts`로 조회 스냅샷·폼 초기값·상세와 명시적 저장/검수 요청을 받는다. `memory_demo.py`와 `fixtures.py`는 별도의 합성 시연 어댑터다. 포트의 행 번호는 내부 연결에만 쓰며 GUI에서 사용자가 작성하지 않는다. 실제 제품의 스키마나 저장 정책으로 간주하지 않는다.

## 단독 검사

저장소 루트의 개발 환경에서:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c prototypes/workdori-pallet-step5/pytest.ini prototypes/workdori-pallet-step5/tests -q
```

이 검사만 실행한다. 제품·OCR·다른 모듈·DB·네트워크 import/접근을 차단하며 전체 통합 검사는 마지막 단계에 별도로 수행한다.

[상세 결과·전후 화면·미검증 범위](../../docs/UI-DESIGN-STEP5-PALLETS.md).
