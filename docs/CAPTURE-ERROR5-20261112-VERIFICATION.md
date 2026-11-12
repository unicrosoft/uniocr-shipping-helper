# 캡처 드래그 Windows 오류 5 원인 확인

2026-11-12 · 업무돌이 0.2.11 / 출고도우미 3.46 · 제품 수정·새 빌드 없음

## 결론

이번 오류는 **제한된 검사 실행 환경에서 검사용 마우스 이동이 거부된 현상**으로 분류한다. 동일 소스와 기존 통합 EXE는 데스크톱 입력 접근이 허용된 일반 사용자 실행에서 실제 드래그·캡처·OCR·이미지 복사를 통과했다. 제품의 캡처 결함을 재현하지 못했으므로 제품 로직, 권한 요구, 타이머, 테스트 성공 조건을 변경하지 않았다.

관리자 실행, Windows 보안·개인정보 설정 변경, 데스크톱 전환, 접근 제어 완화는 하지 않았다. 화면 잠금을 원인으로 단정하지 않는다. 제한된 실행에서의 실패 결과도 보존한다.

## 원인과 제품 경계

실패한 기존 검사는 `modules/runtime/tests/test_actual_modules.py`의 `test_menu_capture_cancel_and_native_pixels_keep_shipping_data`다. `CaptureTestInput.move()`에서 `SetPhysicalCursorPos(80, 80)`가 거짓과 오류 5를 반환했다. 드래그 시작 전이므로 이후 마우스 누름·픽셀 비교·캡처 OCR 검사는 도달하지 못한다. 앞선 캡처 준비·Esc 취소·원래 탭과 원문 유지 확인은 통과했다.

`qa_capture_input.py`는 명시적인 검사에서만 사용한다. 실제 제품의 `CaptureOverlay`는 사용자의 마우스 이벤트를 받고 `WindowsCapture.cursor()`로 실제 위치를 읽는다. 제품이 커서를 강제로 이동시키는 경로는 없다. API 반환값과 오류는 `use_last_error=True`로 읽고 있었으며, 실패를 누락하거나 잘못된 성공으로 판정한 결함도 발견하지 못했다.

현재 검사 프로세스의 권한 메타데이터를 읽기 전용으로 비교했다.

| 실행 환경 | AppContainer | 무결성 RID | 관리자 승격 | 동일 캡처 검사 |
| --- | --- | --- | --- | --- |
| 제한된 검사 실행 | 예 | 4096 (낮음) | 아니오 | 오류 5 재현 |
| 데스크톱 입력 접근을 허용한 실행 | 아니오 | 8192 (일반 사용자) | 아니오 | 통과 |

두 실행 모두 `IsTokenRestricted`는 거짓이었다. 이 값만으로 Windows 격리 여부를 판단하면 안 되므로 AppContainer와 무결성 수준을 별도로 기록했다. 어떤 보안 객체의 개별 ACL이 최종 거부했는지까지는 특정하지 않았다. **실행 환경 차이에 따른 입력 접근 실패**라는 판정은 동일 테스트의 비교와 실제 EXE 결과를 근거로 한다.

Windows 커서 이동 API는 성공 여부와 오류를 별도로 반환한다([Microsoft API 문서](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setphysicalcursorpos)). 무결성 수준과 AppContainer는 접근 경계를 만드는 Windows 기능이다([무결성 제어](https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control), [AppContainer](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation)). 이는 관측 결과의 참고 설명이며 이 PC의 개별 보안 정책을 추측하는 근거로 사용하지 않는다.

## 실제 검증 결과

| 검사 | 결과 | 증거 |
| --- | --- | --- |
| 제한된 실행에서 기존 캡처 검사 | 1실패, 오류 5 재현 | `verification/capture-error5-limited-20261112.xml` |
| 일반 사용자 실행에서 같은 검사 | 1통과 | `verification/capture-error5-desktop-20261112.xml` |
| 일반 사용자 실행에서 기존 모듈 회귀 전체 | 30통과 | `verification/capture-error5-runtime-20261112.xml` |
| 검사용 입력의 거부·잘못된 좌표·시간 초과·마우스 해제 처리 | 13통과 | `verification/capture-error5-qa-20261112.xml` |
| 기존 통합 EXE, Qt 100% | 45확인 통과 | `verification/capture-error5-exe-20261112-134949-228/scale-1/result.json` |
| 같은 EXE, Qt 200% | 45확인 통과 | `verification/capture-error5-exe-20261112-134949-228/scale-2/result.json` |

