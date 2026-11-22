# 판매 실적·판매일보 UI 및 저장 설계

기준:업무돌이0.2.41/출고3.59/DB11. 합성 메모리 시제품이며 실제 제품·DB·설정·OCR엔진을 불러오지 않습니다. 프로그램을 닫으면 시연 입력은 사라집니다. 실제 영구 저장/판매업무 구현본이 아닙니다.

## 실행

이 폴더의 `실행.cmd`를 실행합니다. 기존 개발환경이 필요하고 Python없는PC용 배포본은 아닙니다. 실제 업무 EXE는 실행하지 않습니다.

```powershell
.venv/Scripts/python.exe prototypes/sales-step5-v1/preview.py
```

## 확인 흐름

1. 출고에서 후보 불러오기 → 기존판매이력 안내와 미선택 비활성 확인.
2. 마지막 신규합성출고 선택 → 판매일은미정, 당시수량/단가만 후보로표시.
3. 판매일 직접선택 → 전체품목검수 → 검수사본저장 또는판매확정을각각직접실행.
4. 기존확정기록을열어출고당시단가와현재단가/수기최종금액을비교.
5. 원출고변경기록의확정값이유지됨을확인하고·직접대조·사유정정/취소·이력을확인.
6. 메모를바꾸고닫기 → 계속편집으로입력보호. 검색없는값 → `조회된 내용이 없습니다.`.

판매확정은배송/입금/증빙/AJ/KPP완료가아닙니다. 다른회사·세금조건금액을합치지않고·미정수량/단가를0으로만들지않습니다. 실제원문/업무자료로시험하지마세요.

## 시제품 단독 검사·캡처

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest -c prototypes/sales-step5-v1/pytest.ini prototypes/sales-step5-v1/tests -q --basetemp=.local/NEW-sales-ui-test
$env:QT_QPA_PLATFORM='windows'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe prototypes/sales-step5-v1/preview.py --capture
```

검사는제품/DB/엔진import·DB연결·네트워크·시스템설정쓰기를차단합니다. Windows검사와offscreen은구분합니다. 기준캡처는1920×1080 Qt클라이언트·1280×800참고화면이며전체Windows바탕화면이아닙니다. 캡처/합성자료는Git제외`output/sales-step5-v1`에만저장합니다.

PDF는기존Codex번들PDF런타임에서`build_review.py`로생성합니다. 제품환경에PDF패키지를설치하지않습니다. 기존시제품/공통디자인부품은변경하지않습니다.

설계: `docs/SALES-STEP5-DESIGN.md`. DB12는승인전제안이며이시제품에서DB11을전환하지않습니다.
