# 출고도우미 3.29 — 제이엘 요청문·배차 확정 기록

2026-11-08. [사용 안내](JL-3.29-GUIDE.txt) · [기능별 결과](TEST-FEATURE-SUMMARY-3.29.md) · [검증 근거](jl-3.29-verification.json).

## 구현한 흐름

신규 출고는 출고 회사를 직접 선택합니다. OCR 분리 출고는 행마다 회사를 각각 선택하고 전체를 원자적으로 접수합니다. 기존 건은 미지정을 유지하고 OCR로 회사를 확정하지 않습니다. 출고 회사와 제이엘·고쏙·미지정 배차 수단은 공통 정보로 독립 저장합니다.

진행 중인 일반 출고 상세에서 제이엘 요청문 작성창을 열고 원래 거래처·정확한 주소·품목·일정·특이사항·차량 정보를 재사용합니다. 상조용품 신내로 추천은 기존 공통 함수 그대로이며 원문 주소를 덮어쓰지 않습니다. 모든 품목이 명확한 숫자·박스 단위일 때만 합산하고 표현식·혼합 단위·미정은 직접 확인합니다. 파레트 종류·규격·수량과 박스 수는 별개입니다. 연락처·파레트 역할이 구조화되지 않거나 애매하면 추측하지 않고 직접 입력합니다.

별도 초안은 수정·저장·재열기가 가능하며 원문과 원래 일정·주소를 덮어쓰지 않습니다. 회사 본문 표시는 기본 꺼짐이며 직접 선택할 수 있습니다. 필수 입력·정확한 주소·유효한 날짜와 연도 확인·양수 수량·운임 형식·전화번호·본문 필수값 일치를 검사해 누락을 한 번에 알립니다. 본문 자유 문구는 편집하며 필수값은 입력칸을 고친 뒤 다시 생성합니다. 편집한 본문을 덮어쓰는 경우 확인합니다.

기존 보호 클립보드 작성기의 실제 성공 결과와 세대를 확인한 뒤 배차 접수 완료·완료 시각·제이엘 요청문 복사 처리 방식을 저장합니다. 실패·오래된 결과는 완료하지 않습니다. 복사는 됐지만 DB 저장이 실패하면 이를 구분해 안내합니다. 반복 복사는 동일 완료 이력을 만들지 않습니다. 복사는 실제 전송·기사 배정 확인이 아닙니다.

배차 접수 이후 기사·차량·전화번호·확정 운임이 모두 유효하면 배차 완료 정보를 별도로 저장합니다. 지급 조건·기사 메모·확정 시각은 선택이며 기록 시각은 별도입니다. 변경 전후 값을 보존하고 기존 운임·배송 완료와 혼동하지 않습니다. 확정 기사·차량·연락처·메모도 통합 검색에서 찾을 수 있습니다. 고쏙은 수동 접수, 방문출고는 배차 제외를 유지합니다. 기존 정보 복사는 별도로 남아 있으며 접수 완료를 하지 않습니다.

## 저장 구조·호환성

DB 형식은 3 → 4입니다. shipments에 shipping_company·dispatch_method를 추가하고 기존 행에는 빈 회사·unknown 수단만 추가합니다. jl_drafts는 구조화된 요청문·수정 번호·저장 시각과 참고 운임 정수 원을, jl_confirmations는 기사 배정 정보·확정 운임 정수 원·기록 시각을, jl_events는 변경·복사 근거와 이력을 저장합니다. 화면에서는 내부 키 대신 항목 이름으로 표시합니다.

전환 전에 이전 DB를 검증한 백업으로 보관합니다. 백업 실패 시 전환하지 않고 DDL 실패 시 전체를 되돌립니다. 1·2 형식도 기존 단계와 연결해 4로 전환합니다. 기존 원문·기존 열 값·품목·체크리스트 완료 시각·이력은 보존하고 회사는 임의 배정하지 않습니다. 백업·복원과 새 프로세스 재열기를 검사했습니다. 배포된 3.28 소스로 직접 만든 합성 OCR 보관 DB에서도 원문 이미지·분류 JSON·기존 출고·체크리스트·이력 값의 불변, 이전 소스의 새 DB 열기 차단과 전환 전 백업 열기를 확인했습니다. 첫 추가 비교 검사의 자료형 차이 오류를 바로잡은 뒤 같은 값 비교가 통과했습니다. **전환 후 DB는 이전 3.28 이하에서 열지 못하며, 이전 버전에는 전환 전 백업을 사용해야 합니다.** 실제 업무 DB는 개발 중 열거나 전환하지 않았습니다.

## 실제 검증

