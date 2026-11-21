# UNI UI Local 0.2.0

## 디자인 적용 2단계 — 홈·공통 메뉴

`uni_ui.design.workspace.DesignHome`은 전달받은 모듈의 열기 요청만 내보냅니다. 모듈 발견·생성·업무 집계는 하지 않습니다. `PageMenu(..., navigation_mode='sidebar')`는 공통 모듈 버튼을 왼쪽에 표시하며 기존 페이지 생성·전환 거부·실패 재시도 계약을 그대로 사용합니다. 기존 `list`·`tabs` API와 `WorkspaceHome`은 유지합니다.

새 디자인은 홈·왼쪽 메뉴·오류 안내·하단 상태 영역에만 적용합니다. 실제 업무 페이지에는 전달하지 않습니다. 2단계 실행 확인은 저장소의 `scripts/홈메뉴_검토.cmd`를 사용합니다. 이 실행기는 실제 메뉴 창에 합성 화면만 연결하며 DB와 네트워크를 사용하지 않습니다. 상세 결과는 `docs/UI-DESIGN-STEP2-HOME-MENU.md`에 있습니다.

## 디자인 적용 1단계

승인한 고가시성 라이트 디자인을 `uni_ui.design`에 추가했습니다. 버튼·모듈 버튼·입력·날짜 팝업·표·콘텐츠 맞춤 확인창과 내장 Pretendard/Lucide를 공통 라이브러리에서 독립적으로 사용할 수 있습니다.

```python
from uni_ui.design import apply_design, button, date_edit, Prompt
from PySide6.QtCore import QDate

# Qt 애플리케이션을 만든 뒤, 현재 적용할 컨테이너에만 사용합니다.
apply_design(page)
save = button('저장', on_save, primary=True, icon_name='save')
date = date_edit(QDate(2026, 11, 30))  # 호출자가 확인한 값
confirm = Prompt(page, '변경 확인', '변경 내용을 저장할까요?',
                 (('계속 편집', 'continue'), ('저장하고 이동', 'save')))
```

버튼 콜백·확인 결과·미저장 보호·저장/취소는 호출하는 업무 모듈이 결정합니다. 확인창은 결과만 반환하며 DB에 저장하지 않습니다. `Prompt.add_content(widget)`는 기존 입력 위젯 자체를 배치하므로 값·콜백을 복제하거나 덮어쓰지 않습니다.

- `apply_design`은 전달한 컨테이너에만 적용하며 앱 전체 기본 글꼴·팔레트·기존 `DEFAULT_THEME`를 바꾸지 않습니다. 이전 API도 유지합니다.
- 날짜 함수에는 유효한 날짜를 명시해야 합니다. `None`·미정 문자열을 현재 날짜로 변환하지 않습니다. 기존 날짜 위젯 연결은 값·범위·표시 형식을 유지합니다.
- 표의 `STATUS_ROLE`은 호출자가 지정하는 표시 역할입니다. 업무 완료·긴급·증빙 여부를 계산하지 않습니다. 기존 BackgroundRole/ForegroundRole은 그대로 우선하며 색상만 보고 업무 상태를 추측하지 않습니다. 선택은 600 글자와 파란 표시로 구분합니다.
- 일반/선택 글자 배치는 같은 600 기준 측정값을 사용해 선택 시 줄바꿈·열 너비·행 높이가 흔들리지 않게 합니다. 긴 원문은 변경하지 않으며 툴팁으로 전체를 확인할 수 있습니다.
- Pretendard 1.3.9, Lucide 1.75.0과 원래 RCC 바이트는 보존합니다. 별도 가상 경로에 등록해 이전 시제품 자산과 충돌하지 않게 합니다. 재배포 고지와 OFL/ISC/MIT 원문은 `design/resources`에 포함합니다. 시스템 글꼴 설치·다운로드가 필요하지 않습니다.
- 이전 시제품은 보존했으며 제품용 라이브러리는 시제품 폴더를 import하지 않습니다. 각 업무 화면의 기존 인라인 스타일 이전은 2단계 이후에 개별 적용합니다.

부품 모음 실행: `examples/공통부품_실행.cmd` (기존 Python/PySide6 개발 환경 필요). 새 정식 EXE는 아닙니다. 세 탭의 합성 예시와 확인창만 표시하며 업무 DB·설정·OCR은 열지 않습니다.

이번 단계 검사는 `libraries/uni-ui/tests`의 라이브러리 자체 검사입니다. 업무 모듈·전체 통합 검사와 EXE 검증은 마지막 단계로 남깁니다. 100% 외 배율·다른 PC 검증은 별도입니다. 기존 공유 라이브러리 배포 검사 스크립트의 0.1.0 고정 버전은 이번 단계에서 변경하지 않으며, 최종 배포 시 새 0.2.0 묶음과 함께 별도 검증해야 합니다.

---

업무돌이·UniOCR·출고도우미와 별개인 공통 UI 라이브러리입니다.
각 모듈의 단독 실행에서도 같은 컨트롤·배치·디자인 속성을 사용할 수 있습니다.
업무돌이는 이 라이브러리를 사용할 수 있는 소비자이며, 공통 기능의 소유자가 아닙니다.

