# 제품·적재·현재 단가 UI 검토

실행: 저장소 루트에서 `.venv/Scripts/python.exe prototypes/catalog-step2-v1/catalog_preview.py`.

공통 고가시성 라이트/글꼴/아이콘/확인창을 재사용한다. 실제 제품·DB·설정·기존 시제품/EXE는 바꾸지 않는다. 모든 입력/저장은 합성 메모리이며 종료하면 초기화된다.

- 제품/적재 폼은 기존 N21의 기본/라벨/적재/비고 항목을 보존하며 라벨 그룹을 접을 수 있다.
- 현재 단가와 출고 당시 값의 분리 방향, 미정 수량·세금 여부를 보여준다. 계산·실제 출고 적용은 없다.
- Excel 화면은 실제 파일을 읽지 않는다. 미연결/같은 이름 후보/공란·수식 확인 상태를 보여준다. 예시2행·A열 제품명/B열 규격을 명시 연결한 경우에만 직접 확인 후 메모리에 반영하며, 그 밖의 행/매핑은 미구현 상태로 표시한다. 이를 실제 Excel 검사 통과로 집계하지 않는다.
- 시제품 내 수정/명시 저장·다른 자료 보존·미저장 닫기·실패 후 입력 유지·재시도를 검토한다. 실제 영구 저장/재실행 보존·DB9 전환/복원은 아직 구현하지 않는다.

자동 검사:

```powershell
.venv/Scripts/python.exe -m pytest -c prototypes/catalog-step2-v1/pytest.ini prototypes/catalog-step2-v1/tests -q --basetemp=.local/catalog-preview-test
```

Qt 렌더링 캡처:

```powershell
.venv/Scripts/python.exe prototypes/catalog-step2-v1/catalog_preview.py --capture
```

생성 위치는 로컬 `output/catalog-step2-v1/`이며 Git에서 제외한다. 캡처는 Qt 위젯 렌더링으로 Windows 바탕화면 전체 캡처가 아니다. 실행기에는 SQLite/네트워크 접근 거부를 적용한다.

설계·현재 승인 대기 사항: `docs/CATALOG-STEP2-DESIGN.md`.
