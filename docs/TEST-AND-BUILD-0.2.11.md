# 업무돌이 0.2.11 통합 탭 검사·빌드

캡처 검사의 Windows 오류5가 발생하면 [실행 환경 비교 절차](CAPTURE-ERROR5-20261112-VERIFICATION.md)를 먼저 확인한다. 제한 환경의 실패를 숨기지 않고, 별도 승인된 데스크톱 입력 시험과 구분한다. 제품의 권한 요구나 보안 설정을 변경하지 않는다.

실제 모듈을 연결한 통합 작업 공간의 변경 경계만 다룬다. 기존 출고도우미3.46·UniOCR 단독 진입점과 배포본은 보존한다. 업무 DB·회사 원문·개인 설정을 검증 경로로 지정하지 않는다. 새 모델/패키지 다운로드 없이 기존 오프라인 개발 환경을 사용한다.

## 검사

프로젝트 루트에서 실행한다. 매번 새 시험 폴더를 사용한다. 같은 Windows 화면을 쓰는 검사를 동시에 실행하지 않는다.

```powershell
./.venv/Scripts/python.exe -m pytest -c libraries/uni-ui/pyproject.toml `
  libraries/uni-ui/tests/test_workspace_tabs.py libraries/uni-ui/tests/test_pages.py `
  libraries/uni-ui/tests/test_shared.py -q --basetemp=.local/tabs-ui-new `
  --junitxml=verification/tabs-ui-new.xml

./.venv/Scripts/python.exe -u -m pytest -c modules/runtime/pytest.ini modules/runtime/tests `
  -vv -s -o faulthandler_timeout=30 --basetemp=.local/tabs-runtime-new `
  --junitxml=verification/tabs-runtime-new.xml

./.venv/Scripts/python.exe -m pytest -c modules/pytest.ini modules/tests `
  -q --basetemp=.local/tabs-pages-new --junitxml=verification/tabs-pages-new.xml
```

공통 UI26개·실제 모듈30개·페이지9개로 구성하며 신규는 합계9개다. 실제 모듈에는 기존 Windows 드래그 검사가 포함된다. Windows가 입력을 거부하면 실패로 기록하고 원래 테스트나 진단을 제거하여 통과로 처리하지 않는다. 전체 라이브러리 검사를 반복하는 절차는 아니다.

## 실제 화면·업무 흐름

```powershell
./.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-workspace verification/tabs-source-new-100
$priorScale=$env:QT_SCALE_FACTOR
try {
    $env:QT_SCALE_FACTOR='2'
    ./.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-workspace verification/tabs-source-new-200
} finally { $env:QT_SCALE_FACTOR=$priorScale }
```

검증 진입점은 새 시험 DB·합성 이미지/PDF·시험 설정만 사용하며 시험 폴더 밖 SQLite 연결을 거부한다. 실제 로컬 OCR을 잠시 대기시킨 뒤 탭을 이동하여 원래 OCR 페이지에 결과가 도착하는지 확인한다. 원문 복사·PDF 상태·미저장 편집·설정 입력·테마 저장 없음·DB 형식7·재열기도 검사한다. 같은 폴더에 화면 캡처를 남긴다.

## 새 통합 EXE

```powershell
./scripts/build-modules.ps1 -Name Workdori-modules-0.2.11-new-name -Modules menu
./scripts/verify-workspace.ps1 -Release releases/Workdori-modules-0.2.11-new-name
./scripts/verify-proof-queue.ps1 -Release releases/Workdori-modules-0.2.11-new-name
./scripts/verify-jl-review.ps1 -Release releases/Workdori-modules-0.2.11-new-name
```

기존 폴더를 덮어쓰지 않는다. 이번에는 `menu`만 지정하여 통합 EXE만 만든다. 소스/EXE 지문·모델/의존성 확인·라이선스·사용 안내를 보관한다. `verify-workspace`는 개발 Python 경로를 제외하고 실제 EXE를 Qt100%/200%로 실행한다. 실제 창 크기 확인을 위해 소유한 검증 창만 표시한다.

증빙·제이엘 검사는 기존 흐름의 연결 회귀 검사이며 새 업무 판정이나 자동 승인이 아니다. 각 검사가 `build.json`의 검증 범위를 갱신하므로 여러 검사를 실행하면 모든 원본 보고서와 실제 통과 범위를 함께 보관한다. 빌드 후 제품 소스를 바꾸면 별도 폴더에 다시 빌드·검증한다.

EXE·시험 DB·화면 캡처·모델·개인 설정·로그는 Git 대상이 아니다. 실제 결과와 실패/미검증 범위는 [0.2.11 검증 기록](WORKSPACE-0.2.11-VERIFICATION.md)에 남긴다.
