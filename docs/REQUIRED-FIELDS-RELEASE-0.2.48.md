# 업무돌이 0.2.48 / 출고도우미 3.66 — 공통 필수 입력 적용 배포

2026-11-24. 앞선 공통 적용은 소스에만 있었고 사용자에게 제공한0.2.47 ZIP에는 포함되지 않았다. 이번에는 그 변경을 새 EXE로 빌드하고 실제 EXE 검증 후 별도 실사용 ZIP에 넣었다.0.2.47의 기존 포장 파일114개는 SHA-256 대조로 보존을 확인했다.

## 실제 반영

우리 업체·거래처·납품 장소·제품/규격·현재 단가·AJ 전표에 필수 빨간 별표와 자동 임시/정식 구분을 적용했다. 저장 버튼을 직접 눌러야 실제 쓰기를 수행한다. 호버 휠 보호도 포함한다.

- 신규 우리 업체는 업체명·문서 표기명·사업자번호가 필수이며 기존 두 업체 예외는 유지한다.
- 거래처는 이름·사업자번호, 장소는 소속 거래처·주소·담당자·연락처가 필수다. 장소명은 선택이다.
- 제품은 제품명, 현재 단가는 거래처·제품·금액이 필수다. 입력한0원은 공백과 구분한다.
- AJ는 기존 필수 항목과 정정 사유를 유지하며 수량 검수·실제 이동·마감은 별도 조작이다.

형식·중복·연결·숫자 오류는 기존 저장 계층에서 차단한다. 장소의 소속 거래처와 단가의 거래처/제품은 임시 저장에도 필요한 기존 연결이다. 가짜 연결을 만들지 않는다.

출고·KPP·달력·업무일지의 별도 초안 저장과 통합 백업 확장은[전체 설계](ALL-FORMS-DRAFT-DESIGN.md)만 존재하며 이번에 구현하지 않았다. 모든 화면에 새 초안 기능을 추가했다고 보고하지 않는다.

## 검증

소스·공통 부품: forms 59통과 / common-ui 83통과 / runtime 4통과 / native100 20통과 / native200 20통과. Windows 네이티브 입력창20검사를 각 배율에서 실행했다. 관련 회귀 검사와 중복되는 검증을 고유 기능 수로 합산하지 않는다.

| 실제 EXE | 별도 프로세스 단계 | 검사 |
| --- | --- | --- |
| Qt100% | 17 | 874 통과 |
| Qt200% | 9 | 207 통과 |

100% 범위: 기준정보·제품/단가·AJ/기존장부·현재KPP출납·출고/OCR작업공간·업무일지·달력·공통백업·통합모듈.200%는 기준정보·제품/단가·AJ/기존장부·공통백업에 집중했다. 저장·재실행·전체 백업/복원 후 값과 이력을 대조했다. 출고·KPP·증빙 등의 자동 완료를 추가하지 않았다. 월력 배치 별도 판정은 {'pass': 22, 'not_applicable': 2}로, 적용 대상이 아닌 배치도 통과와 구분한다.

실행마다 별도 로컬/로밍 설정·임시 경로와 시험 DB를 지정했다. EXE 자식 프로세스의 PATH에서 외부Python 경로를 제외했다. 개발 PC에는 Python이 설치되어 있으므로 Python 미설치 클린PC 검증을 뜻하지 않는다. 실제 업무DB·원문·개인 설정을 사용하지 않았고 기존2개OCR모델을 그대로 사용했다.

합성 화면: [장소100%](../output/design/required-fields-0.2.48-20261124/100-places-ready.png), [장소200%](../output/design/required-fields-0.2.48-20261124/200-places-ready.png), [AJ100%](../output/design/required-fields-0.2.48-20261124/100-aj-form.png).

## 데이터·포장

출고DB13·업무일지1·달력2·통합백업1 유지. 저장 계층·마이그레이션·백업 정책을 바꾸지 않았다. 기존 백업 호환성·당시 값·원문·증빙 연결·완료/정정 이력을 기존 규칙으로 유지한다.

새 EXE: `releases\Workdori-0.2.48-required-forms\업무돌이-0.2.48.exe` (180,581,976bytes), SHA-256 `0a27945b3a6762d75bad81aa7bce7e991408db997727a4607c943fd545f0a566`.

실사용 ZIP: `releases\업무돌이-0.2.48-실사용-20261124.zip` (180,132,592bytes), SHA-256 `a3cbc2f0be114587bee47a2d71234cae201faebf9318d3a885850271c6ffd646`. 총113파일: EXE·상세/시작/DB13/배포 안내·기존 라이선스. 업무DB·원문·증빙·개인 설정·시험 자료·원시 진단/검증JSON·소스·캐시·별도 모델을 제외했다. ZIP CRC·경로/중복·새 폴더 압축 해제 후113개 전부의SHA-256을 원본 포장 폴더와 대조했다. 이전 ZIP과 포장 폴더도 변경되지 않았다.

