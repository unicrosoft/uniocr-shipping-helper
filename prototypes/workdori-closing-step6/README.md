# 6단계 — 마감·정산 UI 단독 검토

N11 운송비·AJ 파레트 2영역을 공통 디자인으로 분리한 **읽기 전용 UI 시제품**이다. 실제 정산·마감·인쇄·DB를 연결하지 않는다.

## 화면 열기

`실행.cmd`를 연다. 저장소의 개발 Python·PySide6 환경이 필요하다. 합성 자료만 표시하며 DB·네트워크 접근을 차단한다. 배포용 EXE나 실제 업무 자료 실행기가 아니다.

- `전체 / 제이엘 / 고쏙`은 운송비 표시만 바꾼다. AJ 목록·합계에는 영향을 주지 않는다.
- `증빙 인쇄`는 현재 조회 결과의 대상·범위 확인창을 연다. 실제 인쇄 버튼은 기존대로 비활성이다. 회사 양식은 확정하지 않았다.
- 날짜를 바꾸면 아직 적용되지 않은 입력임을 안내하고 인쇄 범위 확인을 막는다. 원래 표시 기간으로 돌아오면 다시 열 수 있다. 조회 버튼은 기존 비활성 상태다.
- 행 클릭은 선택 내역만 확인하는 연결 검토 화면으로 이동한다. `‹ 마감 조회로 복귀`를 누르면 조건·선택·스크롤이 유지된다. 실제 출고 상세나 자동 상태 변경을 연결하지 않는다.

## 모듈 경계

`closing_ui/`는 공통 `uni_ui.design`만 사용한다. 호출자가 `ClosingPorts.snapshot()`으로 표시 스냅샷을 공급한다. `record_requested` 신호는 선택한 영역·원래 행 위치·표시값만 전달하며 실제 출고 ID를 추측하지 않는다. `PrintSnapshot`은 확인창을 열 때의 조회 자료를 보존한다. 이 구조는 UI 호출 계약이며 DB 스키마가 아니다.

합계는 기존 시제품의 명확한 금액/단위 문자열 표시 계산을 재사용한다. 미확인 값은 `확인 필요`로 남기며 정산 완료·실제 파레트 이동을 판정하지 않는다.

## 단독 검사

저장소 루트에서:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c prototypes/workdori-closing-step6/pytest.ini prototypes/workdori-closing-step6/tests -q
```

이 모듈만 검사하며 제품·다른 업무/시제품 모듈·DB·네트워크·QtPrintSupport import/접근을 차단한다. 전체 통합 검사는 마지막 단계에 진행한다.

공통 자산은 Pretendard 1.3.9 / Lucide 1.75.0을 재사용한다. 공통 팩에 없는 기존 인쇄 아이콘은 승인된 v1.3 시제품에서 원본 그대로 복사했다. `closing_ui/assets/ORIGIN.json`은 원래 묶음의 출처 기록으로, 그 목록 중 `icons/printer.svg`와 `LICENSE-Lucide.txt`만 이 모듈에 포함한다. 라이선스 고지와 파일 해시를 검사했다. 새 다운로드나 공통 라이브러리 수정은 없다.

[범위·검사·화면·제한](../../docs/UI-DESIGN-STEP6-CLOSING.md).
