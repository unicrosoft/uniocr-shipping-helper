# 업무돌이 0.2.18 — 모든 모듈 공통 디자인 적용

2026-11-13. 사용자가 승인한 업무일지 시안의 적용 범위를 ‘업무돌이 모든 모듈’로 확정한 뒤, 기존 구현과 영향·테스트를 확인하고 필요한 표시 계층만 수정했다. 실제 업무 DB·원문·개인 설정은 열지 않았다. 기존 미커밋 작업은 되돌리지 않았고 이번 커밋·업로드는 수행하지 않았다.

## 실제 적용

- 홈·출고도우미·UniOCR·업무일지와 업무돌이 소유 보조 창에 공통 글꼴·입력창·버튼·본문·목록·표·탭·스크롤바를 적용한다. 다크/라이트는 같은 구성과 치수를 사용한다. 상단 모듈 탭을 내부 업무 탭과 구분하고 테마 선택 폭을104px로 확보한다.
- 기본 글자14px, 입력14px, 본문15px, 조작13px로 정리했다. 페이지 제목·기존 큰 거래처명46px 등 기능별 정보 위계는 유지한다. 업무일지의 좌우 목록/본문·하단 저장/삭제와 각 모듈의 업무 UI 구조를 재사용한다.
- 일반 선택은 블루 계열, 증빙 경고는 기존 노랑, 전체 업무 완료는 기존 회색으로 유지한다. 일력/통합 조회/연속 검수의 커스텀 그리기에도 같은 선택 테마를 전달하며 경고 판정·정렬·집계는 변경하지 않는다.
- 보조 창은 소유 관계를 따라 업무돌이 창에 속한 QDialog가 실제 표시될 때만 적용한다. 기존 입력창의 흰색 고정 배경을 덮고 알려진 오류·주의 글자의 대비를 맞춘다. 반복해서 열 때 공통 스타일이 누적되지 않으며 독립 창과 다른 앱에는 적용하지 않는다.
- 전역 앱 팔레트는 변경하지 않는다. 기존 단독 실행은 공통 디자인을 자동 취득하지 않는다. Windows 기본 파일 선택기는 운영체제 디자인을 사용한다.

## 재사용·데이터 경계

출고 저장 형식7·업무일지 형식1, 기존 저장소·원문·OCR 모델/엔진·선택/복사·DB 접근 계층·백업·작업 객체 수명 코드는 보존했다. 자동 저장/승인/완료/이동/날짜 추측/신규 업무 규칙은 추가하지 않는다. 탭·테마 전환은 기존 페이지 객체와 입력 보호를 재사용한다. 업무일지는 기존대로 출고 백업과 별도 보관한다.

이번 기능 변경 파일은 `libraries/uni-ui/src/uni_ui/{workspace,widgets,presentation}.py`, `src/uni_ocr/{workdori_app,shipping_page,ocr_page,shipping_widgets,proof_queue_widgets}.py`, `work_journal/page.py`다. 그 외는 버전·검사·패키징·안내 변경이다. 기존0.2.17 배포117파일은 시작 시 기록한 SHA256과 전부 동일하다.

## 자동 검사

| 범위 | 최종 결과 | 근거 |
| --- | --- | --- |
| 통합 모듈 수명·캡처·복사·탭·테마·새 공통 표시 | 62통과 | `verification/workspace-018-runtime-final.xml` |
| 업무일지 CRUD·미저장/실패·배치·확인창 | 54통과 | `verification/workspace-018-journal.xml` |
| 입력창·OCR 검수·원문/미정 유지 | 32통과 | `verification/workspace-018-input.xml` |
| 일력·현황 카드·작업 연결·큰 거래처명 | 65통과 | `verification/workspace-018-dashboard-final.xml` |
| 증빙 검수·연속 목록·독립 조작 | 35통과 | `verification/workspace-018-proofs-final.xml` |
| 백업·복원·완료·수명, 동기화 폴더 밖 시험 DB | 46통과 | `verification/workspace-018-backups-isolated.xml` |
| 변경된 공통 UI의 탭/글꼴 경계 | 12통과 | `verification/workspace-018-ui-boundary-final.xml` |

총306개 검사 사례이며 배율 반복·EXE 내부 확인을 기능 수로 중복 집계하지 않는다. 새 표시 검사22사례는 Qt200% 별도 프로세스에서도 통과했다(`verification/workspace-018-presentation-final-200.xml`). 독립 OCR/데이터 라이브러리 전체 검사는 반복하지 않았다. 소스의 실제 네 모듈·로컬 OCR·원문 복사·PDF 선택/확대·미저장 입력·보조 창 확인은 미리보기 보완 전86항목, 미리보기 보완 후·체크박스 보완 전87항목으로 구분한다. 소스 중간 근거는 `verification/workspace-018-source-final/result.json`이다. Python 구문 컴파일과 공백 오류 검사도 통과했다.

