# 출고도우미 3.45 테스트와 빌드

기준은 출고도우미3.45 / 업무돌이0.2.9, Windows11·Python3.12 x64다. 프로젝트 루트에서 아래 절차를 실행한다. 일반 사용자는 EXE와 자료 선택 화면을 사용하며 이 문서는 개발 환경 복구·검증용이다.

## 준비와 보관 범위

소스에는 기존 라이브러리 네 개와 실제 페이지·조립 진입점·합성 테스트가 포함된다. Git에는 모델 가중치, EXE, 가상 환경, 실제 문서·DB·개인 설정이 없다. 로컬 모델 보관본을 `src/uni_ocr/models/manifest.json`의 파일명·해시와 대조하고 기존 오프라인 wheel 보관본을 준비한다.

`scripts/setup.ps1 -PythonExe <Python3.12 실행 파일> -Wheelhouse <오프라인 wheel 폴더>`로 개발 환경을 준비한다. 이 절차는 패키지 인덱스를 기본 사용하지 않는다. 개발 의존성·모델 준비와 실제 업무 문서의 OCR은 구분하며, 문서 처리에 외부 서버를 사용하지 않는다. Git만 복제했다고 실행 환경이나 업무 자료가 복원되는 것은 아니다.

## 변경 경계 회귀 검사

다음은 실제3.45 검증에 사용한 관련138개 검사다. 시험 DB·설정·합성 자료만 사용하며 GUI 회귀의 끝에서 시험용 클립보드 객체를 정리한다. 같은 검사 폴더를 업무 파일 보관용으로 쓰지 않는다.

```powershell
$shippingTests = @'
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import pytest
result = pytest.main([
    'src/uni_ocr/tests/test_proof_recheck.py',
    'src/uni_ocr/tests/test_proof_queue.py',
    'src/uni_ocr/tests/test_proof_ui.py',
    'src/uni_ocr/tests/test_proof_storage.py',
    'src/uni_ocr/tests/test_classification_review.py',
    'src/uni_ocr/tests/test_jl_clipboard_receipt.py',
    'src/uni_ocr/tests/test_jl_ui.py',
    'src/uni_ocr/tests/test_jl_dispatch.py',
    'src/uni_ocr/tests/test_dispatch_origin.py',
    '-q', '--basetemp=.local/recheck-345-tests',
    '--junitxml=verification/recheck-345-tests.xml',
])
from PySide6.QtWidgets import QApplication
application = QApplication.instance()
if application is not None:
    application.clipboard().clear()
    application.processEvents()
raise SystemExit(result)
'@
& ./.venv/Scripts/python.exe -c $shippingTests
if ($LASTEXITCODE -ne 0) { throw '관련 회귀 검사 실패' }
```

기존 증빙 모듈35개는 `./scripts/test-proof-module.ps1`로 별도 실행한다. 제이엘 수정의 좁은 공통 UI 검사는 다음과 같으며 라이브러리 전체 검사를 뜻하지 않는다.

```powershell
& ./.venv/Scripts/python.exe -m pytest -c libraries/uni-ui/pyproject.toml libraries/uni-ui/tests/test_clipboard.py -q --basetemp=.local/clipboard-345-tests
& ./.venv/Scripts/python.exe -m pytest -c modules/pytest.ini modules/tests/test_shipping_page.py::test_delegated_clipboard_pending_state_keeps_jl_receipt_alive -q --basetemp=.local/clipboard-page-345-tests
```

화면 없는 플랫폼의 성공은 실제 Windows 클립보드·DPI 검증을 대신하지 않는다. 검사에서 접근 거부·실패·건너뜀이 나오면 통과로 계산하지 않는다. 기존 테스트를 삭제하거나 검증 조건을 낮추지 않는다.

## 소스의 Windows 흐름

```powershell
$shippingScaleBefore = $env:QT_SCALE_FACTOR
try {
    $env:QT_SCALE_FACTOR = '1'
    & ./.venv/Scripts/python.exe src/uni_ocr/shipping_entry.py --verify-proof-queue verification/recheck-345-source-100
    if ($LASTEXITCODE -ne 0) { throw 'Windows 100% 소스 검사 실패' }
    $env:QT_SCALE_FACTOR = '2'
    & ./.venv/Scripts/python.exe src/uni_ocr/shipping_entry.py --verify-proof-queue verification/recheck-345-source-200
    if ($LASTEXITCODE -ne 0) { throw 'Windows 200% 소스 검사 실패' }
} finally {
    if ($null -eq $shippingScaleBefore) { Remove-Item Env:QT_SCALE_FACTOR -ErrorAction SilentlyContinue }
    else { $env:QT_SCALE_FACTOR = $shippingScaleBefore }
}
```

출력 폴더는 매 실행 새 이름을 사용한다. 각 실행은 자체 시험 DB·설정을 생성하고 시험 폴더 밖 SQLite 연결을 차단한다. 기존 로컬 OCR→직접 확인→별도 업무 완료와 자료 변경→메모 취소/명시적 버림→동일 파일 재검수→직접 재확인·재열기를 검사한다. 재검수 진입의 OCR 실행·DB 쓰기·자동 확인·이동이 없음을 별도로 확인한다.

## 두 EXE 빌드와 독립 실행 검증

```powershell
$shippingRelease = 'Workdori-modules-0.2.9-3.45-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
& ./scripts/build-modules.ps1 -Name $shippingRelease -Modules menu,shipping
& ./scripts/verify-proof-queue.ps1 -Release (Join-Path 'releases' $shippingRelease)
```

기존 배포 폴더를 재사용하지 않는다. 새 폴더에 `출고도우미-3.45.exe`와 `업무돌이-0.2.9.exe`, 라이선스·환경/소스 지문·사용 안내를 생성한다. 빌드의 `verified=false`는 정상이며 검증 성공 전에는 검증 완료로 표시하지 않는다. 이후 검증 스크립트는 개발 Python 경로를 제거하고 두 실제 EXE를 Qt100%·200%에서 순서대로 실행한다. 성공하면 `build.json`에 해당 증빙 흐름으로 한정한 검증 범위를 남긴다.

`source.json`의 파일 해시가 현재 소스와 같고 EXE SHA256이 `build.json`과 같은지 확인한다. 검사 JSON의 성공, 종료 코드0, 실제 업무 DB 미사용과 오류 목록도 확인한다. Qt 배율 검증은 물리 혼합 모니터 검증과 구분한다. 네이티브 창·클립보드·캡처를 사용하는 검사는 동시에 실행하지 않는다.

## 기록과 다음 작업

[작업일지](DEVELOPMENT-JOURNAL.md), [3.44 결과](PROOF-QUEUE-3.44-VERIFICATION.md), [제이엘 수정](JL-COPY-20261111-VERIFICATION.md), [3.45 결과](PROOF-RECHECK-3.45-VERIFICATION.md)에 이전 실행의 실제 통과·실패·미검증을 남겼다. 로그·시험 DB·실제 EXE는 로컬 `.local/`·`verification/`·`releases/`에 남기고 Git에는 올리지 않는다.

제이엘 수량/배송 조건 대조 개선과 이전 백업 임시 파일 정리 경고는 이 커밋에서 새로 해결한 항목이 아니다. 실제 업무 자료·다른 PC·물리 혼합 DPI·장시간 운영 등은 각각 별도 승인 범위와 시험 자료로 확인한다. 이 문서를 정리한 Git 보관 작업 자체를 새 기능 검증으로 중복 집계하지 않는다.
