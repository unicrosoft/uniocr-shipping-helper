# 7단계 — 연간 마감 UI 시안

기준 업무돌이0.2.43 / 출고3.61 / 출고DB12. 파지 마감은 사용자 요청으로 이번 단계에서 건너뛴다.
`실행.cmd`로 열며 개발용 Python/PySide6 환경이 필요하다. 최종 사용자용 EXE가 아니다.

## 화면 흐름

1. 판매 / 확정 운임 / AJ 실제 수량을 선택한다.
2. 연도·우리 업체·자료별 날짜 기준을 고르고 **샘플 조회**한다.
3. 왼쪽의 집계 그룹을 고르면 오른쪽에1~12월과 해당 그룹 연간 소계가 표시된다.
4. 월 행 선택 → **선택 월의 원기록 보기**에서 당시 값·수기 금액·기재/검수/실제 수량과 제외 사유를 확인한다.
5. 날짜 미확인 목록과 조회 전체 미리보기는 각각 직접 연다.

업체·거래처/세금·운송업체·파레트 유형/방향은 자료별로 구분한다. 서로 다른 종류의 금액·수량을 합치거나 차감하지 않는다.
원출고 취소만으로 운임을 취소하지 않고, AJ 기재/OCR 후보를 실제량으로 바꾸지 않는다.
기간은 선택 연도1월1일~12월31일이다. 같은 이름의 서로 다른 거래처 연결은 별도 그룹으로 보이며 사업자번호를 함께 표시한다.
날짜 미확인 건은 선택 연도 안팎을 추정하지 않는다. 명시적0원과 자료 없음도 구분한다.

## 보호 경계

- 모든 자료는 임의로 만든 합성 메모리 값이다. 제품/DB/OCR엔진/실제 인쇄 import를 검사에서 차단한다.
- SQLite 연결·Python socket·레지스트리 쓰기 감사 이벤트를 거부한다. 실제 업무DB·원문·개인설정을 열지 않는다.
- 화면에서 저장·정산 확정·기간 잠금·전송을 수행하지 않는다. 실제 인쇄는 비활성이며 파일 내보내기도 연결하지 않는다.
- 이번 시안은 종료하면 상태가 사라진다. 실제 DB 연결·영구 상태·백업/복원·EXE 검증이 아니다.
- 공통 고가시성 라이트·Pretendard1.3.9·Lucide1.75.0·선택행600/블루 테두리를 재사용한다. 공통부품 자체는 수정하지 않는다.

## 단독 검사·화면 생성

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c prototypes/closing-annual-step7-v1/pytest.ini prototypes/closing-annual-step7-v1/tests -q

# Windows100%에서 QT_QPA_PLATFORM=windows, 별도 LOCALAPPDATA/APPDATA/TEMP를 지정한 뒤:
.venv/Scripts/python.exe prototypes/closing-annual-step7-v1/preview.py --capture
```

실제 Windows는 일반 사용자로 시험한다. 다른 네이티브 GUI 검사와 동시에 실행하지 않는다.
1920×1080 Qt 클라이언트 캡처는 `output/closing-annual-step7-v1`에 생성한다. 전체 Windows 바탕화면 캡처와 다르다.
저장 설계·확인된/미확정 범위는 `docs/CLOSING-STEP7-ANNUAL-DESIGN.md`, 정제 결과는 `docs/qa/CLOSING-STEP7-ANNUAL-summary.json`에 남긴다.
