# 2단계 — 홈·공통 메뉴 디자인 적용

작업일: 2026-11-20. 사용자가 단계별 적용·검증 방식으로 2단계 진행을 지시한 범위다. 전체 통합 검사와 새 EXE는 이번에 실행하지 않았다.

## 실제 변경

- 실제 `WorkdoriWindow`의 상단 모듈 탭을 승인된 왼쪽 메뉴로 바꿨다. 등록된 홈·출고도우미·UniOCR·업무일지·달력만 표시한다. 새 업무 모듈은 추가하지 않았다.
- 홈은 기존의 모듈 열기 기능을 유지하며 내장 Pretendard/Lucide, 밝은 팔레트, 8px 간격, 48px 이상 버튼으로 정리했다. 1920px에서는 카드 2열, 좁은 영역에서는 1열과 스크롤로 접근한다.
- 선택한 메뉴에는 600 굵기와 블루 배경·경계를 사용한다. 왼쪽 선택선 공간을 미리 확보해 선택·초점 때문에 글자·아이콘 위치가 바뀌지 않게 했다.
- 화면 열기 실패 안내와 재시도 버튼, 하단 상태·버전·기존 백업 버튼의 외관을 공통 부품으로 맞췄다. 백업·복원 내부 기능은 바꾸지 않았다.
- 새 스타일은 홈·메뉴·오류 안내·하단에만 적용한다. 루트 전체에 18px 스타일을 전파하지 않으며, 실제 업무 페이지의 기존 글꼴·스타일·테마는 각 페이지가 계속 담당한다.
- 기존 내부 업무 화면의 다크/라이트 전환과 거부 절차는 남겼다. 단계적 적용 중 혼동을 줄이기 위해 해당 선택기에 `기존 업무 화면 테마`라는 설명을 표시한다. 홈·공통 메뉴는 고가시성 라이트를 유지한다. 설정 파일에 새 기본값을 저장하지 않는다.
- Ctrl+1~5, 모듈별 단일 인스턴스, 화면 전환 거부·재시도, 입력 유지, 기존 종료 이벤트 연결을 보존했다. 위·아래·Home·End 키로 왼쪽 메뉴를 선택할 수 있다.

현재 실제 홈에는 시제품 N01의 출고·증빙 집계가 연결되어 있지 않다. 이번에는 수치를 합성하여 제품에 표시하거나 새 집계 로직을 만들지 않았다. 실제 앱의 시작 화면은 기존 출고도우미를 유지한다. 시험 실행기만 홈에서 시작한다.

## 변경 파일

| 파일 | 역할 |
| --- | --- |
| `src/uni_ocr/workdori_app.py` | 실제 메뉴 창의 홈·왼쪽 메뉴·하단 조립과 스타일 경계 |
| `libraries/uni-ui/src/uni_ui/pages.py` | 선택적 sidebar 모드; list/tabs 및 기존 페이지 계약 유지 |
| `libraries/uni-ui/src/uni_ui/design/workspace.py` | 업무 의존성이 없는 모듈 탐색 부품과 홈 |
| `libraries/uni-ui/tests/test_design_workspace.py` | 메뉴 전환·재시도·키보드·표시 격리 검사 |
| `modules/runtime/shell-tests/` | 실제 메뉴 창에 합성 페이지만 연결하는 독립 검사 |
| `scripts/preview-workdori-shell.py`, `scripts/홈메뉴_검토.cmd` | DB·네트워크를 거부하는 Windows 검토 실행기 |
| `libraries/uni-ui/README.md`, 이 문서 | 적용 경계와 검사 안내 |

작업 전 변경 중이던 개발일지·시작 프로그램 수정·빌드 스크립트 등에는 손대지 않았다. 작업 시작 시 소스 573개 및 기존 시제품 782개를 기준으로 대조했다. 소스 변경은 위 UI 범위에 한정되며 기존 시제품 해시는 모두 같다.

## 검사 결과

환경: Windows, Python 3.12.14, PySide6 6.12.0, Qt 100%.

| 검사 | 결과 | 범위 |
| --- | --- | --- |
| 변경 전 관련 공통 검사 | 21개 통과 | 기존 페이지·탭·창 계약 기준선 |
| 신규 검사 먼저 실행 | 3개 실패 | sidebar·DesignHome 미구현 상태 확인 |
| 적용 후 관련 공통 검사 | 24개 통과 | 기존 21개 + 신규 3개; 전체 라이브러리 반복 검사는 아님 |
| 실제 메뉴 창 독립 검사·offscreen | 3개 통과 | 합성 입력, 페이지 재사용·보호, 테마 격리, 최소 창, 종료 거부·수락 |
| 동일 메뉴 창 검사·Windows native | 3개 통과, 종료 코드 0 | 같은 3개 검사이며 별개의 신규 검사로 합산하지 않음 |
| 실제 Windows GUI 조작 | 확인, 정상 종료 코드 0 | 홈 버튼, 메뉴 선택, 전환 차단, Ctrl+3→Ctrl+2, 입력 복귀 유지 |
| 640×480 Qt 배치 검사 | 확인 | 왼쪽 불필요한 가로 스크롤 없음, 홈 4개 열기 버튼 스크롤 접근, 하단 영역 유지 |

