# 월간 마감·운송비·AJ — 업무 개발 단계6 검토 시제품

기준 업무돌이0.2.42 / 출고3.60 / DB12. `실행.cmd`로 연다. 개발 Python/PySide6 환경이 필요하다.
이 시제품은 **합성 메모리 자료만** 다루며 종료하면 조회 상태가 초기화된다. 실제 출고·판매·AJ·DB·인쇄를 연결하지 않는다.
기존 디자인 분리 단계의 `workdori-closing-step6` 및 모든 기존 제품은 보존했다. 이번 폴더는 판매·AJ 저장 기반이 생긴 뒤의 별도 업무 조회 설계다.

- 판매 월간 / 운송비·AJ 전환. 판매 확정 당시 금액·세금 구분·사본/취소를 확인한다.
- 기간·우리 업체·운송업체·각 기준 날짜 편집 후 **조회**를 누른다. 운송업체는 운송비에만 적용한다.
- 행 선택·근거 보기 → 출력 범위 확인 → 사내 검토용 미리보기.
- 날짜 근거가 없는 AJ는 ‘날짜 미확인 기록 보기’에서 확인한다. 기재/검수/실제 수량과 OCR 후보를 구분한다.
- 실제 인쇄·파일 내보내기는 연결하지 않는다. 회사 양식과 집계 제안은 사용자 승인 대상이다.
- 판매/운임 합계와 실제 입금·지급·정산 완료, AJ 수량과 KPP 잔량/전표 마감은 각각 다른 의미다.

## 독립 검사

저장소 루트에서 다음 검사만 실행한다. 제품과 라이브러리 전체 검사는 반복하지 않는다.

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c prototypes/closing-business-step6-v1/pytest.ini prototypes/closing-business-step6-v1/tests -q
# 실제 Windows Qt 플랫폼 검사는 QT_QPA_PLATFORM을 제거한 뒤 같은 명령으로 실행
```

제품/DB/OCR/인쇄 import를 차단하고 DB/네트워크/시스템 설정 쓰기 감사 훅을 사용한다.
100건 화면과 합성121건 전체 미리보기, 명시 조회·기준 날짜·소계·미확인·HTML 이스케이프·원본 합성 자료 보존을 검사한다.
기능 통과와 Windows RPC 진단은 별도 기록한다. 이번 단계는 실제 업무환경 안정성 검사가 아니다.

## 캡처·검토 PDF 재생성

Windows Qt100%에서 `preview.py --capture`를 실행하면 `output/closing-business-step6-v1`에 합성 Qt 클라이언트 캡처를 생성한다.
PDF는 `build_review.py`로 생성한다. reportlab/pypdf/Pillow가 있는 번들 PDF 실행 환경을 사용하며 제품 의존성은 바꾸지 않는다.
공통 Pretendard1.3.9·Lucide1.75.0 자산과 디자인 라이브러리를 그대로 재사용한다. 생성물은 Git 제외 `output` 아래에만 저장한다.

상세: [설계·저장 영향·미검증](../../docs/CLOSING-STEP6-DESIGN.md), [정제 검사 결과](../../docs/qa/CLOSING-STEP6-DESIGN-summary.json).