## 실패·재검사 기록

초기 요구 검사15개 중13실패를 확인한 뒤 적용했다. 중간 공유 글꼴 검사에서 고정 글꼴 지정이 기존 공유 속성을 무시하는 회귀를 발견해 공통 속성을 재사용하도록 수정했다. 초기 색상 검사의 일정 없는 시험 행/사유 누락/색상 대소문자 오류는 시험 자료를 보완했고 실제 판정·검사를 완화하지 않았다. 최종 결과는 아래 EXE 검증과 연결한다.

백업 검사 최초46건 중1건에서 OneDrive 아래 시험 DB 교체 시 WinError5가 발생했다. 같은 사례 단독 재검사는 통과했고 동기화 폴더 밖 시험 DB의 전체46검사도 통과했다. 파일 거부를 일으킨 외부 프로세스는 확인하지 못했으며 UI 원인으로 확정하거나 백업 코드에 재시도/보안 완화를 추가하지 않았다. 최초 실패 보고 `workspace-018-backups-final.xml`과 재검사 `workspace-018-restore-recheck.xml`을 보존한다. 동기화 폴더에서 파일 교체가 항상 성공한다고 보장하지 않는다.

작은 창 실제 캡처에서 공통 본문 여백이 OCR 미리보기의 글자를 자르는 회귀도 발견했다. 회귀 검사에서 미리보기 본문 높이10px < 한 줄과 문서 여백28px를 재현한 뒤 이 칸의 여백만2px/6px로 줄였다. OCR 원문/선택/복사 로직이나 기존36px 높이 예산은 바꾸지 않았다. 최초 미검증 빌드는 내부 시험 폴더로 분리했으며 최종 배포는 표시 보완 후 다시 빌드했다.

실제 EXE Qt200 캡처에서 날짜 지정 체크박스가 기본 검정색을 유지하는 문제를 추가 발견했다. 두 테마의 실제 위젯 팔레트 검사로 재현(`workspace-018-checkbox-before.xml`,2실패)했고 공통 체크/라디오 글자색과 비활성 글자색을 명시했다. 기본 체크 동작·저장은 바꾸지 않았다. 중간 EXE 검사는 최종 검증과 구분하고 최종본은 `Workdori-0.2.18-unified-ui-final`에 별도로 생성한다.

## 실제 EXE 결과

| 최종 EXE 범위 | 결과 | 근거 |
| --- | --- | --- |
| 네 모듈·소유 보조 창·미리보기·체크 글자색 | 통과: 89 / 89 (각 배율/단계 내부 확인 수) | `verification/workspace-exe-20261113-140503-736/summary.json` |
| 업무일지 CRUD·입력 보호·실패·별도 재실행 | 통과: 155 / 12 / 155 / 12 (각 배율/단계 내부 확인 수) | `verification/journal-exe-20261113-140544-214/summary.json` |
| OCR 출고→회사→제이엘→증빙 검수→전표 마감 | 통과: 151 / 151 (각 배율/단계 내부 확인 수) | `verification/workflow-repairs-exe-20261113-140647-394/summary.json` |
| 최종 EXE 반복 기동 | Qt100/200 각10회, 총20통과. 매번 두 시험 DB 바이트 동일 | `verification/workspace-018-final-restarts/summary.json` |

최종 EXE SHA256: `48E72F4FBBF9CA54DCB345EDB3B6CB47BD2B9C1B776DECF973FDACC2D4888106`. Python이 없는 PATH 환경에서 실제 독립 EXE로 실행했다. 소스468파일 지문은 빌드 시점과 최종 상태가 전부 동일하다. 중간 빌드의 통과는 최종 EXE 검증으로 집계하지 않았다.

[48개 실제 화면 모음](../releases/Workdori-0.2.18-unified-ui-final/실행화면.html)

![최종 출고 화면](../releases/Workdori-0.2.18-unified-ui-final/screenshots/scale-1/unified-shipping-dark.png)

![최소 창 업무일지](../releases/Workdori-0.2.18-unified-ui-final/screenshots/scale-1/unified-journal-light-narrow.png)

## 남은 검증 범위

Qt100/200은 Windows의 Qt 배율 모의 환경이다. 실제 혼합 DPI 모니터 이동·Windows 배율 설정 변경·한글 IME·스크린리더·모든 문서/장시간 실사용은 검증 완료로 보고하지 않는다. Windows 기본 파일 선택창은 새 디자인 대상에서 제외했다. 실제 업무 자료로 검사하지 않았고 독립 EXE는 기존 배포를 보존하며 이번에 재빌드하지 않는다. 기존 OCR/DB/백업 판정의 정확성을 새 UI 검사가 전체 보증하는 것은 아니다.

검사·빌드는 [TEST-AND-BUILD-0.2.18.md](TEST-AND-BUILD-0.2.18.md)를 따른다.
