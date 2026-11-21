# 공통 UI 부품 분리 검토 기록 — 2026.11.20

## 변경 범위

현재 날짜 중앙 정렬까지 반영한 v1.3 UI 시제품에 공통 패키지 `prototypes/workdori_ui`를 연결했습니다. 제품 코드·실제 DB·원문·개인 설정·기존 EXE는 변경하지 않았습니다. 제품 소스 해시는 작업 전과 일치합니다.

분리 전 관련 시제품 Python 소스 60개는 `output/design/workdori-parts-v1-20261120/source-before/`에 보존했습니다. 기존 화면 캡처/PDF도 그대로 남겼습니다. 현재 시제품 소스는 아래 8개 파일을 공통 부품 호출로 교체했습니다.

- `workdori-menu-v02/prototype.py`: 기본 생성 함수, 메뉴 버튼
- `workdori-menu-v03/app.py`: 그룹·상세 패널 및 공통 확인창
- `workdori-readable-light-v1/light_tokens.py`: 라이트 토큰 호환 import
- `workdori-readable-light-v11/app.py`: 그리드 정렬 함수
- `workdori-readable-light-v11/grid_tokens.py`: 그리드 토큰 호환 import
- `workdori-readable-light-v12/app.py`: 공통 폰트·아이콘·표 표시 호출
- `workdori-readable-light-v12/design_assets.py`: 자산 API 호환 import
- `workdori-date-center-v13/date_alignment.py`: 날짜 중앙 정렬 API 호환 import

다른 업무별 화면·검수 과정·확인 조건은 기존 구현을 재사용합니다. 기존 날짜 독립, 같은 조건으로 보기 기본 체크, OCR N22/N23 구조, N24/N25 미확정 상태를 바꾸지 않았습니다. 과거 버전의 스타일·일부 화면별 상속 구조는 유지했고 전체 시제품 재작성은 하지 않았습니다.

## 결과

| 검증 | 결과 | 범위 |
| --- | --- | --- |
| 분리 전후 전체 화면 비교 | 31/31 통과 | N01~N29 및 N06/N07 모달, 동일 활성·포커스·선택 조건의 offscreen 100% 픽셀 비교 |
| 부품 단독 검사 | 21/21 통과 | 콜백 1회, 비활성, 선택, 검색 아이콘 중복 방지, 입력 보존, 표 원본 값, 600 굵기와 배치, 기존 상태 배경, 확인창 닫기, 날짜 44/48px 등 |
| 시제품 작업 흐름 | 16/16 통과 | 탭 전환, 미저장 코멘트·등록 입력의 창 닫기 보호, 취소 후 입력 유지, 명시 저장 후 종료 |
| Windows 날짜 컴포넌트 | 162/162 통과 | 11개 화면 상태·날짜창 13개, Windows DPI 96 / Qt 100% / 1920×1080, 키보드·달력·포커스·읽기 전용·비활성 |
| 공통 패키지 격리 실행 | 통과 | 패키지와 자산만 별도 폴더에 복사, 별도 프로세스의 내장 글꼴·아이콘·버튼·날짜 렌더링 |
| 실제 Windows Qt 화면 | 캡처 확인 | 부품 카탈로그와 기존 대표 8개 화면. 정식 EXE가 아닌 시제품 실행 |
| 제품 파일 보호 | 해시 동일 | 실제 제품 파일은 작업 전 내용 그대로 |

모든 UI 검사는 합성 자료를 사용하고 SQLite 접속과 네트워크 연결은 차단했습니다. 실제 DB 호환성·재실행 저장은 이 UI 전용 분리의 검사 대상이 아닙니다. 성공한 실제 업무 저장이나 EXE 검증으로 해석하지 않습니다.

이번 작업 전후 비교는 `compare_screens.py`가 만든 동결 baseline을 사용합니다. 이전 작업의 `previous-prototypes.json` 해시 검사는 당시 작업 범위를 고정한 과거 기록이므로, 공통화로 의도적으로 변경한 시제품 소스에 새 기준으로 재사용하지 않습니다. 기존 검사는 삭제하지 않았습니다.

## 실행·재검증

저장소 루트의 기존 `.venv/Scripts/python.exe`를 사용합니다.

- `QT_QPA_PLATFORM=offscreen`, `QT_SCALE_FACTOR=1`
  - `prototypes/workdori_ui/tests/test_parts.py`
  - `prototypes/workdori-parts-v1/compare_screens.py after` (보존한 `before/` 필요)
  - `prototypes/workdori-parts-v1/verify_flows.py`
  - `prototypes/workdori-parts-v1/verify_isolation.py`
- `QT_QPA_PLATFORM=windows`, `QT_SCALE_FACTOR=1`
  - `prototypes/workdori-parts-v1/verify_dates.py`
  - `prototypes/workdori-parts-v1/app.py --capture`

원본 baseline인 `compare_screens.py before`는 비교 대상을 바꾸므로 새 작업의 작업 전 캡처 때만 사용하고 기존 baseline을 임의로 덮어쓰지 않습니다. 현재 부품·기존 화면 캡처·JSON은 `output/design/workdori-parts-v1-20261120/`에 있습니다.

`실행.cmd`는 부품만 확인하는 시제품입니다. 전체 화면 실행 경로는 이전 날짜 정렬 시제품과 같습니다. 제품 EXE 빌드는 수행하지 않았습니다.

## 남은 범위

- Windows 125%·150%·200%, 다른 PC, IME·장시간 수동 사용은 이번 작업에서 미검증입니다.
- 공통 자산에는 현재 승인된 라이트 테마만 연결했습니다. 새 다크 테마 설계는 하지 않았습니다.
- 화면별 업무 판정·자동화·DB 연결을 공통 UI에 합치지 않았습니다.
- 정식 제품으로의 연결 및 패키징은 별도 승인 범위입니다.
- Ruff가 현재 개발 환경에 없어 정적 lint는 실행하지 못했습니다. 새 의존성 설치 없이 Python 구문 검사와 실행 검사를 수행했습니다.
