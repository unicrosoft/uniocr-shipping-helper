# 9단계 — N22·N23 OCR UI 단독 검토

승인된 **UI 시제품**의 내부 구조를 보존해 분리했다. 실제 UniOCR/출고도우미 OCR 기능을 대신하는 실행기가 아니다.

## 실행

개발 환경에서 `실행.cmd`를 더블클릭한다. 저장소 `.venv`와 현재 공통 UI 라이브러리 소스를 사용한다. Python 없는 PC용 EXE가 아니다.

- 기준: 1920×1080 / Windows 100% / 고가시성 라이트.
- N22: 합성 원본 표시와 읽기 전용 후보.
- N23: 같은 합성 원본과 기존 여섯 검수 입력.
- 원본/검수 5:4, 내부 여백·간격·필드 순서·날짜 판단 근거·버튼 순서를 보존했다.
- 검수 입력은 탭/상단 화면 선택기를 왕복해도 같은 입력창에 남는다. 원본 표시와 N22 후보는 바뀌지 않는다.
- **파일 열기·영역 재인식·원문 크게 보기·하차지 지정·출고 등록·원문 복사는 기존 시제품처럼 모두 비활성이다.**
- 원본 영역은 기존 합성 문구를 표시하는 QLabel이다. 실제 이미지·OCR 단어 위치·영역 선택기는 연결하지 않았다.
- 입력은 현재 창에서만 유지되고 새 실행에서 초기화된다. 저장·클립보드·실제 미저장 확인창·DB·이력은 연결하지 않았다. 기존 제품의 미저장 보호와 OCR 동작은 이번에 변경하지 않았다.

## 모듈

`ocr_preview_ui.OcrPreviewWorkspace(content)`는 호출자가 전달한 `PreviewContent`만 표시한다. `reader`는 읽기 전용, `review`는 UI 입력, `review_values()`는 현재 입력값의 복사본이다. OCR packet이나 저장 형식을 새로 정의한 것이 아니다. 사용자에게 내부 데이터 파일 편집을 요구하지 않는다.

공통 디자인은 `uni_ui.design`을 사용한다. 내부 배치는 보호 대상이므로 `pane.py`가 원래 14/12/22px 간격, 패널 18px 여백, 필드 28/10px 간격을 명시적으로 유지한다. 공통 8px 그리드를 이유로 승인 구조를 다시 배치하지 않았다.

Pretendard 1.3.9 / Lucide 1.75.0 및 기존 공통 라이선스를 재사용한다. 새 다운로드·모델·패키지·자산은 없다.

## 검사

저장소 루트 PowerShell:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
$env:PYTHONUTF8='1'
.venv/Scripts/python.exe -m pytest -c prototypes/workdori-ocr-step9/pytest.ini prototypes/workdori-ocr-step9/tests -q
```

최종 16개 통과. 기존 레이아웃 전체·필드/문구/버튼 계약·탭 입력 유지·Tab·긴 입력·빈 자료·비활성 동작·팔레트 불변·기준 크기를 검사했다. DB·네트워크·실제 OCR/모델/다른 업무 import는 차단한다. 실제 OCR 정확도·재인식·저장·복사 검증으로 해석하지 않는다.

결과와 미검증 범위: [9단계 보고서](../../docs/UI-DESIGN-STEP9-OCR.md).