자동 검사 고유 항목은 43개다. 한 개의 캡처 비교 검사와 배율별 EXE 확인을 중복 기능 수로 합산하지 않는다. 제한 환경의 1실패를 통과로 바꾸거나 삭제하지 않았다.

EXE는 개발 Python 경로를 제외하고 기존 `--verify-module` 진입점으로 실행했다. 기본 캡처 단축키 등록, 설정 변경, 중복 실행 후 미저장 설정 유지, 트레이 숨김, 설정한 전역 단축키 `Ctrl+Shift+F3`로 캡처 시작, Esc 취소와 원문 복원, 실제 물리 좌표 드래그를 확인했다. 기본 `Ctrl+F2` 키 입력 자체를 별도로 재주입한 검사는 아니다.

실제 캡처는 합성 화면의 720×220 영역과 바이트 단위로 같았고, OCR 입력 크기·클립보드 이미지도 일치했다. 기존 로컬 OCR이 `Hello`를 인식했다. 기존 검사에 포함된 원문·부분 복사, 다중 페이지 PDF·선택 복원, 영역 재인식 취소, 출고 등록, 증빙 확인, 체크리스트 저장과 재열기도 함께 통과했다.

권한 메타데이터: `verification/capture-error5-token-limited-20261112.json`, `verification/capture-error5-token-desktop-20261112.json`. 입력을 보내거나 설정을 바꾸지 않는 읽기 전용 진단이다.

## 보존과 배포

실제 업무 DB는 열지 않았다. 기존 검사의 새 시험 폴더·합성 문서·시험 DB·시험 설정·메모리 자동실행 백엔드를 사용했다. 회사 원문은 시험 자료로 사용하지 않았으며 외부로 전송하지 않았다. 제품의 오프라인 처리와 DB 형식 7은 그대로다.

기존 배포 소스 명세 447파일은 현재 파일과 모두 일치한다. 통합 EXE SHA256은 `ABF966DD7EC98865679265AF890F340AB82410EA085B19AD4166169E3D0CFA8B`로 유지했다. 기존 배포 폴더와 그 안내·빌드 메타데이터도 덮어쓰지 않았다.

제품 수정이 없어 새 EXE는 만들지 않았다. 사용 파일은 `releases/Workdori-modules-0.2.11-tabs-final/업무돌이-0.2.11.exe`다. 이번에 저장한 것은 조사·검증 기록과 절차이며 커밋·업로드는 하지 않았다.

## 재현 절차와 제한

프로젝트 루트에서 새 시험 폴더를 사용하고, Windows 화면을 사용하는 다른 검사와 동시에 실행하지 않는다.

```powershell
./.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini `
  modules/runtime/tests/test_actual_modules.py::test_menu_capture_cancel_and_native_pixels_keep_shipping_data `
  -vv -s --basetemp=.local/capture-environment-comparison-new `
  --junitxml=verification/capture-environment-comparison-new.xml
```

실제 EXE 확인은 같은 파일의 기존 `--verify-module <새 시험 폴더>` 진입점을 사용한다. Qt 배율 1과 2를 별도 자식 프로세스 환경에 지정하고, 각 결과의 `passed`, `frozen`, `business_database_used`, 개별 확인과 오류를 함께 확인한다. 실제 이번 실행 절차는 `.local/capture-error5-exe-check.ps1`과 위 EXE 보고서에 남겼다. 이 절차는 기존 배포 메타데이터를 수정하지 않는다.

제한된 실행에서 오류 5가 발생하면 해당 실행은 실패로 기록한다. 데스크톱 입력 시험을 허용한 별도의 일반 사용자 실행과 비교하며, 관리자 실행이나 제품 보안 완화로 해결하지 않는다. 제품 자체에 권한 재시도·자동 승격을 추가하지 않는다.

물리적으로 서로 다른 DPI의 다중 모니터, 다른 PC, 실제 회사 요청서, 장시간 연속 캡처는 이번에 검증하지 않았다. Qt 200% 실행을 Windows 디스플레이 설정 변경이나 물리 혼합 DPI 검증으로 간주하지 않는다.
