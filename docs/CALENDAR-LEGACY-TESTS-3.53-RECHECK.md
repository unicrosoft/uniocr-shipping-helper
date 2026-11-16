# 출고도우미 3.53 — 기존 일력 검사 3건 정비

검증일: 2026-11-16. 제품 개발이 아닌 **검사 자료·기대·조작 경로 정비**다. 변경 전 실패를 먼저 재현했으며 현재 상차·하차·방문 일정 중심 일력 규칙은 변경하지 않았다.

## 원인과 변경

| 검사 | 변경 전 실패 | 정비 및 보존한 검증 |
| --- | --- | --- |
| `test_daily_counts_records_once_and_completeness_is_independent_of_tasks` | 요청일만 입력한 기록을 포함해 당일 4건을 기대했지만 실제 확정 일정은 1건 | 합성 자료에 명시적 당일 상차일을 부여. 당일 4건·확인 필요 1건·진행 2건, 다품목/상하차 동일 날짜 중복 방지, 체크리스트 완료와 정보 부족의 독립성을 유지. 접수일만 있는 건·미래 일정·모든 날짜 미정은 당일에서 제외하고 전체 조회에서 모두 확인. 조회 전후 7건 전체 저장값 대조 추가 |
| `test_full_shipping_workflow_and_ocr_interoperation` | 상차일을 다음 날로 수정한 뒤에도 원래 접수일의 선택 건이 남는다고 기대 | 원래 날짜에서 제외됨과 요청일 보존을 확인한 뒤 실제 다음 날로 이동해 저장값·완료 시각·변경 이력 검사. 카드 검증 자료에도 상차일을 명시. 기존 상차시간순 정렬과 익일 오전 배차 안내를 각각 확인. 현재 작업 패널의 업무 탭과 좁은 창 출고 선택기를 실제로 사용. OCR·복사/붙여넣기·취소·백업·닫기/재열기 검증 유지 |
| `test_checklist_rows_never_overlap_at_compact_size` | 접수일만 있는 자료가 당일에 선택되지 않아 체크리스트 레이아웃 없음 | 합성 상차일을 명시하고 선택 ID·업무 페이지 표시를 확인. 빈 레이아웃의 허위 통과를 막기 위해 업무 수 이상 행이 있는지 추가 확인. 현재 업무 전용 스크롤 영역에서 스크롤·행 겹침 없음·메뉴 경계 및 저장값 불변 확인 |

`일정 미정` 조회는 기존 SQL대로 접수일도 없는 자료를 대상으로 한다. 첫 보완 검사에서 접수일만 있는 자료도 이 범위에 들어간다고 잘못 기대해 1건 실패했다. 기존 정책을 바꾸지 않고 접수일만 있는 자료와 모든 날짜가 없는 자료를 나눠 양쪽을 검증했다. 접수일만 있는 자료는 전체 조회에서 확인한다.

변경 파일은 `src/uni_ocr/tests/test_shipping_redesign.py`, `src/uni_ocr/tests/test_shipping_ui.py`, 검사 도우미 `src/uni_ocr/shipping_verification.py` 3개다. 검사 도우미는 기존 모듈 EXE 구성에서 제외되는 검증 코드이며 실행 제품의 업무 로직이 아니다. 최소 검증 개수 조건 `len(checks) >= 56`을 포함해 기존 핵심 단언을 삭제하지 않았다.

## 실행 결과

| 범위 | 결과 | 실행 종료 |
| --- | --- | --- |
| 수정 전 대상 3건 | 3실패, 기존 실패 재현 | 1 |
| 첫 보완 대상 3건 | 2통과·1실패 — 기존 일정 미정 범위에 대한 검사 기대 오류 | 1 |
| 최종 대상 3건, offscreen | 3통과 | 0 |
| 관련 4개 파일, offscreen | 28통과, 건너뜀 없음 | 0 |
| 일반 Windows Qt100%, 대상 3건 | 3통과, Windows fatal 진단 없음 | 0 |
| 일반 Windows Qt200%, 대상 3건 | 3통과, Windows fatal 진단 없음 | 0 |
| 확장 6개 파일 | 30통과·11실패 | 1 |
| 추가 실패의 두 파일만 독립 실행 | 2통과·동일 11실패 | 1 |

배율 반복을 별도 기능 개수로 합산하지 않는다. 관련 4개 파일은 `test_shipping_redesign.py`, `test_shipping_ui.py`, `test_inquiry_ui.py`, `test_inquiry_workspace.py`다. 전체 저장소 회귀 통과라는 뜻은 아니다.

