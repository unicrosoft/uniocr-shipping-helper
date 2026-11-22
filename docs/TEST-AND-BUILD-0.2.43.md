# 업무돌이0.2.43 / 출고3.61 — 검사·빌드 절차

실제 업무 DB·원문·개인 설정은 사용하지 않는다. 합성 자료를 새 `.local` 폴더에만 만든다.
DB12·업무일지1·달력2·모델/오프라인·기존 배포본을 유지한다. 전체 라이브러리/코어 전수를 불필요하게 반복하지 않는다.

## 관련 자동 검사

```powershell
$env:QA_PLATFORM='offscreen'
.venv/Scripts/python.exe scripts/qa_integration.py module:closing
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
.venv/Scripts/python.exe scripts/qa_integration.py reference
# 필요한 통합 연결 회귀는 module:runtime으로 실행

$env:PYTHONPATH='libraries/uni-data/src;libraries/uniocr/src'
.venv/Scripts/python.exe -m pytest libraries/uni-data/tests/test_proof_review.py libraries/uni-data/tests/test_pallets.py libraries/uni-data/tests/test_query_dates.py -q --basetemp=.local/NEW-related
```

`monthly-closing` scope는 새 데이터/화면 검사만, `module:closing`은 기존 마감 검사까지 포함한다.
실제 Windows 플랫폼 pytest는 QA_PLATFORM을 제거해 실행할 수 있으나, 이번 실행 중 관찰된 네이티브 중단은 통과와 별도로 보고한다.
기존 검사8 기대값 보완·새 fixture 초기 오류와 제품 결함을 구분한다. 실패 로그는 덮어쓰지 않고 별도 실행 폴더에 남긴다.

## 실제 소스·통합 EXE

```powershell
.venv/Scripts/python.exe scripts/verify_integration_exe.py source monthly-closing
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py source monthly-closing

.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.43-monthly-closing-final3
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.43-monthly-closing-final3/업무돌이-0.2.43.exe monthly-closing closing module sales backup
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.43-monthly-closing-final3/업무돌이-0.2.43.exe monthly-closing
```

배포 폴더는 항상 새 이름으로 만들고 기존 폴더를 덮어쓰지 않는다. 새 모델/엔진이나 패키지를 내려받지 않는다.
`monthly-closing` 실제 흐름은 도구 버튼 → 조회/조건 편집·명시 조회 → 범위 확인 → 미리보기 → AJ 근거 → 작은 창 → 정상 종료를 확인한다.
합성 판매·운임·AJ·OCR 후보/원본·일지·반복 달력 자료를 생성하고 통합 백업 무결성 → 일부 교체 실패 원복 → 실제 복원 → 별도 프로세스 재실행을 대조한다.
EXE 검사 PATH에서 Python을 제외하지만 검사 PC 자체에는 개발 Python이 설치돼 있다. 별도 Python 미설치 클린 PC 검증과 구분한다.
Qt200%는 물리 Windows 배율/혼합 모니터 검증과 다르며 좁은 창은 스크롤로 접근한다.

## 최종 결과

| 검사 | 실제 결과 | 근거 실행 |
|---|---|---|
| 기존+신규 마감 | 44통과, 실패/오류/skip0. Windows와 offscreen 모두 확인하며 중복 합산하지 않음 | Windows `run-171708-182022-50d94e64`, offscreen `run-171513-280425-498e9843` |
| 공통 백업 | 98통과 | `run-164304-357137-4354faac` |
| 기준정보·출고·제이엘·OCR 검수 | 194통과 | `run-164707-534092-aed201b2` |
| 통합 연결 회귀 | 146통과/1skip | `run-164751-072500-9564ede0` |
| uni-data 관련 독립 검사 | 증빙·AJ/KPP53통과 + 새 날짜 조회2통과 | `.local/monthly-closing-db12/library-related.xml`, `query-library-final.xml` |

