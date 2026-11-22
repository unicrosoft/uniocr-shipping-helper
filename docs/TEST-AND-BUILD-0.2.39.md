# 업무돌이 0.2.39 / 출고 소스 3.57 / DB10 — 재현 절차

합성 자료와 명시적인 시험 저장소만 사용한다. 일반 EXE 직접 실행은 기존 자료 연결을 따르므로 개발 검증에 사용하지 않는다.
새 패키지/모델 설치나 네트워크 접근은 필요하지 않다. 기존 글꼴·아이콘·OCR 모델을 유지한다.

## 독립 저장·전환·실패·재실행

```powershell
.venv/Scripts/python.exe -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests -q --basetemp=.local/db10-library-new
```

Qt/엔진 import를 금지한 기존 독립 계층 전체 검사다. DB10 스냅샷, 큰 십진 합계,
당시 값/수기값, source revision 충돌, 행 키/휴지통, 잘못된 자료·저장 실패, DB9 전환 전 백업,
전환 실패 rollback, DB10 및 옛 DB9 SQLite 복원, 별도 프로세스 재실행을 포함한다.

## 실제 입력창 및 백업 모듈

```powershell
.venv/Scripts/python.exe scripts/qa_integration.py calculation
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
```

실행기는 LOCALAPPDATA/APPDATA/TEMP와 DB 경로를 매 실행 별도 폴더로 제한하고 네트워크 및 개인 설정 쓰기를 차단한다.
입력창은 후보/계산/최종 저장 분리, 선택 취소, 제거 취소, 미저장 보호, 저장 실패,
수량/거래처 변경, 긴 메모, 기존 추천 신호 및 OCR 창 크기 보호를 검사한다.
백업은 실제 증빙 bytes·계산·수기값·일지·달력 회차 상태·옛 DB9/8/7·복원 전 전체 보관·실패 되돌리기를 대조한다.

## 빌드

기존 폴더를 덮어쓰지 않는 새 이름을 사용한다. PowerShell 실행 정책을 바꾸지 않는다.

```powershell
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.39-calculation-db10-final8
```

이미 존재하면 새 폴더 이름을 사용해야 한다. 초기 `...db10` 및 `final2`~`final7`은
검사 중 보완 전 후보로 보존하며 전달 대상과 구분한다. `source.json`은 빌드 시점의 파일 해시다.

## 실제 EXE 신규 기능

```powershell
.venv/Scripts/python.exe scripts/verify_integration_exe.py 'releases/Workdori-0.2.39-calculation-db10-final8/업무돌이-0.2.39.exe' calculation
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py 'releases/Workdori-0.2.39-calculation-db10-final8/업무돌이-0.2.39.exe' calculation
Remove-Item Env:QA_QT_SCALE
```

각각 새 시험 DB에 생성/저장/전체 백업/실제 복원/부분 복원 실패 되돌리기 후,
별도 EXE 프로세스로 다시 열어 당시 적용값·현재 가격·수기 금액·이력을 대조한다.
제품 선택·행 확인·최종 저장 버튼, 200%의 실제 선택 행/하단 버튼 도달 가능 여부를 검사하고 client 캡처를 남긴다.
Qt200%는 Qt 배율 모의 검사이며 Windows 자체 배율이나 다른 모니터 검증을 뜻하지 않는다.

## 기존 통합 흐름

```powershell
.venv/Scripts/python.exe scripts/verify_integration_exe.py 'releases/Workdori-0.2.39-calculation-db10-final8/업무돌이-0.2.39.exe' catalog workspace jl request destination proof-queue journal calendar backup closing module reference
```

기존 실행기는 첫 실패에서 종료하며 실패를 통과로 바꾸지 않는다. 다른 모듈을 계속 확인하려면
같은 명령의 마지막 대상 이름을 하나씩 지정하여 별도 실행한다. GUI 검사는 순차 실행한다.
실패/중단/미실행 및 다른 빌드에서 실행한 결과를 합쳐 최종 EXE 전체 통과라고 보고하지 않는다.
현재 알려진 원문/요청문 복사·트레이/단축키 실패는 별도 비교 대상으로 남긴다.

frozen 검사는 실행 PATH에서 Python을 빼며 PYTHONHOME/PYTHONPATH도 제거한다.
이는 Python이 설치되지 않은 별도 클린 PC에서 검증했다는 의미가 아니다.
작업 폴더 전체 코어 시도 및 Windows 진단은 구현 보고와 정제 결과에 구분한다.

## 2026-11-22 후속 조사

이 문서의 최초 실패 기록은 당시 결과로 보존한다. 동일 EXE의 일반 사용자 환경 재검증과 최소 Qt권한 대조는 [복사·단축키·RPC 후속 조사](NATIVE-COPY-HOTKEY-RPC-0.2.39.md)를 참조한다. 제품 코드는 변경하지 않았으며 전체 코어 전수/과거 비정상 종료 원인 해결을 뜻하지 않는다.
