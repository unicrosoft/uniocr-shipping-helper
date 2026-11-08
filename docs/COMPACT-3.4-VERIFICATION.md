# 출고도우미 3.4 UI/UX 정리·검증

3.3의 일력·상세·독립 스크롤·통합 검색·접기 섹션·휴지통은 이미 구현되어 있었습니다. 큰 통계 카드와 높은 날짜 영역, 분산된 도구 버튼, 체크/상태 드롭다운 중복 노출을 필요한 UI 컴포넌트에서 정리했습니다. Python/PySide6를 재사용하며 별도 프레임워크·의존성은 추가하지 않았습니다.

## 구현

- 날짜를 한 줄로 줄이고 세 통계 카드를 항상 작은 요약으로 표시합니다. 요청서·수동 등록을 유지하고 새로고침/분류 사전/휴지통/저장 위치/백업/복원은 도구 메뉴로 모았습니다. 선택 출고의 수정·검토·원본은 상세 위에 있습니다.
- 최초 일력 비율은 약 40:60이며 작은 창에서는 기존 최소 읽기 폭을 적용합니다. 실제 Qt 구분선 드래그와 검색 왕복 후 조절한 크기 유지, 좌우 독립 스크롤을 검사했습니다. 비율의 영구 저장은 추가하지 않았습니다.
- 일력 카드는 거래처·도착 요청·상태/긴급·중요 미완료 업무 1~2개로 줄였습니다. 상차/접수/배차 등의 부가 정보는 도구 설명과 상세에 유지합니다. 업무 순서와 기존 배차 우선 안내 규칙은 그대로입니다. 목록은 여전히 행별 QWidget을 만들지 않는 delegate입니다.
- 업무는 실제 체크박스와 항목별 ‘⋯’ 메뉴로 조작합니다. 마우스/스페이스로 완료·미완료, 메뉴로 해당 없음을 선택합니다. 완료 시각은 도구 설명/메뉴에서 확인하며 현재 상태를 다시 선택해 저장하지 않습니다. 변경 즉시 기존 저장 경로를 사용하고 실패하면 저장값과 화면을 복원합니다.
- 상세는 체크리스트를 우선하며 상하차/품목·배차/운송·특이사항/메모·이력·접수는 기존 접기 섹션에서 확인합니다. 여백·버튼·중립색·제목 위계를 정리했습니다.

## 보존

기본 DB 스키마·휴지통 저장 영역·파일 경로·체크리스트 3상태와 완료 시각·날짜 집계·원문/분류·배차 규칙은 변경하지 않았습니다. 해당 저장/분류/엔진/숫자 보정/기본 원문 복사 모듈의 3.3 지문이 동일합니다. 실제 업무 DB나 회사 원본을 열지 않았습니다. 기존 설정·자동 시작 등록과 이전 배포 산출물 **64개**의 지문도 동일합니다. 기존 3.3은 별도 보존합니다.

UI 표시/상태 선택 수단을 바꾼 기존 검사만 새 메뉴/체크박스 방식으로 갱신하고 저장값·날짜·원문 검증은 유지했습니다. 새 상태 메뉴의 초기 검사는 비동기 메뉴 선택 전에 결과를 읽어 실패했습니다. 실제 메뉴 선택 완료를 확인하는 검사 절차로 수정했습니다. 초기 카드 기대도 기존 배차 준비 우선 안내를 반영하도록 정리했으며 제품 규칙을 검사에 맞춰 바꾸지 않았습니다.

## 실제 검증

| 구분 | 결과 |
|---|---|
| 전체 자동 검사 | **849 통과**, 오류·실패·건너뜀 0 (신규 10개) |
| 마지막 오류 화면 접근성 보완 후 재확인 | **13 통과**, 전체 검사에 포함된 항목과 중복이므로 합산하지 않음 |
| 최종 EXE 업무/분류·휴지통, Qt 배율 1/2 각각 | **39 + 별도 재실행 5** |
| 최종 EXE 일력, 배율 1/2 각각 | **29 + 7** |
| 최종 EXE 요청서·검수, 배율 1/2 각각 | **27 + 13** |
| 최종 EXE 분류 사전, 배율 1/2 각각 | **25 + 7** |
| 최종 EXE 출고/OCR/복사 통합 | 1배율 **83**, 2배율 **83** |

합성 문서·분리 DB/설정으로 날짜 이동, 요청서 자동 접수/사후 검토, 수동 등록/수정, 독립 체크 저장, 완료 시각, 해당 없음, 메뉴, 검색/상태 필터, 긴급/취소/완료, 우클릭 이동/취소, 휴지통 복원, 별도 프로세스 재실행을 확인했습니다. 신규 검사는 좁은 창·첫 체크 항목·40:60/드래그·검색/날짜 이동 후 비율 유지·독립 스크롤·긴 업무·표시 중 데이터 불변·저장 실패·중복 상태 저장 방지를 포함합니다. 전체 실행 후의 마지막 오류 화면 보완은 DB를 열지 못할 때도 저장 위치 확인 경로를 유지한 UI 변경이며 해당 경로와 새 UI·버전·부가 정보 보존을 13개 검사로 재확인했습니다. 실제 문서의 정확도를 새로 측정한 작업은 아닙니다.

이전 전체 실행 기록: [{"folder": "verification/tests-20261030-144755-302", "tests": 849, "errors": 0, "failures": 3, "skipped": 0, "failed_names": ["test_capture_image_exposes_standard_windows_bitmap_format", "test_visible_version_and_windows_resource_are_consistent", "test_narrow_card_keeps_preparation_line_and_viewing_dates_never_changes_record"]}]

최종 통과와 초기 실패를 구분해 보존합니다. 기존 네이티브/클립보드의 간헐적 실패 원인까지 해결했다고 주장하지 않습니다.

## 미검증

사용자가 실제로 5초 안에 이해하는지는 측정하지 않았습니다. 다른 PC·물리적 혼합 DPI·실제 재부팅·한국어 IME·Explorer OLE·대용량·디스크/전원 차단·전체 OCR 문자 정확도는 미검증입니다. Qt 배율 1/2 검사는 물리적 혼합 DPI 검증과 구분합니다. 기존 UniOCR EXE 443항목 전체 묶음은 재실행하지 않았습니다. 3.3에서 기록한 네이티브/클립보드 간헐적 문제의 근본 원인은 이번 범위에서 해결하지 않았습니다.

변경 파일: README.txt, assets\ShippingHelper.version, classification_verification.py, dictionary_verification.py, product_version.py, shipping_app.py, shipping_style.py, shipping_summary.py, shipping_ui.py, shipping_verification.py, shipping_widgets.py, tests\test_classification_review.py, tests\test_daily_intake.py, tests\test_dictionary_ui.py, tests\test_dispatch_calendar_ui.py, tests\test_shipping_redesign.py, tests\test_shipping_ui.py, tests\test_workflow_focus.py. 신규: menu_verification.py, tests\test_compact_shipping.py. 안내·개발 절차·일지·빌드의 안내 파일 복사를 갱신했습니다.

Windows ProductVersion **3.4**, FileVersion **3.4.0.0**, 서명 없는 개발 프로토타입입니다.
EXE SHA256: `9747bded1f6422c37b06d6a2335fb886ffd5bf5ebcc8e96cbd70a5ef092e3f73`

[사용 안내](COMPACT-3.4-GUIDE.txt) · [일력 화면](compact-3.4-previews/workflow-daily.png) · [좁은 창](compact-3.4-previews/narrow.png) · [검수](compact-3.4-previews/column-review.png)