- `widgets`: 일반 텍스트 라벨, 버튼, 선택 입력, 스크롤 영역.
- `layouts`: 기존 앱에서 사용하던 도구 배치/스크롤 레이아웃의 단일 구현.
- `theme`: 공통 디자인 속성과 기본 컨트롤 스타일. 기능별 스타일은 각 모듈에 유지.
- `pages`: 페이지 생성·선택·전환 컴포넌트. DB·설정·OCR·전역 단축키·프로세스를 소유하지 않음.
- `window`: 창 이벤트를 주입한 콜백에 전달. 모듈·작업자·DB의 수명을 임의로 관리하지 않음.
- `clipboard`: 기존 보호 MIME과 한정 재시도 구현. 모듈이 알림·종료 상태를 공급하며 원문을 바꾸지 않음.

텍스트 복사의 `copy_pending_generation`은 현재 한정 재시도 중인 복사 번호이며, 최종 결과·취소·예외 후에는 `None`입니다. 소비자는 같은 번호가 진행 중일 때 자체 시간 제한만으로 먼저 실패 처리하지 않고 `copy_status`의 최종 결과를 확인합니다. 다른 복사로 번호가 바뀌거나 종료되면 이전 복사를 성공 처리하지 않습니다. 이 상태는 메모리에만 있고 DB·설정에 저장하지 않습니다.

## 페이지 연결 계약

```python
from uni_ui.pages import Page, PageSpec, PageMenu

# create_ocr_page / create_shipping_page는 각 모듈이 제공하는 팩토리.
# 의존성은 각 모듈의 조립 지점에서 전달하며 메뉴가 DB를 열지 않는다.
menu = PageMenu([
    PageSpec('ocr', 'UniOCR', create_ocr_page),
    PageSpec('shipping', '출고도우미', create_shipping_page),
])
menu.select('shipping')
```

팩토리는 `Page(widget, may_leave=...)`를 반환합니다. `widget`은 해당 모듈의 페이지 QWidget입니다.
처음 선택할 때만 생성하고 다시 돌아오면 동일한 위젯·입력 상태를 유지합니다.
`may_leave`는 전환 허용 여부만 판단하며, 저장·취소·작업자 종료는 모듈 자신의 책임입니다.
공통 메뉴는 저장하지 않은 입력을 자동 저장하거나 버리지 않습니다.
생성 실패는 이전 페이지를 유지하며 다시 시도할 수 있습니다. 문서 내용이 포함될 수 있는 예외 메시지는 표시하지 않습니다.

자체 캡처/종료 생명주기가 있는 QMainWindow를 그대로 중첩 삽입하는 방식은 차단합니다.
기존 창을 페이지로 전환할 때 해당 모듈의 QWidget과 컨트롤러를 분리해야 합니다.
페이지 이동 계약은 작업자 종료·재시작 복원을 대신하지 않습니다.

## 공통 속성

```python
from dataclasses import replace
from uni_ui.theme import DEFAULT_THEME, controls_style

theme = replace(DEFAULT_THEME, control_border='#d0d0d0', radius=6)
page.setStyleSheet(controls_style(theme))
```

기본 속성은 기존 화면을 유지합니다. 변경 속성을 어디에 적용할지는 모듈/앱의 조립 코드가 결정합니다.
기능별 의미가 있는 색·상태 표현을 메뉴가 임의로 덮어쓰지 않습니다.
`DEFAULT_THEME`의 기본 글꼴은 메뉴 창·OCR·출고 목록·트레이까지 전달하는 조립 검사로 확인합니다.
속성을 바꾼 뒤 모듈/EXE를 다시 만들 때 반영하는 구조이며, 실행 중 테마 편집기는 아닙니다.
현재 모든 기능별 인라인 스타일의 이전이 끝난 것은 아닙니다.

## 단독 검사

Python 3.12 + PySide6 6.12.0 + pytest 9.1.1에서:

```powershell
python -m pytest -c libraries/uni-ui/pyproject.toml libraries/uni-ui/tests -q
```

또는 프로젝트의 `./scripts/test-ui-library.ps1`을 사용합니다.
앱/업무돌이/UniOCR/DB import를 차단해 독립성을 검사합니다. 테스트 데이터는 위젯의 가상 입력뿐입니다.
설치한 wheel 검사는 소스 경로를 추가하지 않은 환경에서 테스트만 복사해 실행합니다.
메뉴 계약 검사는 실제 UniOCR·출고 페이지의 통합 검증을 대신하지 않습니다.

## 2026-11-20 통합 단계 — 0.2.0 패키지

현재 고가시성 디자인·폰트·아이콘·라이선스가 포함된 `uni_ui_local-0.2.0` wheel을 별도 설치하고 소스 경로 없이 61개 검사를 통과했다. 이전 분리 단계의 0.1.0 묶음도 보존하며 검증 스크립트는 실제 묶음의 버전을 선택한다.

`PageMenu(navigation_mode='sidebar')`는 264px 왼쪽 메뉴와 640px 작업 공간을 함께 확보할 수 없을 때 왼쪽 작은 ‘메뉴’ 버튼을 사용한다. 별도의 페이지를 만들거나 기존 페이지를 닫지 않으며, 같은 `select`·`may_leave`·선택600·실패/재시도 계약을 따른다. 메뉴 닫기/Esc는 화면을 전환하지 않는다. 테마 선택 등 앱별 조작은 조립 코드의 책임이며 공통 메뉴가 설정을 저장하지 않는다.

현재 통합 실행본과 전체 회귀의 남은 제한은 `docs/UI-INTEGRATION-0.2.34-RESULTS.md`에 기록했다. 이 패키지 단독 성공을 제품 전체 검증으로 취급하지 않는다.
