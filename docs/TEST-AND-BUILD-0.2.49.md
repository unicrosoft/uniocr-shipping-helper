# 업무돌이 0.2.49 / 출고도우미 3.67 — 검사·빌드·포장 절차

2026-11-24. 이 문서는 앞선 실제 결과와 재현 절차를 구분한다. 게시 준비에서는 제품 코드 수정·새 EXE 빌드·전체 회귀 재실행을 하지 않는다. 실제 결과는 [통합·ZIP 기록](REQUIRED-DRAFT-STEP10-RELEASE.md)과 [정제 집계](qa/REQUIRED-DRAFT-STEP10-summary.json)에 있다.

## 다른 PC 수동 확인 세트 재현

일반 사용자는 ZIP을 풀어 `시험용으로 실행.cmd`와 `점검표.html`만 열면 된다. 아래 명령은 준비 도구용이며 사용자 PC에 Python을 요구하는 사용 절차가 아니다. 기존 실사용 ZIP/EXE와 검증된 파일 목록을 읽고 새 `.local/manual-kit-049-시각`에 합성 DB·이미지·PDF·기준값·41항목 점검표를 만든다. 제품 코드는 수정하지 않는다.

```powershell
.venv/Scripts/python.exe scripts/prepare_manual_check_049.py
.venv/Scripts/python.exe scripts/verify_manual_check_049.py
node scripts/test_manual_check_049.cjs
.venv/Scripts/python.exe scripts/package_manual_check_049.py
```

실행기는 `scripts/manual_check_049_launcher.txt`에서 생성한다. 기존 보안 정책을 우회하거나 관리자 권한을 요구하지 않는다. 새 ZIP은 생성 실패/중단 시 `.partial` 상태이고 CRC·경로·파일 지문 검증 후에만 확정한다. 이미 사용한 시험 저장소를 초기화하거나 이전 ZIP을 덮어쓰지 않는다.

준비 검사 결과는 [수동 확인 세트 정제 기록](qa/MANUAL-CHECK-0.2.49-summary.json)으로 구분한다. 실행 경계10개 및 CMD경계는 대역 검사이고 연결 경로2개는 미실행이다. 점검표는 Node DOM대역으로 논리·TXT 내용을 확인했다. 실제 GUI41단계·실제 브라우저 다운로드·다른 물리PC/실제 Python 미설치 클린PC 확인을 통과로 합산하지 않는다. 백업·임시본은 경로에 묶이므로 개발PC 생성본을 배포하지 않고 시험PC에서 직접 만든 B0로 같은 위치에 복원하게 한다.

## 준비와 데이터 경계

- Windows x64, 기존 `.venv`와 잠금 의존성41개 및 동일한 로컬 OCR 모델2개를 사용한다. 개발환경·모델 가중치는 저장소에 올리지 않는다. 모델이 없으면 기존 모델 준비 절차와 해시를 확인하며, 검사를 위해 모델을 바꾸거나 실제 문서를 전송하지 않는다.
- 출고13 / 업무일지1 / 달력2 유지. 임시 파일은 소유별 초기1이고 출고의 연결 전 장소/단가 사본 첫 저장 때 검증된 백업 후2로 전환한다. 새 백업 묶음2·이전 백업1 호환이다.
- 아래 검사기는 고유 `.local` 시험 폴더·명시적 DB/설정 경로·합성 자료를 사용한다. 실제 DB/원문/개인 설정을 인수로 넣지 않는다. SQLite 경로 및 외부 연결을 제한한다.
- **Windows에서 검사 명령은 하나씩 실행한다.** 화면 없는 Qt에서도 전역 단축키를 쓰는 검사는 다른 검사와 경합할 수 있다. Qt 배율은 물리 Windows 배율과 다르다.

## 소스 검사

```powershell
.venv/Scripts/python.exe scripts/qa_integration.py core
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
.venv/Scripts/python.exe scripts/qa_integration.py module:journal
.venv/Scripts/python.exe scripts/qa_integration.py module:calendar
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
.venv/Scripts/python.exe scripts/qa_integration.py module:backups
```

실제 최초 결과는 각각 2052통과/32실패, 172통과/2실패/1미실행, 71통과, 149통과, 161통과/1실패, 46통과였다. 오래된 버전·DB 기대값과 명시적 전환 승인·메뉴·필수 설명 툴팁을 보완한 뒤 실패 항목과 오류 주입39건, 통합 화면2건, 실제 Windows 캡처1건을 별도 재검사해 통과했다. 전체2084건을 수정 후 다시 반복한 결과가 아니다. 백업 실패1건은 독립 시험 폴더3곳에서 각각 통과했다. 최초 실패의 정확한 원인은 별도로 남긴다.

단계별 좁은 검사는 공개한 실행기로 재현할 수 있다. 선택한 범위는 각각 새로운 시험 폴더에 실행하며 종료코드·JUnit 결과를 확인한다.

```powershell
.venv/Scripts/python.exe scripts/qa_draft_workflows.py step6-storage step6-ui step6-backup-observed
.venv/Scripts/python.exe scripts/qa_draft_workflows.py step7-native100 step7-native200
.venv/Scripts/python.exe scripts/qa_draft_workflows.py step8-native100 step8-native200
.venv/Scripts/python.exe scripts/qa_draft_workflows.py step9-native100 step9-native200
```

