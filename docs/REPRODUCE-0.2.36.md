# 0.2.36 — 소스 구성과 시험·빌드 재현

이 문서는 공통 UI 적용과 [8단계 통합 결과](UI-CONNECTION-STEP8-INTEGRATION.md)를 Git에서 다시 확인하기 위한 개발 절차다. 실제 업무 자료를 가져오는 절차가 아니다. 제품 사용자는 EXE와 사용 안내를 이용한다.

## 포함 범위

- `src/uni_ocr`: 실제 통합 실행/기존 모듈·표시 어댑터·합성 시험 진입점.
- `libraries/uni-ui`: 명시적 공통 디자인 부품, Pretendard 1.3.9/Lucide 1.75.0·리소스/라이선스. 기존 OCR/DB/데스크톱 라이브러리 경계를 유지한다.
- `modules`: 달력·업무일지·증빙·마감·실제 조립 등 모듈별 검사.
- `prototypes`: 앞서 분리한 합성 UI 검토 소스와 계약 fixture. 실제 저장/업무 기능과 혼동하지 않는다. `original-contract.json`은 화면 구성의 합성 계약이며 사용자 요청서 원문이 아니다.
- `docs/qa`: 검토 가능한 정제 결과. 원시 SQLite·OCR 원본·개인 설정·캡처/로그는 포함하지 않는다.
- `scripts/qa_integration.py`, `verify_integration_exe.py`, `qa_native_lock.py`: 8단계에서 사용한 로컬 검사기를 경로에 독립적으로 옮긴 재현 도구. 결과는 Git에서 제외한 `.local/integration-qa/`에 보관한다.
- `scripts/build-modules.ps1`, `build_integration_release.py`: 같은 Modules.spec의 메뉴 빌드 절차. 존재하는 배포 폴더를 덮어쓰지 않는다.

출고DB7/업무일지DB1/달력DB2 및 기존 저장·검수·복원 규칙은 유지한다. 이번 출판 준비에서 제품 기능을 변경하지 않았다.

## 준비

Windows x64 / Python3.12.14·프로젝트 `.venv`와 `src/uni_ocr/requirements-lock.txt`를 사용한다. 기록 환경은 PySide6 6.12.0 / PyInstaller6.22.3 / pytest9.1.1이다. 오프라인 개발 의존성 준비는 기존 `scripts/setup.ps1 -Wheelhouse <승인된 로컬 wheel 폴더>`를 참고한다. Python/의존성 설치 여부와 시험을 혼동하지 않는다.

OCR 모델은 Git에 없다. 별도로 승인된 로컬 모델2개를 `src/uni_ocr/models/manifest.json`에 맞춰 준비한다. 실제 요청서·업무DB를 복사하지 않는다. `scripts/check_environment.py`는 잠금 의존성과 모델 지문을 검증하며 자동 다운로드하지 않는다. 폰트/아이콘의 검증된 리소스와 고지는 소스 자산으로 포함한다.

## 자동 검사

저장소 루트에서 실행한다. GUI 검사는 하나씩 순서대로 실행한다. 다른 GUI 검사와 클립보드·전역 단축키·전경 창을 공유하지 않도록 QA mutex를 사용한다. 검사 결과의 오류/건너뜀/환경 제한을 통과로 바꾸지 않는다.

```powershell
$env:QA_PLATFORM='windows'
$env:QA_HOTKEY_TRACE='0'
.venv/Scripts/python.exe scripts/qa_integration.py core
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
.venv/Scripts/python.exe scripts/qa_integration.py module:calendar
.venv/Scripts/python.exe scripts/qa_integration.py auxiliary
```

각 실행은 새 시험 DB·설정·앱데이터를 사용한다. SQLite는 소유 시험 폴더로 제한하고 네트워크/레지스트리 쓰기를 차단한다. 기존 네이티브 자동 실행 검사의 해당 실행이 만든32자리 Verification 키만 예외이며 실제 Windows Run은 거부한다. `offscreen`은 표시 단독 시험용으로만 선택할 수 있고, 가상 화면의 성공을 실제 Windows 캡처 검증으로 보고하지 않는다.

0.2.36 원래 결과는 코어1830·조립141 통과 후 최소 달력 배경 수정, 최종 달력146·증빙15 통과다. 범위와 시점 차이는 [정제 결과](qa/UI-CONNECTION-STEP8-INTEGRATION-summary.json)에 보존한다. 이 도구를 저장했다는 사실만으로 전수 검사를 다시 실행했다고 판단하지 않는다.

## 새 폴더 빌드

```powershell
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.36-rebuild
```

기존 PowerShell 실행이 허용된 환경에서는 동일한 메뉴 레시피인 `scripts/build-modules.ps1 -Name Workdori-0.2.36-rebuild -Modules menu`도 사용할 수 있다. PowerShell 실행 정책을 낮추지 않는다. 직접 Python 레시피 역시 환경 검사→소스 지문→같은 Modules.spec/PyInstaller 옵션→라이선스/안내/지문 순서다. 빌드 성공은 아직 EXE 검증 성공이 아니며 처음 메타데이터는 미검증이다.

## 실제 EXE 흐름

```powershell
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.36-rebuild/업무돌이-0.2.36.exe
```

기본 선택은 통합 화면·제이엘·품목 연결·하차지 생성/재실행·증빙 연속 검수·일지/달력 생성/재실행·통합 복원/재실행/복귀·마감 생성/재실행·기본 모듈의16단계다. 새 시험 자료·명시적인 저장 경로·Windows100%를 사용하며 EXE의 PATH에서 Python/프로젝트 경로를 제외한다. 검증 플래그는 합성 자료용이며 실제 사용자 DB를 인수로 받지 않는다. 과거 `--verify-proof-flow`는 별도 샘플 설정을 받으므로 이 폴더형 검사 목록에 넣지 않는다.

Python 경로를 제외한 현재 PC 실행은 Python 미설치 클린PC 인증이 아니다. 다른PC·고배율·수동 IME·장기 실무·실제 운송사 전송/회사 양식·실제 로그인 자동 실행은 별도 확인 대상이다. 최초 RPC 진단 발생 원인은 계속 미확정이며 오류를 숨기거나 업무 규칙을 바꾸어 해결한 것으로 보고하지 않는다.

## 기록과 새 체크아웃의 차이

기존 보고서의 `output/qa/...`는 이 PC에서 보존한 원시 근거 경로다. 해당 폴더와 배포본은 Git에 올리지 않는다. Git에서는 정제 요약과 위 재현 도구를 사용한다. 기존0.2.36 EXE는598개 소스 지문과 대조한 원래 결과이며, 이후 출판용 검사기4개를 추가했다고 그 EXE를 다시 빌드하거나 기존 결과를 소급 수정하지 않았다. 런타임 소스·스키마·모델은 출판 준비 전후 그대로다.

이번 출판 준비에서는 새 도구의 도움말/문법·경로 거부와 보조 창15개 smoke를 확인했다. 원래 전수1830/141이나16단계 EXE를 새 도구로 다시 반복한 것은 아니다. 직접 Python 빌드 도구를 다시 완주하거나 새 EXE를 만들지도 않았다.
