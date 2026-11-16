# 전체 조회 공간 개선 UI 시제품

**제품과 연결하지 않은 합성 자료 전용 시안**이다. DB·네트워크·개인 설정을 사용하지 않는다. 제품 EXE를 새로 빌드하지 않았다.

권장안은 조회 조건을 별도 창으로 분리하고 현재 조건 한 줄·검색·상태·일정 범위를 남긴다. 목록 40% / 상세 60% 시작 비율, 큰 거래처명, 기존 읽기 전용 메모, 증빙 경고·완료 색상을 유지한다. 기존 검수 진입점은 상세 하단에서도 접근하는 안이다.

[설계·보존 경계·검증 제한](DESIGN.md).

## Qt 200% 라이트 · 기본

![라이트 기본 배치](../../.local/inquiry-space-v1-qt200-final-summary/light-desktop-default.png)

## Qt 200% 라이트 · 조회 조건

![조회 조건 별도 창](../../.local/inquiry-space-v1-qt200-final-summary/light-desktop-filters.png)

## Qt 100% 다크 · 넓은 창

![다크 넓은 창](../../.local/inquiry-space-v1-qt100-final-summary/dark-wide-default.png)

## Qt 200% 다크 · 작은 창

![다크 작은 창](../../.local/inquiry-space-v1-qt200-final-summary/dark-small-default.png)

본문 높이 160 논리px로, 검토 목표 190px에는 못 미친다. 버튼 접근은 확인했지만 공간 제약을 통과로 표시하지 않는다.

## 비교안 · 조건을 화면 안에서 펼침

![조건 접기형 비교](../../.local/inquiry-space-v1-qt200-final-summary/light-desktop-inline-open.png)

펼친 동안 상세 높이가 68 논리px로 줄어드는 단점이 있어 별도 조건 창을 권장한다.

## 시제품 실행·렌더링 재현

아래는 개발용 시제품 절차다. 일반 사용자가 제품을 쓰는 절차가 아니다.

```powershell
.venv/Scripts/python.exe prototypes/inquiry-space-v1/preview.py

$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe prototypes/inquiry-space-v1/capture.py --output .local/inquiry-space-qt100-new

$env:QT_SCALE_FACTOR='2'
.venv/Scripts/python.exe prototypes/inquiry-space-v1/capture.py --output .local/inquiry-space-qt200-new
```

각 출력 폴더는 새 이름으로 지정한다. `result.json`의 `checks`와 `constraints`를 함께 확인한다. 캡처는 Qt 위젯 렌더링이며 실제 EXE·Windows 화면 동작 검증이 아니다. 수정창 시연은 메모 입력 보호만 메모리에서 확인하며 저장 기능을 제공하지 않는다.
