# 소유 자료별 임시 입력 저장

`uni_data.drafts`는 Qt·OCR·네트워크·기본 업무 경로 탐색 없이 동작한다. 호출자는 실제 소유 DB 경로와 역할(shipping/journal/calendar)을 명시한다. 해당 업무 DB를 열거나 만들지 않으며 별도 SQLite를 사용한다. 초기 형식은1이고 출고 소유에서 장소/단가 입력 사본을 처음 저장할 때만 검증된 전환 전 백업 후 형식2로 바뀐다. 일지/달력 소유는1을 유지한다.

```python
from contextlib import closing
from uni_data.drafts import DraftStore

with closing(DraftStore('synthetic/shipping.sqlite3', 'shipping')) as store:
    draft = store.save('shipment', {'memo': '미완성 합성 입력'}, basis={'record': None})
    draft = store.save('shipment', {'memo': '수정한 합성 입력'}, basis={'record': None},
                       identifier=draft['id'], revision=draft['revision'])
```

`draft_path`는 소유 경로·역할 지문으로 파일을 구분하고 메타데이터의 전체 지문도 검증한다. `listing(kind, source_ref=...)`은 해당 입력 종류·원기록의 아직 반영하지 않은 사본만 조회한다. 다른 종류나 소유 파일을 혼용하지 않는다. 입력은 JSON 가능한 명시적 값만 허용하며 객체 역직렬화는 하지 않는다. 앱 어댑터는 추가로 입력 형식1과 화면별 항목을 검증한다.

값과 수정 이력은 같은 트랜잭션에 저장한다. 기대 revision이 다르면 덮어쓰지 않는다. `transition(..., 'pending')`은 정상 저장 직전의 반영 시도, `'applied'`는 정상 저장의 실제 결과 연결이다. 두 DB를 하나의 원자적 커밋으로 간주하지 않는다. 결과가 불명확하면 pending을 유지하고 자동 재반영하지 않는다. `mark_recheck`는 옛 백업에서 보존한 사본에 재확인 표시만 추가하며 값·이력을 변경하지 않는다.

파일을 검증·닫은 뒤 발행하며 최초 발행 실패 시 불완전한 파일을 정상 파일로 남기지 않는다. 백업·복원은 앱의 기존 안전 경계에서 통합2/단독2로 함께 처리한다. 새 첨부 BLOB 기능이나 정상 업무 상태는 추가하지 않는다.

단독 검사:

```powershell
.venv/Scripts/python.exe -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests/test_drafts.py -q --basetemp=.local/drafts-fresh-test
```

실제 업무 DB 대신 합성 경로만 사용한다. 앱 연결·백업 호환성 범위는 `docs/REQUIRED-DRAFT-STEP2-IMPLEMENTATION.md`를 따른다.

## 연결 전 입력 — 출고 소유 형식2

형식1의 기존 유형은 출고 `shipment/kpp`, 일지 `todo/entry`, 달력 `event`다. 형식2는 출고 소유에만 `place_form/price_form`을 추가한다. 알려지지 않은 형식·역할·유형은 거부한다. 목록 조회나 개방은 전환하지 않는다. `save`는 매 쓰기 예약에서 형식·소유를 확인하고 최초 전환과 새 입력/이력을 한 트랜잭션에 커밋한다.

`migration.upgrade_reserved`는 `workdori-drafts/before-format2`에 SQLite API 사본과 크기/SHA-256/시각/소유 manifest를 별도 보존하고 기존 내용·이력과 대조한다. 백업 실패는 기존 형식1과 입력을 유지한다. 전환 전 보관본은 자동 정리하지 않는다. 구 판독기는2를 거부하며 이미 열린 구 프로세스까지 소급 차단하지는 않는다.

통합/단독 백업 묶음은2를 유지하고 내부 임시 파일1/2를 구분한다. 정상DB13/일지1/달력2와 기존 복원 정책은 그대로다. `test_link_drafts.py` 및 앱/백업 검사는 [6번 적용 결과](../../docs/LINK-DRAFT-STEP6-IMPLEMENTATION.md)를 따른다. 별도 wheel·EXE 배포는 하지 않았다.
