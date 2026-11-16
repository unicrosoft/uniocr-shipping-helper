# 업무돌이 0.2.29 / 출고도우미 3.51 — 시험·빌드

기존 한국어 모바일 모델 두 개와 저장 형식을 유지한다. 실제 업무 자료 대신 별도 시험 폴더만 사용한다. 각 출력 폴더는 새 이름을 지정하며 기존 배포본을 덮어쓰지 않는다.

## 관련 자동 검사

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_request_item_boundaries.py src/uni_ocr/tests/test_request_layout.py src/uni_ocr/tests/test_request_tables.py src/uni_ocr/tests/test_request_dates.py src/uni_ocr/tests/test_request_dictionary.py src/uni_ocr/tests/test_request_storage.py src/uni_ocr/tests/test_request_document.py -q --basetemp=.local/request-items-new --junitxml=.local/request-items-new.xml
```

256개 통과. 기존 행별 출고 GUI 검사 2개는 별도로 실패하고 수정 전에도 재현된다. 이를 제외해 전체 통과라고 보고하지 않는다. 실패 내용은 `REQUEST-ITEMS-3.51-VERIFICATION.md`에 구분했다.

## 별도 빌드

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.29-request-items-new -Modules menu,shipping
```

고정 의존성 38개와 제품 모델 2개의 해시 검증 후 기존 PyInstaller spec으로 빌드한다. 서버형 비교 모델은 포함하지 않는다. 결과는 `업무돌이-0.2.29.exe`, `출고도우미-3.51.exe`다. 빌드 성공과 실제 실행 검증은 구분한다.

## 실제 EXE의 좁은 연결 검사

실제 Windows 데스크톱에서 순차 실행한다. `QT_QPA_PLATFORM=offscreen`은 제거하고 배율별 새 경로를 사용한다. 검사 전용 옵션은 루트 밖 DB 열기를 거부하며 세 모듈 DB·설정 경로를 시험 폴더로 명시한다. 시작프로그램은 메모리 대역, 트레이는 미사용이다.

```powershell
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
$env:QT_SCALE_FACTOR='1'
& './releases/Workdori-0.2.29-request-items-new/업무돌이-0.2.29.exe' --verify-request-items .local/request-items-menu100-new
& './releases/Workdori-0.2.29-request-items-new/출고도우미-3.51.exe' --verify-request-items .local/request-items-shipping100-new
$env:QT_SCALE_FACTOR='2'
& './releases/Workdori-0.2.29-request-items-new/업무돌이-0.2.29.exe' --verify-request-items .local/request-items-menu200-new
& './releases/Workdori-0.2.29-request-items-new/출고도우미-3.51.exe' --verify-request-items .local/request-items-shipping200-new
```

각 프로세스 종료 후 result.json의 passed/frozen/오류/각 항목과 스크린샷을 확인한다. 이 검사는 복사·캡처·Tab/전역 단축키 검사나 증빙/배차 전체 흐름 검사를 대신하지 않는다. Windows 디스플레이 설정 자체를 변경하는 시험도 아니다.

이번 로컬 조율기는 `.local/run-request-item-native.py`이며 자식에게만 새 LOCALAPPDATA/APPDATA/TEMP 경로를 지정하고 EXE 실행 시 외부 Python 경로를 제거한다. 실제 Python 미설치 PC에서 검증된 것으로 확대하지 않는다.

저장 후 DB 연결을 닫고 같은 프로세스에서 재열어 전체 출고와 원본 접근을 대조한다. 별도 프로세스에서 동일 DB를 재검증한 시험과 구분한다.

## 파일 보존 확인

빌드 폴더의 source.json을 현재 소스와 대조하고 build.json의 EXE SHA-256과 실제 파일을 대조한다. 기존 0.2.28 EXE SHA-256은 `901538e20dcdb41c2e283d12a02cbc6d117f066342574934cff331c2ae96a807`을 유지한다.

이 저장소는 역사적 해시를 보존하려고 CRLF도 원래 바이트로 추적하므로 공백 확인은 `git -c core.whitespace=cr-at-eol diff --check`를 사용한다. 줄바꿈을 일괄 변환하지 않는다.
