# 3.47 / 0.2.12 관련 검사 및 빌드

저장소 루트의 PowerShell과 기존 `.venv`를 사용한다. 실제 업무 DB를 지정하지 않는다. DB 형식 7을 유지하며 새 모델 다운로드는 필요 없다. 독립 라이브러리 전수 검사 대신 변경 경계와 실제 연속 흐름을 검사한다.

## 관련 회귀

```powershell
./.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_flow_input_repairs.py src/uni_ocr/tests/test_request_layout.py src/uni_ocr/tests/test_request_document.py src/uni_ocr/tests/test_request_dates.py src/uni_ocr/tests/test_request_tables.py src/uni_ocr/tests/test_request_split.py -q
./.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_classification_review.py src/uni_ocr/tests/test_jl_review.py src/uni_ocr/tests/test_jl_review_ui.py src/uni_ocr/tests/test_jl_dispatch.py src/uni_ocr/tests/test_jl_ui.py src/uni_ocr/tests/test_jl_clipboard_receipt.py src/uni_ocr/tests/test_proof_storage.py src/uni_ocr/tests/test_proof_ui.py src/uni_ocr/tests/test_proof_queue.py src/uni_ocr/tests/test_proof_recheck.py -q
./.venv/Scripts/python.exe -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests/test_proof_review.py -q
./.venv/Scripts/python.exe -m pytest -c modules/proofs/pytest.ini modules/proofs/tests/test_statement_tables.py -q
./.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests -q
git diff --check
```

최종 결과는 각각 251·149·32·14·33 통과다. 필요 시 새 `--basetemp`와 `--junitxml` 경로를 지정하며 이전 검증 결과를 덮어쓰지 않는다. 여러 GUI 검사/EXE 검증은 동시에 실행하지 않는다.

## 별도 배포본 생성

```powershell
./scripts/build-modules.ps1 -Name Workdori-modules-0.2.12-3.47-release -Modules menu,shipping
./scripts/verify-workflow-repairs.ps1 -Release releases/Workdori-modules-0.2.12-3.47-release
```

이미 존재하는 배포 폴더는 빌드가 거부한다. 재빌드에는 새 이름을 사용한다. 빌드 스크립트는 기존 38개 잠금 의존성과 2개 로컬 모델, 소스 지문, 버전 리소스, 라이선스를 확인/기록한다. 선택하지 않은 TensorRT 모듈의 미설치 경고는 기존 ONNX OCR 동작 교체를 의미하지 않는다.

검증 스크립트는 새 EXE 두 개를 차례로 Qt100%·200%에서 실행한다. 개발 Python 경로를 제거하며 시험 경로만 전달한다. EXE 지문·frozen 상태·DB7·수동 분류 보정 0건·정상 종료를 확인한 후에만 `build.json`에 검증 범위를 기록한다. 원문에 없는 필드는 직접 입력하며 이를 자동 처리로 보고하지 않는다.

시험 전용 CLI는 `--verify-workflow-repairs <새 폴더>`이다. 일반 실행에서는 사용하지 않는다. 폴더가 이미 있으면 중단하며 SQLite 접근은 그 폴더로 제한된다. 자동 실행 설정이나 실제 사용자 DB를 찾아 열지 않는다. 자세한 흐름과 수동 입력 목록은 [검증 보고](FLOW-REPAIRS-3.47-VERIFICATION.md)에 있다.

## 화면 및 환경 판정

실제 일력의 제이엘·증빙 버튼에서 보조 창을 열고 다크/라이트 및 단독 기본 테마를 비교한다. 자동 캡처는 각 결과 폴더에 남는다. 입력 본문뿐 아니라 제이엘 왼쪽 폼, 항목명, 저장/오류 안내도 확인한다. 작은 화면은 기존 스크롤/입력·미리보기 전환을 사용하며 이번에 레이아웃을 재설계하지 않는다.

클립보드·실제 캡처 검사는 일반 사용자 데스크톱 입력 접근이 필요하다. 제한된 실행에서 Windows 오류5나 클립보드 접근 실패가 나면 제품 실패/환경 실패를 구분하고 통과로 숨기지 않는다. 관리자 권한 부여나 Windows 보안 설정 변경으로 우회하지 않는다. 다른 사용자 앱을 임의 종료하지 않는다. 검증 스크립트의 시간 초과 종료는 스스로 시작한 시험 자식 프로세스에만 적용한다.

현재 확인 범위는 Windows11 한 PC·Qt100/200·합성 파일·시험 DB이다. 실제 자료, 물리 혼합 DPI, 다른 PC, IME/파일 선택기 직접 조작, 장기 운영은 별도 확인 대상이다.
