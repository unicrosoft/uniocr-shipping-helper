# 업무돌이 0.2.47 / 출고도우미 3.65 — 입력 개선 배포

2026-11-23. 기존 휠 보호와 거래처 필수 표시·자동 저장 구분을 함께 반영하고, 남은 DB 버전 검사 기대값을 현재 DB13에 맞췄다. 출고13·업무일지1·달력2·통합 백업1 및 업무 판정 규칙을 유지한다.

## 변경과 원인 구분

| 항목 | 원인·조치 |
| --- | --- |
| 남은 DB 버전 검사 | 실제 저장 계층은 이미13인데 검사 마지막 기대값만12였다. 제품 버전/저장 동작 대신 검사를13으로 수정했다. |
| 검사 수준 | 백업 실패 시 원본 불변을 유지하고, 정상 백업 준비만으로는 원본이 전환되지 않는지 추가 확인한다. 전체 백업을 실제 검증·해제해 DB7·원래 출고·무결성을 확인하고, 전환 후 DB13·출고 내용·무결성/FK·새 출납 미생성을 확인한다. 별도 SQLite 보관본도 원래7과 내용을 검증한다. |
| 검사 작성 중 오류 | 추가 보존 검사에서 목록의 사전 반환값을 객체 속성으로 읽었던 시험 코드만 수정했다. 제품 오류로 분류하지 않는다. |
| 입력칸 휠 | 공통 입력은 클릭·Tab 포커스가 있어야 휠로 변경한다. 호버만 한 입력칸은 값을 유지하고 상위 본문으로 스크롤을 전달한다. 일반 목록·본문·열린 선택 목록의 스크롤과 미적용 외부 창은 유지한다. |
| 거래처 등록·수정 | 거래처명·사업자번호에 빨간 `*`. 필수 입력이 비었으면 임시, 모두 입력하면 정식으로 자동 구분한다. 실제 쓰기는 저장 버튼에서만 수행한다. 번호 형식·중복 검증·확인창·이력·실패 시 입력 보호는 기존 규칙을 사용한다. |
| 실제 통합 창의 가독성 | 캡처에서 메인 다크 테마가 밝은 기준정보 등록창의 항목명을 덮는 제품 표시 문제를 발견했다. 기존 공통 디자인 경계를 명시해 부모 테마의 부분 덮어쓰기를 차단했다. |
| 고배율 등록창 | 화면보다 큰 초기 높이를 사용 가능 화면 안으로 제한했다. 기존 폼 스크롤과 고정 저장·취소 버튼을 사용하며 새 업무 동작은 추가하지 않았다. |

기준정보 저장 계층·스키마·마이그레이션·백업 정책·출고/OCR/증빙·판매·AJ/KPP·업무일지·달력의 업무 로직은 변경하지 않았다. 실제 사용자 자료에 대한 전환·일괄 수정·초기화는 하지 않았다.

## 변경 파일

- 공통 입력: `libraries/uni-ui/src/uni_ui/design/wheel.py`, `design/presentation.py`, 관련 라이브러리 안내/검사.
- 거래처: `src/uni_ocr/reference_ui.py`, `reference_probe.py`, `tests/test_customer_required_ui.py`, `tests/test_reference_ui.py`.
- 실제 모듈 회귀: `modules/runtime/tests/test_input_wheel_focus.py`.
- 버전: `module_launcher.py`, `product_version.py`, `assets/Modules.version`, `assets/ShippingHelper.version`.
- 안내: `docs/WORKDORI-MODULES-GUIDE.txt`, 이 보고서·개발일지·정제 결과. 이전 안내와 검사 실패 기록은 당시 사실로 보존하고 후속 결과를 덧붙인다.

## 소스 검사

| 검사 | 결과 |
| --- | --- |
| DB13 보강 검사·기존 거래처 UI·새 필수/자동 구분 | 24통과, 실패0 |
| 공통 UI 라이브러리 | 81통과 |
| 실제 모듈 휠·부모 테마 아래 거래처 창, 다크/라이트 | 4통과 |
| UI 보완 전 실제 소스100% | 46기능 항목 통과 후 캡처에서 테마 충돌 발견. 최종 합격으로 취급하지 않음 |
| 테마/화면 보완 후 실제 소스200% | 등록·연결·백업·복원·별도 프로세스 재실행50항목 통과 |

첫 테마 회귀2건은 실제 다크/라이트 부모 창의 덮어쓰기를 잡았고, 보완 뒤 포함4건이 통과했다. 고유 검사와 배율/환경 반복을 합산하지 않는다. 과거의 ‘기존1실패’는 현재24통과로 해결됐으며, 검사를 지우거나 통과 조건을 느슨하게 하지 않았다.

원시 소스 결과: `.local/input-patch-reference-final.xml`, `.local/input-patch-ui-047.xml`, `.local/input-patch-runtime-final.xml`, `.local/integration-qa/source-flows-160714/result.json`.

## 빌드와 최종 EXE 검사

첫 폴더 `releases/Workdori-0.2.47-input-registration`는 가독성 발견 전 빌드로 보존하며 최종 검증 배포본으로 사용하지 않는다. 최종 대상은 `releases/Workdori-0.2.47-input-registration-final/업무돌이-0.2.47.exe`다. 기존0.2.46 배포본·ZIP은 보존한다.