최초 제한 환경 Windows 실행에서는 창 표시 중 `0x8001010d` Windows 진단이 출력됐다. 세 검사와 프로세스 자체는 종료0이었지만 진단 없는 정상 실행과 구분한다. 별도 시험 프로필의 일반 Windows 재실행에서는 Qt100%·200% 모두 해당 진단 없이 종료0이었다. 최초 OLE 내부 발생 원인·점유 프로세스는 미확정이며 제품 결함 또는 해결 완료로 단정하지 않는다. 이를 숨기거나 제품 예외 처리·타이밍을 변경하지 않았다.

검사 내 실제 로컬 OCR과 운영체제 클립보드, 합성 DB 닫기/재열기는 실행했다. 캡처 완료 콜백에는 합성 이미지를 전달하므로 실제 화면 드래그 검증으로 보고하지 않는다. 네이티브 검사는 Python 소스 기반 기존 단독 호스트이며 새 통합 EXE 실행 검증과 구분한다.

## 추가 발견한 실패 — 이번 범위에서 미수정

| 파일 | 실패 수 | 확인된 첫 불일치 |
| --- | --- | --- |
| `test_shipping_sort_ui.py` | 2 | 미래 일정·익일 오전 배차 준비를 기본 당일 일정 목록에 포함하는 오래된 기대 |
| `test_compact_shipping.py` | 8 | 접수일만 있는 자료를 당일에 선택한다고 가정해 건수·업무 위젯·목록 행을 찾지 못함 |
| `test_compact_shipping.py` | 1 | 기존 메뉴의 정확한 항목 집합 기대에 이미 구현된 마감 자료 조회·출력 미리보기가 빠져 있음 |

두 파일과 이들이 사용하는 제품 소스는 이번 작업 전후 지문이 같다. 두 파일만 따로 실행해 동일한 11개 실패를 확인했다. 이 실패는 이번 3건의 완료 결과와 분리한다. 첫 실패 이후 실행되지 않은 단언도 있어, 합성 자료만 고치면 나머지가 모두 통과한다고 미리 판단하지 않는다. 별도 후속 정비 대상으로 남기며 삭제·xfail·완화하거나 제품 정책을 되돌리지 않았다.

## 보존 및 미검증

- 시작/종료 소스·설정 550개 지문 대조에서 위 검사 파일 3개만 변경됐다. 제품 UI·조회·배차 규칙·저장 계층·모델·버전은 불변이다.
- 기존 0.2.31/3.53 EXE 두 파일은 기존 `build.json`의 SHA-256과 일치한다. 새 EXE를 만들거나 기존 빌드 결과·소스 지문을 덮어쓰지 않았다.
- 별도 합성 SQLite 및 시험 설정만 사용했다. Windows 실행은 LOCALAPPDATA/APPDATA/TEMP/TMP까지 시험 폴더로 지정했다. 실제 업무 DB·원문·개인 설정은 시험에 사용하지 않았다.
- DB 형식 변경·라이브러리 전체 검사·커밋·업로드는 수행하지 않았다.
- 미검증: 새 EXE 빌드/실행, 다른 PC·Python 미설치 클린 PC, 실제 Windows 표시 배율 변경·혼합 DPI, 실제 회사 양식 전체·장기 운용. Qt 환경변수 배율 검사와 구분한다.

## 재현 절차

저장소 가상환경에서 아래 검사를 실행한다. `--basetemp`는 매번 새로운 시험 폴더를 사용한다.

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_shipping_redesign.py src/uni_ocr/tests/test_shipping_ui.py src/uni_ocr/tests/test_inquiry_ui.py src/uni_ocr/tests/test_inquiry_workspace.py -q --basetemp=.local/calendar-recheck-new --junitxml=.local/calendar-recheck-new.xml
```

Windows 화면 검사는 위 세 대상 검사만 지정해 `QT_QPA_PLATFORM=windows`, `QT_SCALE_FACTOR=1` 또는 `2`로 각각 별도 프로세스 실행한다. 각 프로세스의 LOCALAPPDATA/APPDATA/TEMP/TMP는 새 시험 루트 안에 만든 폴더로 지정한다. 테스트의 기존 설정 격리 fixture를 유지하며 일반 사용자 DB를 실행 인자로 전달하지 않는다. 단언 결과뿐 아니라 종료 코드와 Windows 진단도 함께 확인한다.

[정제 결과](qa/CALENDAR-LEGACY-TESTS-3.53-summary.json). 원시 JUnit·로그·합성 이미지 및 DB는 `.local/calendar-tests-*`에만 보관한다.
