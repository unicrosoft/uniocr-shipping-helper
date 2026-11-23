# 업무돌이0.2.46 / 출고3.64 — KPP 출납 테스트·빌드

2026-11-23. 현재 개발 환경/기존 로컬 모델을 사용한다. 실제 업무DB·원문·개인 설정을 인수로 넘기지 않는다. 새 시험 폴더를 사용하고 기존 배포본은 덮어쓰지 않는다. 이 게시 작업에서는 아래 전체 검사를 다시 실행하거나 새 EXE를 만들지 않았다. 실제 앞선 결과와 미검증은 [구현 보고서](KPP-MOVEMENT-IMPLEMENTATION-0.2.46.md) 및 [게시 기록](GIT-PUBLISH-0.2.46.md)에 구분한다.

## 단독 데이터와 합성 UI/백업

저장 계층은 Qt/OCR 실행 없이 테스트할 수 있다. 하위 프로세스도 같은 로컬 라이브러리를 읽게 두 경로를 지정한다. 임시 환경값은 해당 셸에서만 적용한다.

```powershell
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = (Resolve-Path libraries/uni-data/src).Path + ';' + (Resolve-Path libraries/uniocr/src).Path
    .venv/Scripts/python.exe -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests -q --basetemp=.local/kpp13-data-new --junitxml=.local/kpp13-data-new.xml
} finally {
    $env:PYTHONPATH = $previousPythonPath
}
```

앞선 실제 실행은 172통과이며 신규 출납19건을 포함한다. 위의 새 시험 폴더 이름은 재현 예시다. 명령을 적었다는 사실 자체가 실행 결과는 아니다.

```powershell
$env:QA_PLATFORM='offscreen'
.venv/Scripts/python.exe scripts/qa_integration.py movements
.venv/Scripts/python.exe scripts/qa_integration.py pallets
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
```

검사기는 `.local/integration-qa`의 고유 프로필과 DB/네트워크/설정 접근 경계를 사용한다. 제품 판정이나 실제 자료의 보호를 완화하지 않는다.

추가 전환 보관 검사:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest -c modules/common-backup/pytest.ini modules/common-backup/tests/test_movement_backup.py::test_explicit_app_upgrade_has_full_and_sqlite_prebackups -q --basetemp=.local/kpp13-preupgrade-new
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_settings_backup_design.py -q --basetemp=.local/kpp13-approval-new --junitxml=.local/kpp13-approval-new.xml
```

기존/신규 백업133통과, 전환 전 보관 추가1통과, 설정/백업 UI19통과다. 실행 구조의 최초143통과/4실패/1건너뜀과 실패 범위17재검증 통과를 전체148건 재실행으로 혼동하지 않는다. 건너뛴1건은 실제 Windows 캡처를 요구하는 기존 검사다.

## 별도 폴더 빌드

```powershell
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.46-kpp-new-build
```

이름이 이미 존재하면 중단한다. 잠긴 의존성과 기존 모델을 검사하고 `source.json`, `build.json`, EXE·안내·라이선스를 새 폴더에 만든다. PowerShell 실행 정책이나 시스템 권한을 변경하지 않는다. 기존 모델/제품 버전/백업 형식을 임의 변경하지 않는다. 이번 실제 최종 폴더는 `Workdori-0.2.46-kpp-movements-final`이다.

## 실제 Windows EXE 흐름

네이티브 검사는 다른 네이티브 검사와 **직렬 실행**한다. 새 실행마다 별도 합성 프로필을 만들고 완료된 create를 같은 범위의 별도 reopen 프로세스에서 확인한다. EXE는 Python을 PATH에서 제외해 실행하지만 다른PC/클린PC 검증을 대체하지 않는다.

```powershell
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.46-kpp-movements-final/업무돌이-0.2.46.exe movements backup workspace pallets module

$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.46-kpp-movements-final/업무돌이-0.2.46.exe movements backup
```

실제 결과: 최종100% 5범위/9단계/345항목, 최종200% 2범위/5단계/92항목 통과. 저장·정정·취소·전체 이력·미저장 메모·DB/첨부/일지/달력 대조·실제 복원·복원전 돌아가기·재실행을 포함한다. 긴 승인창은 실제 화면 경계와 버튼 위치를 확인한다. 자동 버튼 클릭 성공만으로 가독성 통과를 판정하지 않는다.

처음19범위/1,383항목이 통과한 EXE는 이후200% 승인창 크기 문제를 발견한 **1차 빌드**다. 최종 폴더의345/92와 구분하며 전 범위를 새 EXE에서 다시 반복했다고 보고하지 않는다. 보고서의 각 프로브 항목 수·배율 반복·pytest 건수는 고유 기능 수로 합산하지 않는다.

구0.2.45의 DB13 거부 검사에는 미처리 예외 창과90초 시간 초과가 있었다. DB13 거부와 합성 사본 지문 동일만 확인했으며 정상 종료는 미검증이다. 기존 EXE를 바꾸거나 실제 DB로 재현하지 않는다. RPC 원인·과거 캡처 원인 미확정, 다른PC·실제DPI·장기/대량 미검증도 유지한다.
