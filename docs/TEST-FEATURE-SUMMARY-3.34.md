# 기능별 테스트 집계

현재 검증 목록을 기능별로 묶으면 **47건**입니다. 기록된 검사 조건에서 통과 45건, 실패 0건, 일부/전체 미검증 2건입니다.

같은 기능은 단위 검사·통합 검사·EXE 검사에 반복 등장해도 1건으로 집계합니다. 매개변수, 창 크기, 배율, 재실행, 실패 조건은 그 기능의 세부 시나리오입니다. 기존 검사 코드와 결과는 삭제하지 않았습니다.

기존 자동 검사 **1652개**는 실행된 세부 시나리오 수이며 서로 다른 기능 수가 아닙니다. 검증 도구 자체의 검사도 이 원래 실행 수에 남기되 제품 기능 수에서는 제외합니다.

## 기능당 한 행

| 기능 | 결과 | 자동 검사 시나리오 | 관련 EXE 검증 |
|---|---|---:|---|
| PDF·JPG·PNG 로컬 OCR | 통과 | 12 | shipping, request |
| OCR 취소·실패·종료 처리 | 부분 확인 · 제한 참고 | 20 | ocr-liveness |
| OCR 단어 선택·원문 복사 | 통과 | 5 | shipping |
| 미리보기 부분 선택·복사 | 통과 | 10 | shipping-preview |
| 숫자 문맥 보정 후보 비교·별도 복사 | 통과 | 185 | shipping |
| 불확실한 단어 표시·검토 이동 | 통과 | 31 | shipping |
| OCR 이미지 확대·회전 | 통과 | 3 | shipping |
| 영역 재인식 | 통과 | 8 | shipping |
| 영역 재인식 전후 비교·차이 표시·선택 적용 | 통과 | 34 | shipping |
| 화면 영역 캡처·이미지 복사 | 통과 | 42 | shipping |
| 전역 캡처 단축키 변경·설정 보존 | 통과 | 35 | 기존 UniOCR 통합 회귀에서 확인 |
| 시스템 트레이·다시 열기·완전 종료 | 통과 | 11 | tray |
| Windows 자동 실행 설정 | 통과 | 21 | 기존 UniOCR 통합 회귀에서 확인 |
| 중복 실행 방지·기존 창 활성화 | 통과 | 31 | instance-settings |
| 클립보드 이미지 불러오기 | 통과 | 25 | shipping |
| PDF·이미지 드래그 앤 드롭 | 통과 | 35 | shipping |
| 문서 목록·파일별 작업 상태 복원 | 통과 | 51 | shipping |
| PDF 페이지별 작업 상태 복원 | 통과 | 19 | shipping |
| OCR 좁은 창·배율 대응 | 통과 | 5 | shipping-preview |
| 출고 수동 등록·수정·영구 저장 | 통과 | 30 | shipping, editor, editor-focus |
| 일력 날짜 이동·출고 건수·업무 요약 | 통과 | 63 | daily, classification, shipping |
| 출고 상세·품목 규격/비고·특이사항 표시 | 통과 | 26 | information |
| 출고 체크리스트 상태·완료 시각·즉시 저장 | 통과 | 28 | information, daily, shipping |
| 긴급·취소·완료·일정/메모 변경 이력 | 통과 | 1 | shipping |
| 출고 통합 검색·상태 필터 | 통과 | 65 | shipping, inquiry |
| 출고 휴지통·복구 | 통과 | 10 | classification |
| 출고 DB 백업·복원·이전 형식 전환 | 통과 | 11 | information, shipping |
| 요청서 OCR 자동 접수·사후 검수·수정 | 통과 | 27 | daily, request, review-layout |
| 요청서 날짜·품목·수량·항목 자동 분류 | 통과 | 281 | classification, request, date-basis, footer |
| 표의 행별 출고 분리·등록 | 통과 | 26 | rows |
| 분리된 출고의 원본 행 강조 | 통과 | 24 | row-focus |
| 원본 요청서·OCR·검수 증빙 보관 | 통과 | 11 | request |
| 승인한 항목명·거래처 분류 사전 | 통과 | 33 | dictionary |
| 하차지 후보 비교·승인 적용 | 통과 | 28 | destination |
| 승인한 하차지 로컬 사전 | 통과 | 28 | destination-dictionary |
| 배차 권장/직접 지정 시각·이력 | 통과 | 45 | shipping |
| 배차 준비일의 일력 표시·중복 집계 방지 | 통과 | 30 | filter |
| 배차 준비 건만 보기 | 통과 | 14 | filter |
| 흐린 글자 대비 보정 | 통과 | 3 | shipping |
| 오프라인·원문/클립보드 보호 | 통과 | 3 | shipping-preview |
| 방문출고 유형·일정·배차 예외 | 통과 | 57 | visit, date-sample |
| 상차일·방문·익일 하차 정렬과 설정 유지 | 통과 | 70 | sorting |
| 지역·업무시간 배차 권장 규칙과 재계산 | 통과 | 46 | regional |
| 기본 상차지 추천·선택·정확한 주소의 요청문 복사 | 통과 | 7 | regional |
| 출고별 회사 선택·제이엘 요청문·배차 확정 기록 | 통과 | 42 | jl, footer |
| 영수증·파레트 전표 증빙 첨부와 완료 조건 | 부분 확인 · 제한 참고 | 39 | proofs |
| 배송·방문 수령 완료 확인 및 이력 | 통과 | 2 | inquiry |

OCR 취소·실패·종료 처리 제한: Initial 3.34 sample scale-2 run crashed during worker GC at case 15; unchanged EXE retest passed. Exact object and natural trigger remain unconfirmed.

영수증·파레트 전표 증빙 첨부와 완료 조건 제한: Actual Windows file picker interaction and physical mixed-DPI hardware remain unverified.

## 집계에서 제외한 검증 지원 검사

- 검증 도구·버전 표시 검사: 19개 세부 검사, 통과. 결과는 원래 실행 수에 보존합니다.

## 실행 근거와 한계

- 자동 검사 원본: `C:\Users\unicr\OneDrive\문서\ChatGPT\UNIOCR\verification\tests-20261108-192432-255\pytest.xml`. 각 기능의 실제 검사 이름·매개변수·상태는 같은 이름의 JSON 목록에서 추적할 수 있습니다.
- 출고도우미 3.34의 같은 EXE에서 기존 기능 묶음을 100%·200% Qt 배율로 실행한 결과를 연결했습니다. 배율별 반복을 새 기능으로 세지 않습니다.
- 기존 UniOCR 444개 검사는 통합 증거입니다. 이 숫자를 기능 수에 더하지 않습니다.
- 원본 실행 기록과 배포본은 그대로 보존했습니다. 이번 집계 정리는 앱을 다시 실행하거나 실제 업무 데이터를 수정한 작업이 아닙니다.
- 물리 혼합 DPI·다른 PC·실제 업무 DB 전환·전원/디스크 장애·전체 OCR 문자 정확도의 미검증 상태는 그대로입니다. 기능별 통과는 기존에 검사한 조건 안에서의 결과입니다.
- EXE SHA256: `d4e2ca3f51038cf01117b87517825406eaeff94da4e4fcd8fc23e98c29164c95`.
