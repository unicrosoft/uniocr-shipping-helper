# AJ 전표·KPP 관리 — 단계4 UI/저장 설계 검토

현재 제품은 업무돌이0.2.39/출고3.57/DB10 그대로다. 새 시제품은 합성 메모리만 사용한다.
기존 `workdori-pallet-step5`와 공통 고가시성 라이트/Pretendard/Lucide를 수정하지 않고 재사용했다.
DB11은 저장 설계 제안이며 DB/제품을 수정하거나 실제 원본을 읽지 않는다. 종료하면 시연 입력은 사라진다.

실행: 이 폴더의 `실행.cmd` 또는 개발 환경에서 아래 명령을 사용한다.

```powershell
.venv/Scripts/python.exe prototypes/pallet-step4-v1/preview.py
```

화면 검토: KPP의 업체/규격·기준일 변경,4탭·미등록 장소/소계, 기초0 입력,
회수20장의 음수 차단,11/10 소급 회수12의 이후 잔량 검증을 확인한다.
AJ는 목록에서 다른 전표 선택, 원문/후보/검수/실제 구분,16항목 입력과 미저장 보호를 확인한다.
출고 연결은 후보 선택일 뿐 실제 수량 입력이나 기존 체크리스트를 자동 완료하지 않는다.

원본/검색/일부 업무 버튼은 형태 시연이다. 실제 파일 선택/OCR/SQLite/백업/기존 마감은 미연결이다.
AJ 정정/취소의 전체 이력 조회 UI·기간 검색·실제 재실행 보존은 아직 구현하지 않는다.
UI 시제품의 인메모리 계산을 실제 제품 저장 계층으로 그대로 채택하지 않는다.

시제품만 검사:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest -c prototypes/pallet-step4-v1/pytest.ini prototypes/pallet-step4-v1/tests -q --basetemp=.local/new-pallet-preview-test
```

Windows 일반 사용자 환경에서도 같은 검사를 수행한다. 실제 자료를 쓰지 않고 GUI 검사는 순차 실행한다.
기존 라이브러리/전체 제품 검사를 실행하는 명령이 아니다. 제품·DB·엔진 import/DB 연결/네트워크/설정 쓰기를 차단한다.

Qt100% 캡처:

```powershell
$env:QT_QPA_PLATFORM='windows'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe prototypes/pallet-step4-v1/preview.py --capture
```

출력은 `output/pallet-step4-v1`이며 Qt client 렌더다. 전체 Windows 데스크톱 캡처가 아니다.
기본 화면1920×1080이며 기존 비교 화면은1920×1061이다. 실제 업무 화면/원본이 아니다.
PDF는 캡처 후 Codex의 기존 PDF 번들 런타임으로 `build_review.py`를 실행한다.
제품 venv에 PDF 패키지를 새로 설치하지 않는다. `output/pdf/`는 Git에서 제외한다.

설계·DB11/복원 정책·미확정 항목: `docs/PALLET-STEP4-DESIGN.md`.
