# 10단계 — 설정·백업 UI 단독 검토

N26 일반 설정, N27 사용자 정보, N28 백업·복원을 기존 전체 시제품에서 분리했다. 현재 공통 `uni_ui.design` 소스를 재사용한다. 실제 설정 저장·자동 실행 등록·전역 단축키·백업 파일 검사/생성/복원은 연결하지 않았다.

`실행.cmd`로 개발용 검토 창을 연다. 저장소의 `.venv`와 PySide6가 필요하며 단독 EXE가 아니다. 실제 자료를 입력하지 않는다. 합성 입력은 탭 왕복 동안만 유지되고 새 실행에서는 초기화된다.

## 구성

- `settings_preview_ui/content.py`: 호출자가 제공하는 불변 합성 표시 값. 실제 백업 검증 결과나 새 저장 형식이 아니다.
- `views.py`: 공통 부품으로 만든 세 화면.
- `workspace.py`: 탭·기존 시연 안내·확인창. 서비스 호출 없음.
- `fixtures.py`: 승인 시안의 합성 값·정상/손상 장면.
- `app.py`: 단독 검토 창. DB·네트워크·레지스트리 쓰기 차단.
- `tests/fixtures/original-contract.json`: 기존 실제 위젯에서 추출한 문구·필드·버튼 계약.

## 동작 경계

설정 저장은 시연 안내만 표시한다. 사용자 정보의 ‘변경 취소 시연’도 원래 시안대로 입력 유지 안내이며 입력을 되돌리지 않는다. 백업/검사/복원은 이름에 명시된 시연이다. 정상/손상 결과는 합성 장면의 명시 값이며 파일명에서 판단하지 않는다. 손상 장면에는 복원 승인 버튼이 없다. 실제 제품의 저장·복원 보호 절차를 대체하지 않는다.

## 단독 검사

저장소 루트에서 실행한다. 전체 검사나 제품 빌드가 아니다.

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
$env:PYTHONUTF8='1'
.venv/Scripts/python.exe -m pytest -c prototypes/workdori-settings-step10/pytest.ini prototypes/workdori-settings-step10/tests -q
```

최종 25개 통과. 실제 Windows 1920×1080·100%의 제한된 시연 흐름도 확인했다. 실제 설정 영구 저장·백업/복원·다른 PC·다른 배율은 이번 단계에서 검증하지 않았다. 상세 결과: `docs/UI-DESIGN-STEP10-SETTINGS-BACKUP.md`, 화면과 검사 기록: `output/qa/ui-design-step10-20261120/`.