위 명령은 재현 예시이며 이번 게시 때 새로 실행했다는 의미가 아니다. 최초 실패 기록·별도 재검사 경로는 정제 집계를 기준으로 확인한다. 원시 로그·시험 DB·생성 화면은 로컬에만 둔다. 이전 작업용 `.local` 실행기는 공유하지 않으며 그것이 있어야 정상 기능을 쓸 수 있는 구조도 아니다.

## 별도 폴더 빌드

```powershell
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.49-new-verification-build
```

존재하는 배포 폴더를 지정하면 중단한다. 의존성/모델 확인 → 소스 지문 기록 → 기존 `Modules.spec`의 통합 빌드 → EXE/안내/라이선스 생성 순서다. 검증 전 `build.json`의 `verified=false`를 성공으로 바꾸지 않는다. PowerShell 실행 정책·실제 설정·시작 등록은 바꾸지 않는다.

실제 최종 폴더는 `releases/Workdori-0.2.49-draft-workflows-r2`다. 첫 후보는 업무일지의 예전 “빈 본문이면 저장 버튼 비활성” 검사에서 중단했다. 날짜만 있는 입력을 임시 보관하는 승인 규칙과 빈 정식 기록 차단을 함께 검사하도록 **QA만** 보완해 r2로 다시 빌드했다. 첫 후보와 기존 배포본은 보존했다.

## 실제 최종 EXE 검사

```powershell
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.49-draft-workflows-r2/업무돌이-0.2.49.exe module workspace request review destination jl proof-queue journal calendar backup reference catalog calculation pallets movements sales closing monthly-closing annual-closing customer-ledger

$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.49-draft-workflows-r2/업무돌이-0.2.49.exe workspace review destination jl proof-queue journal calendar backup module
```

실제 결과는 Qt100% **20범위/36단계/1597점검**, Qt200% **9범위/15단계/1017점검** 통과다. 모든 단계는 실제 frozen EXE·종료0이다. 외부 Python 경로를 제외했지만 개발 PC에 Python이 설치돼 있어 클린 PC 검증이 아니다.

`backup`은 실제 승인창 → 정상 종료 → 닫힌 저장 계층에서 복원 → 새 프로세스 검증 → 복원 전 상태로 복귀 → 다시 새 프로세스 검증의3단계다. 정상 DB3개와 임시 파일3개를 덤프로 대조하고 원문/증빙/수기값/이력·7종 사본을 확인한다. 저장된 설정도 복원/복귀하며 미저장 입력은 별도로 보호한다. `journal`은 날짜만 있는 입력이 정상 기록을 만들지 않고 임시 사본에만 저장되는지 포함한다.

달력 배치 평가는 기능 점검과 별개다. 100%는 통과22/비적용2, 200%는 통과20/비적용4, 두 경우 실패·공간 제약·미실행0이다. 작은 창의 좌우 배치에는 세로60:40이 적용되지 않는다. 비적용을 비율 통과로 세지 않는다.

## 실사용 ZIP 구성·검사

검증한 동일 EXE, 본체 라이선스, 기존 제3자 라이선스107파일과 시작/호환성/배포 안내만 허용 목록으로 복사했다. 실제112파일이며 DB·원문·증빙·개인 설정·시험 자료·로그/캡처·소스·느슨한 모델은 없다. 실행 환경과 기존 모델은 EXE 내장분이다.

새 폴더/새 ZIP 이름을 사용하고 임시 ZIP에 작성한 뒤 CRC·중복/경로/연결 파일 여부를 검사한다. 새 폴더로 추출해 **모든 파일의 SHA-256**을 원래 허용 목록과 대조하고, 같은 EXE를 별도 합성 프로필로 실행한다. 기존 배포본도 파일 지문을 다시 확인한다. 검증 완료 전 이전 배포를 삭제하거나 덮어쓰지 않는다.

실제 해제본은 네 모듈 및 백업 create/reopen/returned의 **4단계/223점검 통과**였다. 실행 후 배포 폴더·추출본112파일 모두 지문이 같았다. 검사 실행기 첫 경로 누락은 앱 시작 전 미실행이며 실행기 보완 후 실제4단계를 실행했다. 제품/EXE/ZIP 수정으로 처리하지 않았다. 해당 작업용 포장 실행기는 로컬 산출물이고 Git에는 포장 결과·검사 원칙과 재현 가능한 소스/EXE 검사기를 보관한다.

## 남은 제한

다른 물리 PC·Python 미설치 클린 PC·실제 Windows 배율/혼합 모니터·실제 재부팅 자동 실행·Windows 고유 파일 선택기·한국어 IME 전 과정·장기 실무/대량 동시 수정은 미검증이다. 640px 업무일지 목록·탭은 협소해 일부 문구 생략/탭 스크롤이 필요하다. RPC/과거 화면 없는 Qt 종료 예외와 간헐적 접근 거부의 정확한 최초 원인은 미확정이다. 재검사 통과를 원인 해결로 바꾸지 않는다. 실제 업무 DB 전환/복원을 검증했다고 표현하지 않는다.