- 전체 자동 검사 **1520개 통과**, 실패·오류·건너뜀 0. 기존 44개 기능과 검사 함수·단언 수를 유지하고 신규 요청·확정 기능을 한 묶음으로 추가해 **45개 기능**으로 집계했습니다. 보고 도구 자체 검사 18개도 통과했습니다.
- 새 EXE **24개 검증 묶음**을 같은 Windows PC에서 100%·200%로 실행했습니다. 신규 제이엘 흐름은 배율마다 43조건과 별도 프로세스 재실행 8조건을 확인했습니다. 실제 마우스 클릭·보호 클립보드·반복 복사·기사 정보 수정·원문 불변·고쏙 수동 접수·방문 제외를 포함합니다.
- 제공 샘플 25장도 각 배율 944개 이상 조건을 통과했습니다. 기존 원본 파일 불변·원문 보존·임시 DB 제거를 확인했고 회사 선택은 합성 검증에서 명시적으로 지정했습니다. 기존 단독 OCR 444조건도 통과했습니다.
- 일반·방문 출고, 새 회사·방법, 날짜 판단, 상차일 정렬, 지역 권장 계산, 체크리스트, 삭제·휴지통·복원, OCR 검수, 검색·필터 및 수정창 Tab 검증을 유지했습니다. 두 새 선택 항목의 Tab 경로도 추가했습니다.
- 중간 실행에서는 기존 QA 드라이버가 새 회사 선택창에서 대기했고, 이후 짧은 수명의 복사 수신기 정리 뒤 필터 메뉴 검사에서 Qt 종료를 재현했습니다. 수신기를 부모 창 수명 동안 재사용하도록 수정한 뒤 해당 연속 검사 65개와 위 최종 전체 검사가 통과했습니다. 이후 전체 실행에서 남은 회사 미선택 QA 한 건과 체크리스트 가시성 세 건도 수정해 관련 151개 검사를 통과했고 최종 전체 실행을 반복했습니다. 초기 중단·실패를 통과로 집계하지 않았습니다.
- 좁은 요청문 창은 세로 배치로 바꾸고 입력 가로 잘림을 검사했습니다. 상세는 회사·상태·버튼을 한 줄로 줄여 가로 스크롤과 기존 체크리스트 가시성을 함께 유지했고 전체 요약은 툴팁에도 보존합니다. 실제 창 캡처와 640/760/1100 크기의 버튼·입력 접근성을 확인했습니다.

## 보존 확인

기존 3.28 및 이전 EXE·ZIP **147개**, 단독 UniOCR RC3, 사용자 설정·자동 실행 값의 지문이 작업 전과 동일합니다. OCR 엔진·모델·원문 복사·숫자 보정·날짜 분류·원본 보관 모듈은 변경하지 않았습니다. app.py는 신규 검증 진입점 외의 코드가 구문 대조로 동일합니다. 3.28 상차일 정렬과 배차 계산·규칙도 지문/구문 대조했습니다. 기존 ‘배차 완료’ 접수 표기만 ‘배차 접수 완료’로 구분했습니다.

새 필수 회사 선택에 맞춰 기존 합성 테스트는 명시적인 회사 선택 입력을 추가했습니다. 정상 프로그램에는 합성 회사 기본값을 넣지 않았습니다. 이전 테스트 함수와 단언 수는 줄이지 않았습니다. 기존 배포·과거 기록은 보존합니다. 배포 ZIP에는 실제 DB·샘플·로그·개발 환경을 넣지 않았고 새 의존성·모델·외부 API는 없습니다.

## 미검증·범위 밖

실제 업무 DB와 실배차 실사용, 다른 PC·물리 혼합 DPI·Windows 배율 직접 전환, 실제 재부팅·전원/디스크 장애는 미검증입니다. 배율은 QT_SCALE_FACTOR와 devicePixelRatio를 확인한 검사입니다. 클립보드 실패는 통제된 실패 주입으로 검사했으며 실제 OS 잠금 장애를 발생시켰다고 주장하지 않습니다. 실제 전송·고쏙 연동·월간 운송비/파레트 마감·운임 추천은 구현 범위 밖입니다. 과거 3.26 Tab 단발 실패 직접 원인 미확정 기록은 유지합니다.

변경 소스: README.txt, app.py, assets\ShippingHelper.version, calendar_verification.py, classification_verification.py, daily_verification.py, date_basis_verification.py, date_verification.py, destination_dictionary_verification.py, destination_verification.py, dictionary_verification.py, dispatch_verification.py, editor_focus_verification.py, editor_verification.py, filter_verification.py, focus_verification.py, information_verification.py, menu_verification.py, product_version.py, readability_verification.py, regional_calendar.py, regional_verification.py, request_batch.py, request_review.py, request_verification.py, review_layout_verification.py, review_status.py, row_verification.py, sample_verification.py, shipment_editor_layout.py, shipping_app.py, shipping_preview_verification.py, shipping_priority.py, shipping_store.py, shipping_ui.py, shipping_verification.py, shipping_widgets.py, sorting_verification.py, tests\test_checklist_click.py, tests\test_classification_review.py, tests\test_compact_shipping.py, tests\test_daily_intake.py, tests\test_date_reread.py, tests\test_destination_dictionary.py, tests\test_destination_suggestions.py, tests\test_dictionary_ui.py, tests\test_dispatch_calendar.py, tests\test_dispatch_calendar_ui.py, tests\test_dispatch_plan.py, tests\test_dispatch_ui.py, tests\test_editor_focus.py, tests\test_information_ui.py, tests\test_preparation_filter.py, tests\test_recognition_lifecycle.py, tests\test_regional_workflow.py, tests\test_request_dates.py, tests\test_request_dictionary.py, tests\test_request_review.py, tests\test_request_split.py, tests\test_request_storage.py, tests\test_row_focus.py, tests\test_sample_forms.py, tests\test_shipping_preview.py, tests\test_shipping_priority.py, tests\test_shipping_readability.py, tests\test_shipping_redesign.py, tests\test_shipping_sort_ui.py, tests\test_shipping_store.py, tests\test_shipping_trash.py, tests\test_shipping_ui.py, tests\test_visit_shipping.py, tests\test_visual_refresh.py, tests\test_workflow_focus.py, visit_verification.py.

추가 소스: jl_dispatch.py, jl_storage.py, jl_ui.py, jl_verification.py, qa_company.py, tests\test_jl_dispatch.py, tests\test_jl_ui.py.

EXE SHA256: `9f468fe69dee3daff4163b17507e2e8c028086d54395de055f745ec1bea51633`.
