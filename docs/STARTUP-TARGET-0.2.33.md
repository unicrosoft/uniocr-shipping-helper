# 업무돌이 0.2.33 — 로그인 자동 실행 대상 확인·저장 보완

2026-11-18. 사용자 승인 기준은 **설정 저장 시 업무돌이로 전환**이다. 앱 실행이나 설정 취소만으로 기존 자동 실행을 바꾸지 않는다. 실제 업무 DB·원문·개인 설정을 개발 자료로 사용하지 않았다.

## 조사 결과와 변경

1. 기존 공통 시작 등록은 Run 값 이름 `UniOCR`을 사용하며, 등록의 존재를 켜짐으로 표시했다. 등록된 EXE가 구형 UniOCR인지 현재 업무돌이인지 설정창에서 구분하지 않았다. Windows가 실행하는 대상은 값 이름이 아니라 저장된 명령이다. 호환성을 위해 공유 값 이름·기존 두 인수 명령 형식은 유지한다.
2. 현재 EXE로 명령을 갱신하는 동작 자체는 기존에도 있었다. 다만 같은 설정 저장 과정에서 캡처 단축키 재등록이 실패하면 자동 실행 전환도 차단됐다. 이 경로를 통제된 실패로 재현했다.
3. 이제 설정에 **현재 등록 파일 / 저장 후 실행 프로그램**을 나누어 표시하고, 전체 경로는 툴팁으로 제공한다. 다른 EXE가 등록되어 있으면 켜고 저장할 때 현재 업무돌이로 전환된다고 안내한다. 취소·보기만으로 쓰지 않는다. 체크를 끄면 저장 후 자동 실행 해제가 표시된다.
4. 등록되지 않는 기존 단축키를 그대로 유지할 때는 재등록을 시도하되, 재시도 실패가 자동 실행 저장을 막지 않게 했다. 단축키는 등록 실패 상태로 남고 안내도 유지한다. **다른 새 단축키**의 등록 실패는 기존대로 설정 저장을 차단한다. 설정 파일 저장 실패 시 시작 등록을 이전 값으로 되돌리는 보호도 유지한다.

이 PC의 관련 Run 값 네 개를 읽기 전용으로 확인했을 때 모두 없었다. 사용자가 겪은 실제 재부팅 증상의 등록값을 포착한 것이 아니다. 위 내용은 현재 코드와 합성 재현으로 확인한 원인 경로이며, 사용자의 PC/다른 PC의 구체적인 기존 등록 상태까지 단정하지 않는다. 실제 Run 값을 자동 변경하거나 재부팅하지 않았다.

## 변경 파일과 저장 호환성

- `src/uni_ocr/ocr_runtime.py`: 현재/다음 대상 안내, 같은 단축키가 계속 등록 실패인 경우의 독립 저장, 결과 안내.
- `src/uni_ocr/module_launcher.py`, `src/uni_ocr/assets/Modules.version`, `scripts/build-modules.ps1`: 통합판0.2.33 식별 및 opt-in 시험 진입점.
- `src/uni_ocr/startup_target_probe.py`, `scripts/verify_startup_target.py`, `modules/runtime/tests/test_startup_target.py`: 합성 전환·취소·실패·새 프로세스 검사.
- 사용 안내·이 보고서·작업일지·정제 결과.

DB 형식·스키마 변경은 없다(출고7/업무일지1/달력2). OCR 모델·문서·완료/증빙/반복 일정 판정은 수정하지 않았다. 레지스트리 쓰기는 기존 WindowsStartup의 소유권 검사·동시 변경 검사·rollback을 재사용한다. 새 시작 등록 주기나 강제 앱 종료는 추가하지 않았다. 구형 단독 배포본은 덮어쓰지 않았다.

## 검증

| 검사 | 결과 | 범위/제한 |
| --- | --- | --- |
| 새 통제 회귀100% | 5통과 | 다른 대상 표시, 취소 보존, 같은 미등록 단축키+전환, 새 단축키 실패 차단, 설정 저장 실패 rollback |
| 같은 회귀200% | 5통과 | 동일 업무 규칙을 다른 Qt 배율에서 확인 |
| 기존 실제 모듈/탭/런처 및 새 검사 | 30통과·1건 skip | offscreen; native 캡처1건은 환경 미충족으로 미실행 |
| 기존 시작 등록 검사 | 17통과·4건 선택 제외 | Windows 접근 허용 환경; 실제 Run 대신 시험 backend. 캡처/트레이 시간 의존4건은 미반복 |
| 기존 단축키 설정 | 35통과 | Windows 접근 허용 환경; 실제 사용자 설정 없음 |
| 데스크톱 어댑터 기존 검사 | 12통과 | 명시 시험 backend/설정 |
| 소스 네이티브 전환·별도 로그인 시작 | 100/200 각12+9단언·종료0 | 시험 HKCU leaf 및 합성 DB만 사용 |
| 실제 새 EXE 같은 검사 | 100/200 각12+9단언·종료0·frozen | 4/4 프로세스 통과; 설정 높이341/348논리px, 저장 버튼 접근 가능 |

