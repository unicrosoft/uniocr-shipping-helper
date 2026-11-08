# 페이지 모듈과 메뉴판

업무돌이는 `PageSpec`을 받는 메뉴판이다. OCR/출고/DB를 import하지 않는다.
`desktop_composition.DesktopComposition`이 별도로 저장소·설정·페이지를 연결한다.

| 책임 | 코드 |
| --- | --- |
| 공통 디자인·일반 컨트롤·메뉴·창 이벤트 | `libraries/uni-ui` |
| 캡처·트레이·단축키·단일 실행·선택적 자동 실행 | `libraries/uni-desktop` |
| OCR 엔진·Word·숫자 후보 규칙 | `libraries/uniocr` |
| DB 접근·저장 계약·기존 업무 규칙 | `libraries/uni-data` |
| 실제 OCR 페이지·작업 컨트롤러 | `src/uni_ocr/ocr_page.py`, `ocr_runtime.py` |
| 실제 출고 페이지·요청서 워크플로 | `src/uni_ocr/shipping_page.py`, `shipping_controller.py` |
| 메뉴판 | `src/uni_ocr/workdori_app.py` |
| 별도 조립부 | `src/uni_ocr/desktop_composition.py` |

`OCRController(host, settings_store, startup_manager=...)`는 QMainWindow가 아니다.
같은 `OCRPage`와 worker를 단독 창과 메뉴판에서 사용한다. 작업 결과는 GUI 스레드의
구체적인 QObject 수신부 `OCRDelivery`를 통해서만 화면에 전달한다.
인식 엔진과 알고리즘은 기존 라이브러리 구현을 그대로 사용한다.

`ShippingPage(store, settings_path=..., ports=...)`는 저장소를 빌려 사용한다.
페이지가 임의 DB를 찾거나 생성·전환·닫지 않는다. OCR 문서 등록·공통 복사·창 복원·종료는
명시적인 `ShippingPorts`로 연결한다. 단독 UI에서는 OCR 전체 창을 불러오지 않는다.
`may_leave`는 검수/미저장 편집 중 전환을 거부하며, 종료는 기존 확인 절차를 거친다.

조립부는 `mode='ocr'|'shipping'|'menu'`를 지원한다. 저장소와 설정 경로는 필수 주입한다.
출고 단독 모드에는 기존 OCR 기능을 보조 페이지로 제공하지만, OCR 전체 창을 상속하지 않는다.
`mode='ocr'`에는 DB가 필요 없다. 실제 업무 DB나 기본 저장 위치를 조립부에서 탐색하지 않는다.

## 검사 순서

개발용 명령은 PowerShell 7에서 실행한다. 일반 사용자가 명령이나 내부 파일을 편집할 필요는 없다.

```powershell
./scripts/test-change.ps1 -Scope ocr
./scripts/test-change.ps1 -Scope shipping
./scripts/test-change.ps1 -Scope ui
./scripts/test-change.ps1 -Scope desktop
./scripts/test-change.ps1 -Scope data
./scripts/test-change.ps1 -Scope all -Full
```

각 프로필은 변경 대상 검사 → 독립 모듈 실제 실행 → 업무돌이 조립 검사를 순차 실행한다.
배포 전에는 `-Full`로 기존 전체 회귀도 실행한다. 같은 데스크톱의 캡처/단축키 검사는 병렬 실행하지 않는다.
새 테스트는 기존 47기능 집계를 대체하거나 부풀리지 않고 별도 계약/조립 증거로 관리한다.

`modules/tests`는 엔진 없이 실제 페이지/UI 계약을 검사한다.
`modules/runtime/tests`는 실제 엔진과 독립/조립 모듈을 검사한다.
독립 프로필은 메뉴 앱 import를 금지하고, 모든 프로필에서 예전 전체 창 import를 금지한다.
DB는 임시 폴더에 기존 저장 계약인 `uni_data.shipping_store.ShippingStore`로 생성한다.
페이지의 저장 포트는 이 기존 서비스 계약을 받는다. 외부용 `uni_data.Database`는 연결을 숨기는
별도 API이며 UI에 그대로 주입하는 계약이 아니다. 기존 UI의 증빙/제이엘 서비스 연결을 전면 변경하지 않았다.
기존 업무 자료는 열지 않는다.

## 실행·빌드·배포 검사

```powershell
./.venv/Scripts/python.exe src/uni_ocr/ocr_entry.py
./.venv/Scripts/python.exe src/uni_ocr/shipping_entry.py
./.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py
./scripts/build-modules.ps1
./scripts/verify-modules.ps1 -Release <새로 생성한 배포 폴더>
```

일반 사용자는 배포 EXE를 연다. 출고 화면의 첫 실행에서는 기존 자료 파일 또는 새 작업 폴더를
GUI로 선택하며, 이후 같은 위치를 사용한다. 현재 형식6 외 파일은 자동 변환하지 않고 안내한다.
기존 사용자 DB를 임의로 찾아 열거나 생성하지 않는다. 기존 출고도우미 진입점과 배포는 유지한다.

독립 모듈과 메뉴 조립은 동일 페이지/컨트롤러를 사용한다. 새 EXE는 모드만 다르며
기존 `app.MainWindow`/`shipping_app.ShippingWindow`를 실행하지 않는다.
기존 단축키·트레이·자동 실행 설정 저장 계약은 공통 Windows 어댑터를 재사용한다.

[최종 실행 검증과 제한](../docs/WORKDORI-MODULES-VERIFICATION.md) ·
[사용자 안내](../docs/WORKDORI-MODULES-GUIDE.txt)