| 최종 EXE 검사 | 결과 | 범위 |
| --- | --- | --- |
| Qt100% | 7범위·13실행 단계·776항목 통과 | 기준정보50·통합 화면138·업무일지173·달력274·공통 백업58·OCR/출고 연결49·KPP출납34 |
| Qt200% | 2범위·5실행 단계·108항목 통과 | 기준정보50·공통 백업58 |

모든 단계가 실제 frozen EXE·종료코드0이고 실패·시간 초과가 없었다. 저장·정정·취소·미저장 보호·증빙 원본·기존 출고 당시값·이력·실제 통합 백업·복원 오류 시 전체 원복·복원 후 별도 프로세스 재실행·복원 전 돌아가기를 포함한다. Qt200%는 거래처 폼의 화면 경계와 저장 버튼, 복원 승인창의 화면 경계·기존 버튼 구성도 확인했다. 200% 거래처 폼은 입력 본문을 스크롤해 아래 저장 구분을 확인하며 저장·취소 버튼은 고정한다.

달력 별도 배치 관찰은22통과·2비적용이다. 좁은 창은 목록/상세가 좌우로 배치돼 세로60:40 조건이 적용되지 않는 다크/라이트2건이며, 이를 통과로 바꾸거나776기능 항목에 더하지 않았다. 이번 배치 관찰에서 공간 제약·미실행은 없었다.

- 최종 EXE: `releases/Workdori-0.2.47-input-registration-final/업무돌이-0.2.47.exe`
- 크기: **180,579,015바이트**.
- SHA-256: `156468cbe263b0e603b82a81fcaf1aa644d3e009ea717c11810da3bfa5b281c3`
- Windows 파일 버전:0.2.47.0. 현재688개 소스/구성 지문과 빌드 지문이 일치했다.
- 이전 최종0.2.46 배포폴더·실사용 포장폴더·ZIP의236파일 지문이 작업 전후 동일했다.
- 원시 실행 결과: `.local/integration-qa/exe-flows-160934/result.json`(100%), `.local/integration-qa/exe-flows-161505/result.json`(200%).
- [정제 결과](qa/INPUT-PATCH-0.2.47-summary.json). 같은 결과를 최종 배포폴더의 `verification.json`에도 보관했고 해당 범위 검증 후에만 `build.json`의 검증 표시를 확정했다.

실제 합성 화면:

- [보완 전 부모 테마 충돌](../output/design/input-patch-0.2.47-20261123/00-before-parent-theme.png)
- [최종 EXE 필수 입력·정식 구분100%](../output/design/input-patch-0.2.47-20261123/01-customer-ready-100.png)
- [최종 EXE 미완성·임시 구분100%](../output/design/input-patch-0.2.47-20261123/02-customer-draft-100.png)
- [최종 EXE 거래처 폼200%](../output/design/input-patch-0.2.47-20261123/03-customer-ready-200.png)
- [최종 EXE 복원 승인200%](../output/design/input-patch-0.2.47-20261123/04-restore-approval-200.png)

수집 가능한 이번 실행 로그에는 예기치 않은 네이티브 예외 관찰이 없었다. 모든 first-chance 예외를 감시했다는 뜻은 아니며 기존 RPC 원인 미확정은 유지한다.

## 테스트·빌드 재현

모든 명령은 이 저장소와 새 시험 폴더에서 실행한다. 실제 업무 경로를 전달하지 않는다.

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_reference_ui.py src/uni_ocr/tests/test_customer_required_ui.py -q
.venv/Scripts/python.exe -m pytest -c libraries/uni-ui/pyproject.toml libraries/uni-ui/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_input_wheel_focus.py -q

.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.47-NEW-NAME

$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/NEW-NAME/업무돌이-0.2.47.exe reference workspace journal calendar backup module movements
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/NEW-NAME/업무돌이-0.2.47.exe reference backup
```

Windows 검사는 기존 네이티브 검사 잠금으로 직렬 실행한다. 빌드는41개 잠긴 의존성과 기존 로컬 모델2개를 확인하고 새 폴더에만 생성한다. 네트워크 설치·실행 정책/권한 변경은 없다. 실제 EXE 자식에서는 외부 Python PATH·PYTHONPATH·PYTHONHOME을 제외하고 범위별 로컬 프로필과 명시한 시험 DB만 사용한다.

## 유지·미검증

실제 업무 DB·원문·개인 설정은 열지 않는다. 기존 DB13·일지1·달력2의 파일 호환성을 유지하며 새 저장 형식 전환은 없다. 기존 전환 전 전체/SQLite 보관·옛 백업 보존·복원 전 돌아가기 정책도 동일하다.

다른 물리 PC·Python 미설치 클린 PC·실제 Windows DPI/혼합 모니터·물리 입력장치별·장기/대량 실무·별도 단독 출고 EXE·전체 회귀 전수 검사는 이번 범위가 아니다. Qt 배율 검사와 실제 Windows 배율을 구분한다. RPC 내부 원인과 과거 단발성 캡처 원인은 미확정이다. 수집 가능한 로그의 관찰과 기능 통과는 완전한 네이티브 예외 감시/원인 해결을 뜻하지 않는다.

새 ZIP 포장·커밋·GitHub 업로드는 이번 요청 범위에서 하지 않는다.
