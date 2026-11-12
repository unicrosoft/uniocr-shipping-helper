# 출고도우미 3.46 테스트와 빌드

업무돌이 0.2.10 / 출고도우미 3.46의 제이엘 검수·과거 운임 참고 변경 경계를 검증한다. 기존 [3.45 절차](TEST-AND-BUILD-3.45.md)와 이전 배포본은 보존한다. 업무 DB·개인 설정·회사 문서를 테스트 대상으로 사용하지 않는다.

## 관련 자동 검사

프로젝트 루트의 기존 오프라인 개발 환경을 사용한다. 패키지·모델을 새로 내려받지 않는다.

```powershell
./.venv/Scripts/python.exe -m pytest `
  src/uni_ocr/tests/test_jl_review.py `
  src/uni_ocr/tests/test_jl_review_ui.py `
  src/uni_ocr/tests/test_jl_dispatch.py `
  src/uni_ocr/tests/test_jl_ui.py `
  src/uni_ocr/tests/test_jl_clipboard_receipt.py `
  src/uni_ocr/tests/test_dispatch_origin.py `
  src/uni_ocr/tests/test_classification_review.py `
  src/uni_ocr/tests/test_proof_queue.py `
  src/uni_ocr/tests/test_proof_recheck.py `
  -q --basetemp=.local/jl346-test-new-name `
  --junitxml=verification/jl346-test-new-name.xml
```

이번 변경 경계는 신규 18개를 포함해 117개다. 같은 검사를 다시 실행한 횟수를 새 기능 수로 합산하지 않는다. 라이브러리 전체 반복 검사는 범위에 넣지 않는다. 실제 Windows 클립보드 검사가 포함되며 접근 거부·실패·건너뜀을 통과로 바꾸지 않는다.

## 실제 Windows 소스 흐름

```powershell
$priorScale = $env:QT_SCALE_FACTOR
try {
    $env:QT_SCALE_FACTOR = '1'
    ./.venv/Scripts/python.exe src/uni_ocr/shipping_entry.py --verify-jl-review verification/jl346-source-new-100
    if ($LASTEXITCODE -ne 0) { throw '100% 소스 검사 실패' }
    $env:QT_SCALE_FACTOR = '2'
    ./.venv/Scripts/python.exe src/uni_ocr/shipping_entry.py --verify-jl-review verification/jl346-source-new-200
    if ($LASTEXITCODE -ne 0) { throw '200% 소스 검사 실패' }
} finally { $env:QT_SCALE_FACTOR = $priorScale }
```

각 실행 폴더는 새 이름을 사용한다. 검증 진입점은 시험 폴더 밖 SQLite 연결을 거부하며 시험 DB·설정·합성 출고만 생성한다. 생성/수기 저장·입력값 재열기·명시적 재확인·확인 후 본문 변경·운임 비교/선택/출처·실제 보호 클립보드·복사 실패·반복 접수 이력·백업 재열기·원래 출고 보존·DB 형식 7을 검사한다. Qt 배율과 물리 혼합 모니터는 다르다.

## 두 EXE 빌드와 검증

```powershell
./scripts/build-modules.ps1 -Name Workdori-modules-0.2.10-3.46-new-name -Modules menu,shipping
./scripts/verify-jl-review.ps1 -Release releases/Workdori-modules-0.2.10-3.46-new-name
```

기존 폴더를 덮어쓰지 않는다. 빌드 시점 소스 지문과 두 EXE 해시를 남긴다. 검증은 개발 Python 환경 경로를 제거한 뒤 업무돌이·출고도우미 실제 EXE를 각각 100%·200%로 실행한다. 성공 전에 `build.json`의 검증 완료 표시를 켜지 않는다.

기존 증빙 연속 검수·로컬 OCR의 패키징 회귀가 필요하면 `scripts/verify-proof-queue.ps1 -Release <새 배포 폴더>`를 별도로 실행한다. 이 스크립트는 검증 범위 메타데이터를 갱신하므로 여러 검사를 실행했다면 각 원본 보고서를 함께 보존하고 실제 통과한 범위만 기록한다.

코드를 빌드 후 바꿨다면 그 EXE를 최신 결과로 배포하지 않는다. 새로운 폴더에 다시 빌드하고 해당 실제 파일로 재검증한다. 문서 정리만으로 소스·EXE 검증을 대신하지 않는다.

## 데이터 호환성과 제한

전역 DB 형식 7과 기존 테이블·열·인덱스는 유지한다. 생성 초안은 기존 저장 영역, 수기 수정본·확인 기준·운임 출처·확정 당시 조건은 기존 JL 이력의 버전 1 계약에 저장한다. 기존 초안 JSON에 필드를 추가하지 않고 업무 자료를 자동 변환하지 않는다.

구버전은 새 검수 기능을 제공하지 않는다. 새 계약의 형식·본문·비교 기준이 손상되면 확인된 것으로 추정하지 않는다. 백업·복원은 기존 API를 재사용하되 시험 DB에서 새 이력이 함께 보존되는지 확인한다.

실제 결과와 미검증 환경은 [3.46 검증 기록](JL-3.46-VERIFICATION.md)에 남긴다. EXE·시험 DB·로그·모델·개인 설정은 Git 대상이 아니다.
