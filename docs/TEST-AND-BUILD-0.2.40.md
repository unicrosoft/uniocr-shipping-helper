# 업무돌이0.2.40 / 출고 코드3.58 / DB11 시험·빌드

실제 업무 DB·원문·개인 설정을 사용하지 않는다. 아래 검사기는 새 `.local` 폴더와 합성 자료를 만들고,
외부 DB/자동 실행 설정 쓰기·네트워크를 막는다. UI 검사는 일반 사용자 Windows 문맥에서 실행하며 관리자 권한을 요구하지 않는다.
제한 AppContainer에서의 OLE/단축키/RPC 결과는 실제 일반 사용자 실행과 구분한다.

## 독립 저장 검사

```powershell
$env:PYTHONPATH='libraries/uni-data/src;libraries/uniocr/src'
.venv/Scripts/python.exe -m pytest libraries/uni-data/tests -q --basetemp=.local/pallet-library-NEW
```

`Database(path,create=True)`/`upgrade=True`는 명시적으로 지정한 시험 경로에만 사용한다.
새 `test_pallets.py`는 기초0/미등록·미정 입력·정확한 정수·같은 일자 합산·소급 음수·정정/취소·동시 저장·중지 계정 회수·원본 불변·이력·중복 작업·DB10 전환/실패·신구 복원·별도 프로세스 확인을 포함한다.

## 화면과 관련 회귀

```powershell
$env:QA_PLATFORM='windows'
.venv/Scripts/python.exe scripts/qa_integration.py pallets
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
$env:QA_PLATFORM='offscreen'
.venv/Scripts/python.exe scripts/qa_integration.py reference
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
```

실제 결과 JSON의 통과/실패/미실행/소스 불변/진단 코드를 별도로 확인한다. offscreen은 실제 Windows 화면 검사로 세지 않는다.
기존 OCR 좁은창 실패를 재현할 때만 `PYTEST_ADDOPTS=-k test_review_balanced_source_fixed_save_notes_and_manual_source_focus`를 사용한다.
이후 전체 검사에는 해당 환경변수를 제거한다. 이 선택 검사로 전체 검사를 대체하거나 실패를 숨기지 않는다.

## 새 폴더 빌드

```powershell
.venv/Scripts/python.exe scripts/check_environment.py .local/environment-NEW.json
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.40-NEW
```

기존 폴더 이름은 재사용하지 않는다. 기존41개 의존성과2개 로컬 모델의 지문을 확인한다.
모델·엔진·패키지를 새로 설치하거나 외부 문서를 보내지 않는다. 단독 EXE는 덮어쓰지 않는다.

## 실제 EXE 업무 흐름/백업/재실행

```powershell
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.40-NEW/업무돌이-0.2.40.exe pallets
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.40-NEW/업무돌이-0.2.40.exe pallets
```

`pallets`는 실제 통합 메뉴·편집창·출고/전표 선택·저장 확인·검수/실제 확인·미저장 유지·작은 창 스크롤·원본 지문을 검사한다.
프로그램 연결을 닫은 뒤 같은 frozen 코드의 통합 백업/중간 실패/되돌리기/실제 복원을 실행하고, 별도 EXE 프로세스에서 저장값을 대조한다.
백업 파일 생성만으로 복원 성공을 기록하지 않는다. 반환된 복원 전 보관본/원본 archive도 확인한다.
검사 환경 PATH에서 Python을 제외하지만 다른 Python 미설치 PC에서 실제 실행했다는 뜻은 아니다.

기존 `workspace jl request destination proof-queue journal calendar backup closing module calculation` 흐름은 필요한 범위로 같은 실행기에 지정한다.
실제 OCR·저장/복사·기존 달력 색상/반복·업무일지·복원과 진단을 구분한다. 실제 프린터/메신저/전송은 수행하지 않는다.

## 보존/정리

최종 소스 manifest와 빌드 manifest를 대조한다. 이전 EXE 지문도 비교한다.
원시 결과·시험 DB·합성 문서·설정·캡처는 `.local`/`output`에만 두고 Git에 넣지 않는다.
배포 EXE·모델·ZIP도 Git 대상이 아니다. 문서에는 정제한 결과/제한만 남긴다.


## 이번 최종 배포의 실제 검사 기록

최종 파일은 `releases/Workdori-0.2.40-db11/업무돌이-0.2.40.exe`이다.
Qt100% 실행은 아래14범위를 명시했다(24프로세스/1,069확인 통과).

```powershell
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.40-db11/업무돌이-0.2.40.exe pallets calculation reference catalog workspace jl request destination proof-queue journal calendar backup closing module
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.40-db11/업무돌이-0.2.40.exe pallets
```

Qt200%는 AJ/KPP 2프로세스/66확인 통과다. 시험 결과와 상속된 OCR 좁은창 실패를 [구현 보고서](PALLET-DB11-IMPLEMENTATION.md)·[정제 요약](qa/PALLET-DB11-summary.json)에 구분했다. 위 명령을 다시 실행할 때에는 같은 Windows 세션에서 기존 시험 실행이 끝났는지 먼저 확인한다.
