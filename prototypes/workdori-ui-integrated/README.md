# 분리 UI 통합 검토

실제 업무용 실행본과 별도의 합성 자료 전용 검토 창이다. 3·5·6·7·8·9·10단계의 독립 UI를 공통 왼쪽 메뉴와 홈에 조립한다. 분리한 원래 파일은 복사·수정하지 않고 재사용한다.

실제 출고 화면의 디자인은 업무용 실행본에서 확인한다. 검토 창의 달력·업무일지·OCR·설정 화면을 제품 기능에 연결하거나 제품의 영구 저장 화면을 대체하지 않았다. N24/N25의 미확정 업무 기능을 추가하지 않았다.

## 실행

개발 환경에서는 저장소 루트에서 `.venv/Scripts/python.exe prototypes/workdori-ui-integrated/app.py`를 실행한다. 배포 검토본은 `Workdori-UI-Review.exe`다. 합성 입력은 실행 중 메모리에만 남고 종료하면 초기화된다.

## 구성

- `loader.py`: 원래 UI 패키지와 합성 어댑터 로딩. 같은 이름의 `fixtures` 별칭은 로딩 중에만 적용하고 즉시 복구한다. 사용자 경로나 외부 모듈 탐색 기능이 아니다.
- `app.py`: 공통 메뉴·홈, 모듈별 단일 화면, 외부 이동/닫기 시 각 모듈의 기존 미저장 확인 호출. 실제 저장·반복 계산·OCR·복원 서비스 없음.
- `verify.py`: 명시적으로 지정한 새 QA 폴더에만 합성 실행 결과와 화면을 쓰는 EXE 검사 진입점.
- `Preview.spec`: 승인 UI 패키지와 내장 자산만 패키징. OCR 엔진/모델·업무 DB·설정을 포함하지 않는다. 기존 업무용 빌드와 같은 충돌 ICU DLL 제외 규칙을 사용한다.

## 검사·빌드

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c prototypes/workdori-ui-integrated/pytest.ini prototypes/workdori-ui-integrated/tests -q
./scripts/build-ui-review.ps1 -Name Workdori-UI-review-새이름
```

기존 폴더를 덮어쓰지 않는다. 실행 안내와 폰트/아이콘 라이선스를 함께 보관한다. 15개 UI 통합 검사와 EXE의 별도 검사는 서로 구분한다. 실제 업무용 검증 결과와 남은 실패는 `docs/UI-INTEGRATION-0.2.34.md` 및 QA 보고서를 참고한다. 전체 검사를 통과한 실사용 안정판이라고 간주하지 않는다.
