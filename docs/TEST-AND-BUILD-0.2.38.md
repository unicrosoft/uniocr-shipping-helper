# 업무돌이 0.2.38 / 출고도우미 코드 3.56 — 검사·빌드

실제 업무 DB·원문·개인 설정을 사용하지 않는다. 기존 모델·공통 글꼴/아이콘은 그대로 둔다.
이 문서는 개발 재현 안내이며 일반 사용은 배포 폴더의 사용안내를 따른다.

## 의존성 준비와 오프라인 설치

사용자가 승인한 한 번의 패키지 준비 후 다음 로컬 설치를 사용했다.

```powershell
.venv/Scripts/python.exe -m pip install --no-index --find-links=.local/catalog-wheels openpyxl==3.1.5 et-xmlfile==2.0.0 defusedxml==0.7.1
.venv/Scripts/python.exe scripts/check_environment.py .local/catalog-environment.json
.venv/Scripts/python.exe -m pip check
```

공식 배포 파일과 대조한 wheel SHA-256:

| 패키지 | SHA-256 |
| --- | --- |
| openpyxl3.1.5 | `5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2` |
| et-xmlfile2.0.0 | `7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa` |
| defusedxml0.7.1 | `a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61` |

`requirements-lock.txt`/`requirements-min.txt`의41개 의존성 버전을 확인했다. 실제 문서 처리·검사는
SQLite 경로와 네트워크 접근을 제한한 시험 실행기를 사용한다. 준비 wheel·가상환경·모델은 Git 대상이 아니다.

## 독립 저장 계층

```powershell
.venv/Scripts/python.exe -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests/test_catalog_data.py libraries/uni-data/tests/test_reference_data.py libraries/uni-data/tests/test_restore_file_access.py -q
```

Qt·GUI·OCR 엔진 import를 금지한 검사다. 제품/적재/현재 가격, 정확한 십진 값,0/빈 값,
중지/이력, 실제 관련 값만 비교하는 가격 근거, DB8→9 백업/실패 롤백, DB8 복원 시 가격 보존과
없는 거래처 경고, 원래 출고 보존, 실제 Windows 파일 접근 거부/복원/별도 프로세스를 포함한다.

## 해당 모듈과 기존 경로

```powershell
.venv/Scripts/python.exe scripts/qa_integration.py catalog
.venv/Scripts/python.exe scripts/qa_integration.py reference
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
.venv/Scripts/python.exe scripts/qa_integration.py core
```

기본은 Windows이고, 화면을 쓰지 않는 대조 검사는 `QA_PLATFORM=offscreen`으로 구분한다.
GUI 검사는 순차 실행한다. 경로가 서로 다른 비GUI 검사는 독립 실행할 수 있다.
검사기의 실행 폴더는 시각+무작위 접미사로 분리한다. 동시 시작 때 Windows 시각이 같은 값이어서
폴더가 충돌한 착수 전 미실행을 재현한 뒤 접미사를 추가했다. 제품의 시간·저장 정책은 바꾸지 않았다.

Excel은 합성 workbook만 생성한다. 원본 보존·수식/공란/병합·헤더/열·직접 대상·선택 행 반영,
중복/원자성·저장 실패·닫기 보호·긴 입력·소수 정밀도·체크박스와 선택/Space 구분을 검사한다.
검사 수준을 낮추기 위해 수식·저장 실패·복원 실패 경로를 제거하지 않는다.

## 실제 EXE 빌드와 검증

기존 배포 폴더를 덮어쓰지 않는다. PowerShell 실행 정책을 바꾸지 않고 기존 PyInstaller 절차를 직접 실행한다.

```powershell
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.38-catalog-db9-final2
.venv/Scripts/python.exe scripts/verify_integration_exe.py 'releases/Workdori-0.2.38-catalog-db9-final2/업무돌이-0.2.38.exe' catalog workspace jl request destination proof-queue journal calendar backup closing module reference
```

빌드 폴더가 이미 있으면 새 이름을 사용한다. 최초 `...-final` 폴더는 가격 근거 최소화 전 후보이며
미검증 상태로 보존했다. 전달 대상은 `...-final2`다.

검증기는 매 경로마다 새 시험 DB·설정·이미지를 사용한다. EXE 실행 시 PATH에서 Python을 빼고
PYTHONHOME/PYTHONPATH도 제거한다. 현재 PC의 frozen 실행 검증이며, Python이 설치되지 않은
별도 클린 PC에서 확인했다는 뜻은 아니다.

Qt200%는 별도 빈 시험 폴더에 `QT_SCALE_FACTOR=2`를 지정해 같은 EXE의
`--verify-catalog <시험 폴더> --review-phase create`, 이어서 `reopen`을 실행한다.
Windows 화면 배율 자체를 변경하지 않는다. 저장/반영 버튼의 클라이언트 내 위치·화면 높이,
최소 한 행의 표시와 열 연결 수동 접기 후 값 보존을 함께 검사한다.

Qt200% 검사는 임시 명령 실행기로 검증 모드만 호출했다. 일반 시험용 실행기는 이번 배포에 포함하지 않는다.
일반 EXE는 기존 자료 연결 설정을 따르며, 개발 검증의 모든 DB·설정 경로는 별도 시험 폴더로 명시한다.

## 결과 해석

- 초기 전체 코어1853건은1852통과/1실패였다. 실패는 이전3.55 버전을 고정한 표시 검사다.
  실제 새3.56/리소스 일치 기준으로 수정했고 해당 검사 포함 관련194건은 통과했다.
  이후 정밀도·긴 입력·가격 비교 근거 보완은 해당 범위와 최종 EXE에서 검사하며, 이전 전체 코어를
  최종 소스 전체 재실행 결과로 바꿔 기재하지 않는다.
- 이전 전체 라이브러리 시도는88통과/3실패였다. 세 복원 검사가 현재 DB를 여전히7로 기대한
  착수 초기 단정문 실패다. 실제 파일 잠금/해시/복원 검증은 유지하고 현재9 기대값으로 갱신한 뒤
  관련 독립37건을 통과했다. 전체 라이브러리 검사를 다시 반복하지 않았다.
- 과거 백업 원래 버전의 검사는 그대로다. DB8 백업이9였다고 바꾸지 않는다.
- 통과한 기능 검사와 RPC 등 Windows 진단 유무를 별도로 기록한다. 최초 RPC 원인은 미확정이다.
- 최종 실행별 집계는 [정제 결과](qa/CATALOG-DB9-0.2.38-summary.json), 범위/파일/호환성은
  [DB9 구현 보고](CATALOG-DB9-IMPLEMENTATION.md)를 참고한다.

## 남은 범위

실제 업무 DB 전환·실무 데이터 대조, 다른 PC·Python 미설치 클린 PC, Windows 자체125/150/200%와
혼합 DPI, 실제 IME 장기 입력, 대용량/다년 이력 성능·장기 운용은 미검증이다.
출고 품목 연결·당시 단가/금액 보존·계산값 정정은 [다음 저장 설계 경계](CATALOG-STEP3-BOUNDARY.md)에 남긴다.
