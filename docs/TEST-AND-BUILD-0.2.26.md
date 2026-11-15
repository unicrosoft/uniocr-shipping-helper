# 업무돌이0.2.26 / 출고도우미3.50 — 시험·빌드

Windows/Python3.12 x64와 기존 고정 의존성·오프라인 모델을 사용한다. 실제 업무DB·원문·개인 설정은 사용하지 않는다. GUI 검사는 겹치지 않게 순차 실행한다.

```powershell
.venv/Scripts/python.exe -m pytest -c modules/closing/pytest.ini modules/closing/tests -q
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/dashboard/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --ignore=modules/runtime/tests/test_actual_modules.py -k 'not factory_failure' -q
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_shipping_query.py src/uni_ocr/tests/test_jl_dispatch.py src/uni_ocr/tests/test_jl_review.py src/uni_ocr/tests/test_proof_storage.py src/uni_ocr/tests/test_proof_recheck.py src/uni_ocr/tests/test_proof_queue.py -q
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-closing .local/new-closing-source --closing-phase create
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-closing .local/new-closing-source --closing-phase reopen
```

source create는 새 빈 폴더만 사용한다. reopen은 같은 모듈·시험 경로에서 새 프로세스로 실행한다. source shipping 검사는 `shipping_entry.py`를 사용한다. `QT_SCALE_FACTOR=1`과2는 별도 시험 경로로 실행한다. 검사기는 명시한 시험 루트 밖SQLite연결을 거부하고 시작 프로그램 설정은 시험 대역으로 처리한다. Windows 접근 제한으로 재검증이 필요하더라도 제품 보안 설정·클립보드 보호를 해제하지 않는다.

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.26-closing-preview -Modules menu
./scripts/build-modules.ps1 -Name ShippingHelper-3.50-closing-preview -Modules shipping
./scripts/verify-closing.ps1 -Release releases/Workdori-0.2.26-closing-preview
./scripts/verify-closing.ps1 -Release releases/ShippingHelper-3.50-closing-preview
./scripts/verify-workspace.ps1 -Release releases/Workdori-0.2.26-closing-preview
```

빌드 대상 이름이 이미 있으면 새 이름으로 실행하며 이전 배포를 덮어쓰지 않는다. 실제EXE검사는 개발Python/PATH없이Qt100/200·다크/라이트·640px/넓은 창과 독립 프로세스 재실행을 확인한다. EXE해시와 현재 빌드 소스를 함께 대조한다. 전체 독립 라이브러리 검사를 반복했다는 의미가 아니다. 실제 인쇄·파일 내보내기·회사 양식 검증은 이번 기능에 포함하지 않는다.

최종 결과와 초기 실패·미검증 범위는 [구현·검증 보고](CLOSING-PREVIEW-0.2.26.md), 공유 가능한 집계는 [합성 QA 요약](qa/CLOSING-0.2.26-summary.json)에 남긴다. 마지막 검사 스크립트가 `build.json`의 단일 범위를 갱신하므로 배포의 `verification-results.json`에서도 조회 검사와 기존 통합 검사를 각각 확인한다. 수정하지 않은 독립 라이브러리 전체 검사나 runtime 제외 사례까지 통과했다고 해석하지 않는다.
