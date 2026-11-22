# 출고 품목 선택·계산 검토 시제품

2026-11-22. 제품 미연결, 합성 메모리 자료만 사용. 기존 제품·DB·설정·EXE는 변경하지 않는다.

저장 버튼은 메모리 시연이며 종료하면 초기화된다. 제품 선택/행 계산 반영/출고 저장을 분리하여 검토한다. 상단 합성 사례 선택으로 현재 가격 변경·수기 정정·미정·혼합세금·거래처 변경·기존 미연결 출고를 비교할 수 있다. 품목 표는 더블클릭 또는 F2로 편집한다. 다른 탭 이름은 기존 화면 문맥 표시일 뿐 기능 연결은 없다.

저장 설계 및 미확정 정책: `docs/CATALOG-STEP3-DESIGN.md`. DB10은 제안이며 이 시제품은 SQLite를 사용하지 않는다. 신규 패키지나 OCR 모델이 필요하지 않다.

개발 환경에서 저장소 루트의 기존 Python 환경으로 실행:

```powershell
.venv/Scripts/python.exe prototypes/catalog-step3-v1/preview.py
```

독립 시제품 검사(제품/라이브러리 전체 검사가 아님):

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest -c prototypes/catalog-step3-v1/pytest.ini prototypes/catalog-step3-v1/tests -q --basetemp=.local/catalog-step3-tests
```

Windows 100% 검토 캡처:

```powershell
$env:QT_QPA_PLATFORM='windows'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe prototypes/catalog-step3-v1/preview.py --capture
```

캡처 출력은 `output/catalog-step3-v1/`. 1920×1009는 Qt client 렌더이며 전체 데스크톱 캡처가 아니다. 960×700은 공간 부족이 남아 있다. Qt200%·제품 저장/재실행·DB10·백업/복원은 미검증이다. 새 EXE를 만들지 않았다.