새 검사와 전체 회귀에 중복 포함된 테스트를 서로 다른 기능 수로 합산하지 않는다. 로그인 검사는 동일 EXE의 기존 시작 플래그를 **별도 프로세스**에 전달하되 DB/레지스트리를 opt-in 시험 경계로 바꿔 실행한 것이다. 실제 Windows Run 실행·로그아웃·재부팅 검증을 대신했다고 주장하지 않는다.

시험 등록은 `Software/UniOCR/Verification/<무작위 시험 식별자>`에만 만들고 검사기에서 해당 leaf만 정리한다. 실제 `CurrentVersion/Run`에는 쓰지 않는다. SQLite 접근은 시험 루트 밖을 거부한다. 자식 EXE의 PATH에서 외부 Python 경로를 제거하고 자체 런타임을 사용했다.

## 실패/환경 관찰을 구분한 기록

- 수정 전 새 통제 회귀는4실패/1통과였다. 원인 재현과 새 UI 기대의 red 결과로 보존한다.
- 기존 시작 검사에서 제한된 실행 환경은 offscreen/Windows 모두5실패·12통과였다. native 단축키 등록을 전제로 한 단언이었다. 같은 제품 코드/검사를 Windows 접근 허용 환경에서 실행하자17통과했다. 제품 보호를 완화하거나 실패 단언을 삭제하지 않았다.
- 새 시험 진입점 첫 실행은 문자열 문법 오류로 create2실패/reopen2미실행이었다. EXE 빌드 전에 시험 코드만 바로잡고 재검증했다.
- EXE 시험기 첫 시도는 환경변수 키의 대소문자 처리 오류로 EXE 시작 전에 멈췄다. 외부 검사기만 보완해 같은 EXE를 재검증했다. 빌드 당시 `source.json`은 보존하며, 이후 달라진 파일은 외부 `scripts/verify_startup_target.py` 하나임을 확인했다. 제품 소스가 빌드 후 달라진 것은 아니다.
- native 시험 stdout에서 Windows 예외 문구는 관찰되지 않았다. 이 검사는 모든 RPC 예외를 계측하는 검사가 아니며 기존 RPC 상대 객체/Windows 구성요소의 미확정 원인을 해결했다고 보고하지 않는다.
- QA 옵션 없는 일반 시작 플래그 실행도 별도 시험 DB/설정으로 열었으며, 창 목록에서 ‘업무돌이 · 로컬 업무’를 확인했다. 다만 화면 조작 도구의 두 번의 상태 캡처가 `unknown or expired node_repl continuation`으로 실패했다. 이 경로의 화면 검사를 통과로 세지 않았고 시험 창을 사용자에게 닫아 달라고 요청했다. 종료 결과는 정제 JSON의 `normal_startup_entry`로 별도 기록한다. 위4개 EXE 프로세스의 자동 검증·정상 종료와 구분한다.
- 후속 확인: 사용자가 시험 창을 X로 닫았다고 알려준 뒤, 소유 실행 프로세스의 **종료 코드0**을 확인했다. 일반 경로의 종료 대기를 해소했다. 화면 도구 연결 만료와 일반 경로 캡처 미검증, 실제 재부팅 미검증은 그대로 유지한다. 새 실행·제품 수정·재빌드는 하지 않았다.

## 배포와 사용

새 통합판: `releases/Workdori-0.2.33-startup-target-20261118/업무돌이-0.2.33.exe`.

기존 앱의 작업을 저장하고 트레이에서 완전히 종료한 뒤 새 EXE를 실행한다. **UniOCR 탭 → 설정 → 자동 실행 켜기 → ‘저장 후 실행: 업무돌이’ 확인 → 저장**한다. 적용 대상은 다음 Windows 로그인이다. 새 EXE를 열기만 해서는 기존 등록을 바꾸지 않는다. EXE를 이동하면 그 위치에서 다시 저장한다.

다른 물리 PC·실제 재부팅/로그인·회사 시작 프로그램 정책·실제 IME·물리 혼합DPI·장기 운용은 미검증이다. 새 독립 UniOCR/출고도우미 EXE·ZIP은 이번에 만들지 않았다. 기존 복원 접근 거부/추가 회귀/RPC 전체 조사도 반복하지 않았다.

## 시험·빌드 절차

합성 DB와 별도 프로필을 사용한다. 시작 등록 검사는 HKCU 시험 leaf 생성 권한, 단축키 검사는 Windows 데스크톱 접근이 필요하다. 실제 업무자료를 경로로 지정하지 않는다.

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_startup_target.py -q --basetemp=.local/startup-target-new
.venv/Scripts/python.exe scripts/verify_startup_target.py --source --output verification/startup-source-new
./scripts/build-modules.ps1 -Name Workdori-0.2.33-startup-new -Modules @('menu')
.venv/Scripts/python.exe scripts/verify_startup_target.py --exe releases/Workdori-0.2.33-startup-new/업무돌이-0.2.33.exe --output verification/startup-exe-new
```

기존 배포본·시험 실패 기록을 덮어쓰지 않는다. 원시 로그·DB·캡처는 로컬 `verification/startup-target-*`에 보관한다. [정제 결과](qa/STARTUP-TARGET-0.2.33-summary.json)는 기능 결과와 미검증 범위를 분리한다. 커밋/업로드는 이번 범위에 없다.
