# 업무돌이0.2.41 OCR 작은창 패치 — 시험·빌드

## 보호 조건

실제 업무 DB/원문/개인 설정을 열지 않는다. 별도 시험 경로와 합성 문서를 사용한다. 기존DB11·일지1·달력2·ZIP1·uni-data0.6.0·모델/엔진·백업 규칙은 유지한다. 제품 수정은 내장 검수창의 기존 스크롤 적용 조건과 버전 정보에 한정한다.

## 변경 전후 재현

일반 사용자 Windows 문맥에서 실행한다. 관리자 권한으로 앱을 실행할 필요가 없다. 제한 AppContainer 결과나 offscreen 통과를 실제 Windows 통과로 취급하지 않는다.

```powershell
$env:QA_PLATFORM='windows'
$env:PYTEST_ADDOPTS='-k test_review_balanced_source_fixed_save_notes_and_manual_source_focus'
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
Remove-Item Env:PYTEST_ADDOPTS
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
```

원래2개 크기 단언을 그대로 유지한다. 추가 검사는 다크/라이트의4구역 전환,936×468 유지, 하단 조작 접근, 크기 복귀, 미저장 입력/원문/DB 불변을 확인한다.

## 관련 입력·계산 검사

```powershell
$env:QA_PLATFORM='windows'
$env:PYTEST_ADDOPTS='-k "request_review or review_workspace or shipment_calculation or request_layout or classification_review"'
.venv/Scripts/python.exe scripts/qa_integration.py core
Remove-Item Env:PYTEST_ADDOPTS
```

파일/단위 검사의 실제 결과와 미실행 범위를 기록한다. 독립 라이브러리 전체 검사는 저장 코드가 바뀌지 않아 이번에 반복하지 않는다.

## 새 통합 EXE

```powershell
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.41-ocr-small-window
```

기존 폴더를 덮어쓰지 않는다. 기존 의존성/모델 지문을 확인하고 내려받기/새 설치는 하지 않는다.

## EXE 저장·재실행 및 배율

최종 실행기는 기존 `--verify-review-workspace`를 사용해 합성 문서를 실제 기존 모델로 인식한 뒤 별도 시험DB에 저장하고, 별도 프로세스에서 동일 자료를 읽어 원문/좌표/입력/이력을 대조한다. Python을PATH에서 제외하고 실행하지만 다른Python미설치PC 검증으로 주장하지 않는다.

검증할 내용은 다크/라이트, 넓은/작은창, 원본200논리px, 저장48px,4구역 전환·스크롤, 원본크게복귀, 미저장 메모 취소 보호, 명시 저장/원문 보존이다. Qt100/200 결과를 별도로 기록한다.

[원인·결과·배포 제한](OCR-SMALL-WINDOW-0.2.41.md)에 최종 EXE 경로/지문/실행 결과를 기록한다. 기존0.2.40 배포본과 초기 실패를 보존한다. 이번에는 Git커밋/업로드·ZIP을 수행하지 않는다.


최종 EXE 실행 명령(두 배율을 별도 실행):

```powershell
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.41-ocr-small-window/업무돌이-0.2.41.exe review
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.41-ocr-small-window/업무돌이-0.2.41.exe review
```

실제 최종 결과는 Windows runtime144·관련 입력offscreen59·원래/추가focused4 통과, 같은EXE Qt100/200 각각69확인(각 생성/별도재실행2단계) 통과다. 기존 라이브러리 전체나 이전14범위 전체 EXE 검사를 이번에 반복했다고 해석하지 않는다.