압축 해제한 EXE도 새 시험 프로필에서 실제 실행해 통합모듈49항목을 확인하고 정상 종료했다. 외부Python경로 제외·frozen=true·종료코드0이며 실행 후 포장113파일 지문이 그대로다. 전체 흐름을 모두 다시 반복한 결과는 아니며, 위 배율별 업무검사와 동일EXE 지문을 대조했다. 근거 [포장·실행 결과](qa/PORTABLE-0.2.48-summary.json).

## 재현 절차

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_reference_ui.py src/uni_ocr/tests/test_customer_required_ui.py src/uni_ocr/tests/test_catalog.py src/uni_ocr/tests/test_pallet_ui.py src/uni_ocr/tests/test_required_entry_forms.py -q
.venv/Scripts/python.exe -m pytest -c libraries/uni-ui/pyproject.toml libraries/uni-ui/tests -q
.venv/Scripts/python.exe -m pytest modules/runtime/tests/test_input_wheel_focus.py -q
# Windows100%/200%:각각 별도 프로세스·시험 LOCALAPPDATA/APPDATA/TEMP로 실행
$env:QT_QPA_PLATFORM='windows'
$env:QT_SCALE_FACTOR='1' # 次は2
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_required_entry_forms.py -q
.venv/Scripts/python.exe scripts/build_integration_release.py NEW-UNUSED-RELEASE-NAME
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py 'releases/NEW-UNUSED-RELEASE-NAME/업무돌이-0.2.48.exe' reference catalog pallets movements workspace journal calendar backup module
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py 'releases/NEW-UNUSED-RELEASE-NAME/업무돌이-0.2.48.exe' reference catalog pallets backup
```

빌드 전 환경41개 잠금 의존성과 기존 모델2개 확인. 빌드 시 소스 지문을 기록하고 EXE 검사 완료 후 현재 소스와 일치함을 다시 확인한다. 기존 이름을 재사용하지 않는다. 자동검사 전용 플래그·합성자료 검사는 정상 사용자 흐름의 대체 기능이 아니다.

## 미검증·제한

200% 최초 실행(`.local/integration-qa/exe-flows-080050`)에서 AJ 복원의 `os.replace`가 접근 거부로 실패했다. 제품UI 검사는 그 전까지 통과했지만, 해당 실행은 실패로 보존했다. 일부 현재 파일이 복원 전 지문과 달랐고 활성 복구 보관본이 남아 있었다. 보관본 네 역할의 지문과 무결성을 먼저 확인한 뒤, 별도 조사 프로세스에서 기존 `recover_pending` 함수를 명시적으로 실행해 네 구성 모두 복원 전 지문과 같음을 확인했다. DB13/일지1/달력2 무결성·외래키도 정상이다. 실패한 원래 프로세스 안에서 즉시 복구 완료한 것으로 표현하지 않는다. 재시도 전 시점의 Restart Manager 조회는 정상 반환했지만 점유 프로세스는 없었다. 이는 실패 당시 점유 주체의 증거가 아니다. 환경·검사기·제품 중 원인 귀속은 미확정이며, 제품/검사 조건 변경이나 임의 자동 재시도·권한 완화 없이 새 묶음에서 재검증했다. 근거 `.local/required-048/restore-denial.json`.

다른 물리PC·Python 미설치 클린PC·실제Windows배율·혼합모니터·기업정책·장기 실무는 미검증이다. Qt배율 검사는 실제 모니터환경 전체 검증과 다르다. 기존 RPC와 과거 단발성 캡처 문제의 내부 원인은 미확정이다. 이번 수집 가능 로그의 관찰과 전체 첫예외 감시를 동일시하지 않는다. 전체 회귀 스위트를 전부 반복한 결과는 아니다.

새 폴더에 풀어도 기본 설정과 업무일지/달력 저장 위치가 자동 분리되지는 않는다. 시험은 업무 자료가 없는 별도Windows사용자나 명시적 시험 저장소에서 한다. 통합복원은 기존 자료 묶음/경로의 보호를 유지하며 다른PC로의 자동 자료 이전을 지원한다고 해석하지 않는다.

근거: [정제EXE결과](qa/REQUIRED-FIELDS-0.2.48-summary.json), 로컬검사`.local/required-048`, 실행보고`.local\integration-qa\exe-flows-075425` 및 `.local\integration-qa\exe-flows-080305`, 포장보고`.local/portable-0.2.48-20261124/package-report.json`.
