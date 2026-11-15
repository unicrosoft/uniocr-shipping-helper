# 업무돌이 0.2.20 / 출고도우미 3.48 — 승인한 3열 UI

기존 Windows Python 3.12 x64 가상환경·잠금 의존성·로컬 OCR 모델을 사용한다. 새 모델과 의존성을 설치하지 않는다. 실제 업무 DB·기존 업무일지 DB·개인 설정은 검사 입력으로 사용하지 않는다. GUI 검사는 순서대로 실행한다. 라이브러리 전체 검사는 이번 UI 변경의 검증 범위가 아니다.

## 관련 자동 검사

```powershell
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/dashboard/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --ignore=modules/runtime/tests/test_actual_modules.py -k 'not factory_failure' -q
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_information_ui.py src/uni_ocr/tests/test_compact_shipping.py src/uni_ocr/tests/test_shipping_readability.py src/uni_ocr/tests/test_preparation_filter.py -q
```

기존 레이아웃 검사 중 단일 상세 스크롤·46px 제목·40:60 분할·품목 기본 펼침은 승인한 3열·56px 제목·세부 품목 기본 접힘에 맞춰 검사 대상을 변경한다. 체크리스트 완료·해제·해당 없음·저장 실패, 원문/품목/이력 보존, 기존 날짜/카드/필터 판정은 계속 검사한다. 좁은 창에서는 선택 상자와 상세/업무 처리 화면을 통해 같은 조작에 접근하는지 확인한다.

실제 OCR 회귀를 별도로 실행하려면 다음 명령을 사용한다. 이번 작업에서 실제 인식은 성공했지만 복사 완료 알림 대기 단계가 실패했다. 아래 검사와 전체 OCR/클립보드 회귀가 통과했다고 간주하면 안 된다.

```powershell
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_actual_modules.py -k real_worker -x -q
```

## 실제 소스 화면

출력 폴더는 존재하지 않는 새 경로를 지정한다. 검사기는 그 폴더 안에만 SQLite 연결을 허용하는 감사 훅과 합성 출고·합성 증빙을 사용한다. 자동 시작 저장소와 중복 실행 가드는 시험 대역이며 트레이는 사용하지 않는다.

```powershell
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-three-column .local/three-column-source-100
$env:QT_SCALE_FACTOR='2'
try {
    .venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-three-column .local/three-column-source-200
} finally { Remove-Item Env:QT_SCALE_FACTOR -ErrorAction SilentlyContinue }
```

`result.json`의 성공 여부·각 확인 결과를 먼저 읽는다. 캡처는 실제 제품 창의 `QWidget.grab()` 결과다. 기본 5개 업무·배송 확인 접근, 긴 주소/특이사항, 세부 품목·메모·이력 펼침, 독립 스크롤, 노란 경고·회색 완료, 기존 제이엘/증빙 버튼 경로, 모듈 이동과 합성 DB 재개방을 검사한다. 증빙 완료 예시는 사용자가 직접 확인한 상태를 합성 자료로 준비한 것이며 OCR 자동 승인이나 자동 완료 성공 사례가 아니다.

## 별도 EXE 빌드 및 집중 검증

기존 배포 폴더가 있으면 새로운 이름으로 빌드한다. 빌드는 모델 지문·환경과 소스 지문을 보관한다. 각 EXE 검사는 Python 환경변수와 개발환경 PATH를 제거한 별도 프로세스에서 수행한다.

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.20-three-column-release -Modules menu
./scripts/verify-three-column.ps1 -Release releases/Workdori-0.2.20-three-column-release
./scripts/build-modules.ps1 -Name ShippingHelper-3.48-three-column-release -Modules shipping
./scripts/verify-three-column.ps1 -Release releases/ShippingHelper-3.48-three-column-release
```

집중 검사 통과 시 `build.json`의 `verification_scope`에 UI 검증 범위를 명시한다. 전체 OCR/클립보드/전역 단축키/트레이 회귀를 통과했다는 의미가 아니다. Qt 200%는 `QT_SCALE_FACTOR=2`이며 실제 Windows 혼합 DPI 모니터 이동이나 다른 PC 검증을 대신하지 않는다. 1920×1080 캡처는 제목/작업 표시줄을 제외한 전체 화면이며 일반 창·640×480도 별도로 확인한다.

## 사용자 동선

넓은 창에서는 왼쪽 출고 목록 → 가운데 특이사항·출고 정보·화물 요약 → 오른쪽 업무 처리를 사용한다. 가운데 품목/메모를 펼쳐도 오른쪽 체크리스트는 움직이지 않는다. 좁은 창에서는 같은 출고를 선택한 뒤 ‘출고 상세 / 업무 처리’를 전환한다. 배송·수령 확인은 기존 확인창에서 직접 승인하며 증빙·전표·배차는 별도다. 과거 9개 또는 사용자 추가 업무는 삭제하지 않고 업무 패널에서 스크롤한다.

실행 전 이전 버전의 필요한 입력을 저장하고 트레이의 ‘완전 종료’로 닫는다. 기존 중복 실행 방지 때문에 이전 창이 다시 표시될 수 있다. 기존 저장 위치·DB7·백업/복원·업무일지 저장 방식은 유지한다.