위 고유 검사 총계는537통과/1skip이며, 전체 라이브러리·코어 전수 완료를 뜻하지 않는다. runtime의 `test_menu_capture_cancel_and_native_pixels_keep_shipping_data`는 offscreen에서 실제 Windows desktop이 필요해 미실행이다. 실제 EXE module49항목의 네이티브 캡처/취소/픽셀 검사는 별도 결과이며 이 pytest를 통과로 바꾸지 않는다.

원래 HEAD53db1ce와 현재 pytest는 제한 환경(AppContainer1/RID4096/elevated0)에서 RPC0x8001010d 뒤 종료를 재현했다. 일반 Windows 사용자 환경(AppContainer0/RID8192/elevated0)에서 현재44건은 정상 통과했다. 관리자로 실행하거나 제품 권한을 바꾸지 않았다. 제한 실행 EXE의 트레이/전역단축키 실패, 시험 소유 백업 재실행의 수동 중단, 동시 GUI 잠금으로 미실행한 요청은 원시 결과로 보존한다. 일반 환경에서 후속 통과했어도 과거 진단의 내부 COM 원인은 미확정이다.

100건을 넘는 합성 판매의212개 품목 행과 정확한 큰 수 소계/미리보기를 검증했다. 최종 Windows 표본에서 단일 조회0.125초였다. 이는 해당 합성 자료·PC의 측정값이며 장기/대량 실무 성능 보장이 아니다.

최종 EXE 결과·파일 지문·공간 제약·미검증 범위는 아래와 `qa/MONTHLY-CLOSING-DB12-summary.json`에 기록한다. 생성만 성공한 백업을 복원 통과로 세지 않는다.

### 최종 통합 EXE

- 배포: `releases/Workdori-0.2.43-monthly-closing-final3/업무돌이-0.2.43.exe`.
- SHA256: `2e17f83370d9deb2ac167443b40351a4daab904d4d954b153b7a1b2be11c2135`.
- Qt100%: `exe-flows-172119` 10단계290항목 통과. 신규마감68/기존마감67/OCR·캡처·트레이·단축키 등module49/판매56/기존백업50이다.
- Qt200%: `exe-flows-172630` 신규마감 생성·재실행2단계68항목 통과. 반복한68항목을 새 고유 기능 수로 더하지 않는다.
- 신규마감 흐름은 전체 DB 논리값·원본 해시·OCR후보1O·당시 수기값·모든 예외 행을 실제 통합복원/별도 프로세스 재실행 후 대조했다. 일부 파일 교체 후 주입 실패의 네 파일 원복을 확인했다. 기존백업50항목에서 실제 백업UI/복원·재실행/복원 전 상태로 돌아가기·재실행을 확인했다.
- 최종 실행은 일반 사용자/AppContainer0/RID8192/elevated0. 가용 로그에서 네이티브 예외코드 관찰0이지만 모든 first-chance 예외가 없거나 기존RPC가 해결됐다는 의미는 아니다.
- 최종659파일의 빌드 source manifest와 현재 코드를 대조했고, 이전0.2.42EXE/안내 및 두 기존 모델 지문도 불변이다. 중간 `monthly-closing`, `monthly-closing-final2` 폴더는 보존하되 최종 전달본과 구분한다.
- 화면: `output/monthly-closing-0.2.43/create-sales-qt100.png`, `create-freight-aj-qt100.png`, `create-preview-qt100.png`, `create-aj-unreviewed-qt100.png`, `create-small-qt100.png`과 같은 이름의qt200파일. 실제Qt 클라이언트 캡처이며 Windows 전체 데스크톱 캡처가 아니다.
- Qt200%/작은 창에서는 상단 조건과 자료를 세로 스크롤하고 표는 가로 스크롤한다. 하단 조작은 고정된다. 공간 제약이 없어졌거나 모든 열을 동시에 볼 수 있다고 판정하지 않는다.
- 다른PC/Python미설치클린PC·물리Windows배율/혼합DPI·실제업무DB 전환/장기실무·대량성능·회사양식/실제프린터·전체코어/라이브러리 전수는 미검증이다. 단독EXE·ZIP·커밋/게시를 하지 않았다.
