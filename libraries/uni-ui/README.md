# UNI UI Local 0.1.0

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