업무 모듈·SQLite·OCR 엔진의 import를 독립 검사에서 차단했다. 실행기는 DB 연결과 네트워크 연결을 거부한다. 이번 합성 화면에서 확인한 입력 보호는 기존 `Page.may_leave` 연결 계약의 검증이며, 실제 출고/OCR/일지/달력의 전체 업무 흐름 검증을 대신하지 않는다.

### Windows 진단 — 기능 결과와 별도

Windows native pytest 실행 두 번 모두 `0x8001010d` RPC 예외 진단이 출력되었다. 검사는 각각 3개 통과했고 프로세스는 0으로 종료했다. 마지막 출력은 `output/qa/ui-design-step2-20261120/shell-windows-final.log`에 보존했다. 일반 검토 실행기는 입력·이동·종료까지 완료했으며 해당 진단 출력 없이 종료 코드 0이었다.

이 사실만으로 운영체제·화면 검사기·제품 중 어느 계층의 원인인지 확정하지 않았다. 진단을 숨기거나 대기 시간을 바꾸는 코드를 넣지 않았다. 기능 검사를 통과했다는 결과와 Windows 진단이 없는 안정 실행이라는 판단을 구분한다. 실제 업무 장기 사용의 안정성을 이번 검사로 보장하지 않는다.

## 실행·화면 자료

`scripts/홈메뉴_검토.cmd`로 검토 창을 연다. 기존 개발 실행 환경이 필요하며 정식 EXE가 아니다. 출고 등 메뉴를 열면 실제 모듈 대신 합성 입력칸과 전환 보호 체크박스가 나온다. `백업·복원` 버튼도 이 검토 실행기에서는 실제 작업을 하지 않는다.

검사 명령(저장소 루트):

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c libraries/uni-ui/pyproject.toml libraries/uni-ui/tests/test_design_workspace.py libraries/uni-ui/tests/test_workspace_tabs.py libraries/uni-ui/tests/test_pages.py libraries/uni-ui/tests/test_window.py -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/shell-tests -q
# Windows native 검사는 QT_QPA_PLATFORM='windows'로 동일 shell-tests를 실행한다.
```

QA 경로: `output/qa/ui-design-step2-20261120/`.

- `home-before.png`: 기존 메뉴 창의 동일 합성 실행 조건 렌더링.
- `home-final.png`, `home-small-final.png`: 새 홈·메뉴의 Qt 위젯 직접 렌더링. Windows 바탕화면 캡처로 표현하지 않는다.
- `baseline.xml`, `common-final.xml`, `shell-final.xml`, `shell-windows-final.xml`: 자동 검사 결과.
- `before.json`, `audit.json`: 작업 전후 소스·시제품 대조.

실제 Windows 화면도 별도로 확인했지만, 위 PNG는 창 장식·작업표시줄을 포함한 운영체제 캡처가 아니다.

## 유지한 것과 다음 검증

실제 업무 DB·원문·개인 설정은 열거나 수정하지 않았다. 출고·증빙·배차·업무일지·달력·백업의 업무 로직과 저장 형식은 바꾸지 않았다. 기존 배포 EXE·ZIP과 시제품은 보존했다. 새 EXE·wheel 빌드는 하지 않았고, 제품 버전도 올리지 않았다.

다른 업무 모듈의 실제 처리·저장·재실행, 전체 회귀, 새 패키지 자산 포함, 다른 PC 및 다른 배율은 미검증이다. 기존 상단 탭 위치를 직접 검사하는 통합 검사기(`workspace_probe.py`, `work_journal/probe.py`, `test_unified_presentation.py`)는 왼쪽 메뉴의 실제 클릭·스크롤 접근성을 검증하도록 최종 통합 검사 단계에서 갱신해야 한다. 이번에는 해당 검사기를 실행하거나 통과로 보고하지 않았다. 기존 list/tabs 모드의 계약 검사는 그대로 통과했다.

새 공통 부품의 wheel은 1단계 시점으로 남아 있으므로 현재 소스와 동일한 최종 배포 패키지가 아니다. 최종 조립 때 새 소스와 자산을 함께 패키징하고, 기존의 0.1.0 패키지 지정도 그 단계에서 검증해야 한다.

3단계는 시작하지 않았다. 다음 큰 분류도 해당 범위를 먼저 적용·검증한 뒤 전체 통합 검사는 마지막에 진행한다.
