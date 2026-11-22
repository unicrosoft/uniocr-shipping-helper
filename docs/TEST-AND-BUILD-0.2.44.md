# 업무돌이0.2.44 / 출고3.62 — 연간 마감 시험·빌드

합성 자료와 명시적 별도 시험DB만 사용한다. 제품의 저장 형식12·일지1·달력2와 기존 모델·오프라인 정책을 유지한다.

## 관련 소스 검사

```powershell
$env:QA_PLATFORM='offscreen'
.venv/Scripts/python.exe scripts/qa_integration.py annual-closing
.venv/Scripts/python.exe scripts/qa_integration.py module:closing
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
.venv/Scripts/python.exe scripts/qa_integration.py reference
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
```

Windows 실제Qt 소스검사는 QA_PLATFORM을 제거한 일반 사용자 환경에서 실행한다. 이전 검증에서 제한환경의 RPC/네이티브중단·단축키/트레이 실패가 관찰됐으므로 환경·제품·검사기 문제를 구분한다. 제품 권한상승/보안우회는 추가하지 않는다.
DB12 실제 연결과 원본/당시 금액을 검증하며 전체 라이브러리/코어 전수를 불필요하게 반복하지 않는다. 기존 offscreen 캡처 skip은 실제 실행과 구분한다.

## 실제 통합 EXE

```powershell
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.44-annual-closing-final3
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.44-annual-closing-final3/업무돌이-0.2.44.exe annual-closing module
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.44-annual-closing-final3/업무돌이-0.2.44.exe annual-closing
```

폴더는 매번 새 이름을 사용한다. 기존 배포를 덮어쓰거나 자동 실행 설정·실제 사용자 경로를 바꾸지 않는다.
실제 도구메뉴 → 연도/그룹/월 → 원기록 → 저장근거 → 미확인 → 조회전체 미리보기 → 정상종료를 검사한다.
합성 판매/연도경계/윤년/수기값·원본/증빙OCR후보·업무일지·반복달력을 보관하고 통합백업 무결성 → 부분교체 주입실패 원복 → 실제복원 → 별도프로세스 재실행 대조를 수행한다. 기존 백업UI의 복원 전 상태로 돌아가기도 별도로 검사한다.
EXE 자식 PATH는 Python을 제외하지만 개발PC에는 Python이 설치돼 있다. Python 미설치 클린PC와 동일하게 검증한 것이 아니다.
Qt scale2와 물리Windows DPI/혼합모니터는 별개다. 작은 창에서 모든 열/행이 동시에 보이는 것을 주장하지 않는다.
AJ 미확인 그룹 문구 보완 전final2파일의 `annual-closing monthly-closing module sales backup` 실행은 넓은 연계 회귀로 별도 보관한다. 해당 문구/검사 외 나머지 코드가 동일한 최종파일은 변경된 연간 흐름(실제 복원/재실행 포함)과 실제 통합모듈을 집중 검증하며, 중간후보의 항목 수를 최종파일 검증 수로 합치지 않는다.

## 실제 결과

실행한 결과만 후속 표와 정제JSON에 기록한다. 위 명령이 문서에 있다는 이유로 실행/통과로 판정하지 않는다.

| 소스 검사 | 결과 | 근거 실행 |
|---|---|---|
| 기존/월간/연간 마감 | 61통과 | offscreen `run-180030-908238-b08e7346`, Windows `run-180138-190294-824afbad` |
| AJ 미확인 그룹 문구 후 연간 집중 | 17통과 | offscreen `run-180523-664020-58c0f624` (위61과 중복) |
| 공통백업·옛백업 보존/연간조회 | 104통과 | `run-175324-787478-284a2e77` |
| 기준정보·출고·제이엘·OCR 검수 | 194통과 | `run-175334-924610-bb63479e` |
| 통합 연결 | 146통과/1skip | `run-175345-274066-12ca1904` |

고유 선택 검사505통과/1skip이며, 플랫폼 반복과 집중17건을 중복 합산하지 않는다. 전체 코어/라이브러리 전수는 아니다.
공통백업의 duplicate manifest 음성시험은 의도한 손상ZIP 생성 경고1을 냈다. runtime의 `test_menu_capture_cancel_and_native_pixels_keep_shipping_data`는 offscreen에서 미실행이다. 별도 실제EXE module 프로브의 네이티브 캡처/취소/픽셀 결과와 구분한다.
최초 연간 집중 검사는13통과/3실패였고 새 검사의 세금 그룹/선택 범위 기대값을 보완했다. 기존 제품 규칙을 바꾸거나 검사를 삭제하지 않았다. 초기 소스UI 76항목은 행 높이 보완 전 결과이므로 최종파일 검증과 구분한다.
현재 합성 대량 표본은 기존12행에 추가202품목행을 조회했고, Windows 단일 조회 약0.156초였다. 조건 전체/정확한 큰 수를 검사한 표본이며 실무 대량/장기 성능 보장이 아니다.

### 실제 배포 파일과 결과

- 전달파일: `releases/Workdori-0.2.44-annual-closing-final3/업무돌이-0.2.44.exe`.
- SHA256: `20b13d78d0f85abb1c8823c8286a17a28c42e22a6db44ff30d0e6435265f4076`.
- 최종Qt100%: `exe-flows-180927`,3프로세스125항목(연간76+module49) 통과.
- 최종Qt200%: `exe-flows-181006`,연간2프로세스76항목 통과.
- 최종 연간흐름은 실제 통합보관·일부교체 주입실패 네파일원복·실제복원·별도재실행의 전체DB논리값/원본/금액·이력/일지·달력 대조를 포함한다. 생성만으로 복원 성공을 판정하지 않는다.
- final2의 넓은회귀 `exe-flows-180401`은10프로세스299항목, `exe-flows-180852`는Qt200%연간76항목 통과다. 해당 파일에서 기존백업UI의 복원/돌아가기/재실행도 검사했다. 최종과의667소스 manifest차이는 연간미확인 표시와 검사 두파일이며 다른 모듈/백업코드는 동일하다. 이299를 최종파일125항목과 섞지 않는다.
- 첫후보 `Workdori-0.2.44-annual-closing`은 행높이 보완 전파일로 전달하지 않는다. 모든후보/기존배포본을 별도 보존했다.
- 최종가용로그에서 네이티브예외코드는 관찰되지 않았다. 이전RPC 내부원인 해결 또는 모든 first-chance 예외 부재를 입증하지는 않는다.
- 최종667파일 지문 일치·이전0.2.43EXE/안내·두모델 불변을 확인했다. Qt100/200 합성 실제화면16장은 `output/annual-closing-0.2.44-final3`에 보관한다.
- 미검증: 실제업무DB 전환/장기실무·다른PC/Python미설치클린PC·물리Windows DPI/혼합모니터·대량DB 성능·회사양식/실제프린터·전체코어/라이브러리전수. 작은창/Qt200%에서 스크롤 없이 모든열/12개월이 동시에 보인다는 주장은 하지 않는다.
- 단독EXE·ZIP·Git커밋/게시를 하지 않았다. 정제결과는 `qa/ANNUAL-CLOSING-DB12-summary.json`.
