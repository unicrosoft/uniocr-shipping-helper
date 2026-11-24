## 앱 동봉 개발 소스 — DB13 KPP 출납 (별도 wheel 미배포)

승인 후 추가한 별도 임시 입력 저장 API는 [DRAFTS.md](DRAFTS.md)를 참조한다. 정상 업무 DB 형식13은 유지하며 전용 임시 파일은 초기1, 연결 전 장소/단가 사본을 저장하는 출고 소유만 백업 후2를 사용한다. 앱 백업 묶음2는 유지한다. 이번 단계도 별도 wheel·EXE 배포는 하지 않는다.

업무돌이0.2.46/출고도우미3.64에 동봉하는 소스는 DB13을 지원한다. 아래0.7.1 이하 항목은 기존 배포 이력이며 이번에 같은 버전의 wheel을 덮어쓰거나 새 wheel을 배포하지 않았다.

`Database.movements`는 Qt/기본 경로/OCR 엔진/네트워크 없이 호출하는 독립 출납 접근 계층이다.

- `save(value, identifier=None, revision=0, why='', operation_id=None, cancel=False)`: 등록, 사유 정정, 취소. 당시 전체 스냅샷/불변 이력, 중복 저장 키와 낙관적 충돌 검사. 계정·기초·잔량 API를 호출하거나 숨은 기록을 만들지 않는다.
- `get(id)`, `history(id)`, `list(start='', end='', kind='', query='')`, `health(record)`: 취소 기록을 포함한 조회와 연결 확인. 필수 입력/사용 중지 회수의 과거 출고 근거는 저장 경계에서도 검증한다.
- `value`: `day`, `kind`(`out`/`return`), 명시적 `company_id/customer_id/place_id`, `pallet_kind/size/quantity/memo`. GUI가 참조/저장 키를 관리하며 일반 사용자에게 내부 ID를 입력시키지 않는다.
- `Database(path,upgrade=True)`뿐 아니라 내부 `ShippingStore(path,upgrade=True)`도 전환 승인이 필요하다. 이전 DB를 기본 생성자로 열기만 해서는 변환하지 않는다. 앱은 전체 보관, 라이브러리는 SQLite 보관을 각각 소유한다.
- 옛 DB12 이하 복원에서 현재 새 출납/이력을 보존하고, DB13 백업은 해당 시점으로 복원한다. 기존 출고·판매·파레트 영역의 의미와 백업 정책은 유지한다.

단독 검사: `python -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests/test_kpp_movement.py -q`.
[구현·이전 백업·검증·배포 기록](../../docs/KPP-MOVEMENT-IMPLEMENTATION-0.2.46.md).

## 0.7.1 — 읽기 전용 조회 보완 (DB12 유지)

`shipping_query.undated_identifiers(store, spec)`는 선택 날짜 기준이 미확정인 출고 ID를 기존 회사·수단·상태·휴지통/날짜 보류 규칙으로 반환합니다. 기간 포함 여부를 추정하지 않으며 기존 조회 결과·호출자 트랜잭션을 바꾸지 않습니다.
`proof_review.read`는 결과/검수 판정을 유지하고 내부 파일 메타데이터만 읽습니다. 원본을 반환하는 `original()`은 기존 바이트/해시 검증을 유지합니다.
앱/OCR 엔진·새 의존성·DB 전환은 추가하지 않았습니다. 관련 단독 검사는 `tests/test_query_dates.py`, `tests/test_proof_review.py`, `tests/test_pallets.py`입니다.

# UNI Data Local 0.7.0 — 출고 DB12 / 판매 실적

`Database.sales`는 명시적으로 연 저장소를 빌리는 판매 전용 접근 계층입니다. Qt/기본 사용자 경로/OCR 실행/네트워크를 사용하지 않습니다.

- `candidates(query,limit=100,offset=0)` / `candidate(shipment_id)`: 전체 품목 후보. 날짜는 공란, 현재 카탈로그 가격을 자동 적용하지 않습니다.
- `save(value,identifier=None,revision=0,confirm=False,why='',reopen=False,operation_id=None)`: 검수 사본/전체 확정/사유 정정/취소 후 재검수. 원자 저장·낙관적 충돌 검사·중복 출고/작업 키 차단.
- `cancel(id,revision,why)` / `get(id)` / `linked(shipment_id)` / `history(id)`: 출고 하나의 생명주기와 불변 전체 스냅샷 이력.
- `capture(shipment_id)` / `health(value)` / `recheck(value)`: 같은 읽기 시점의 원출고 근거, 실제 관련값 변경 감지, 판매값을 보존한 명시적 대조.
- `listing(on_day=None,company_id='',customer_id='',state='',query='',undated=True,limit=100,offset=0)` / `summary(...)`: 현재 필터 전체 확정 판매의 업체/세금 조건별 정확한 소계. 출력 순서/최신 이력만 사용하고 원출고를 수정하지 않습니다.

수량·금액은 기존 정확한 10진수 계산을 재사용합니다. 판매일은 ISO 날짜 문자열로 직접 지정합니다. 미정 수량은 검수 사본에서 보존하고 확정에서 차단합니다.
취소 후 재확정은 같은 ID에서 `reopen=True`, 필수 사유와 `recheck`를 거치며, 신규/재확정은 활성 정식 회사·거래처만 허용합니다. 기존 확정의 정정·취소는 사용 중지 자료에도 허용합니다.
인덱스·소유 관계·불변 이력·이벤트·모든 리비전을 백업 검증에 포함합니다. 원본문서 BLOB을 판매에 중복 복사하지 않습니다.
명시적 DB11→12 전환 전에 별도 SQLite 백업을 만듭니다. 데스크톱은 그 전에 전체 백업도 만듭니다. DB12 백업은 당시 판매를 복원하고, DB11 이하 백업은 현재 판매/이력을 보존해 원출고 연결을 재확인합니다.

독립 검사: `PYTHONPATH=libraries/uni-data/src;libraries/uniocr/src`(Windows), `python -m pytest libraries/uni-data/tests/test_sales.py -q`.
아래는 이전 DB11 API 안내입니다.

# UNI Data Local 0.6.0 — 출고 DB11 / AJ·KPP

`Database.pallets`는 명시적으로 열린 출고 저장소를 빌려 AJ 전표와 KPP 실제 이동을 관리합니다.
기본 경로 탐색·GUI·OCR 실행·네트워크를 추가하지 않습니다. AJ 원본 판독에는 기존 증빙 파일 계층을 사용합니다.

- `create_account/accounts/account/relink_account`: 업체·거래처·장소·종류·규격, 당시 스냅샷과 연결 정정 이력.
- `save_entry/entries/entry/project`: 기초·출고·회수·조정, 명시적 정정/취소, 이후 모든 일자의 음수 차단.
- `save_document/documents/document/confirm_document/cancel_document`: 임시/정식, 기재 수량 검수와 실제 확인을 별도 revision으로 저장.
- `capture_source/source/source_health`: 현재 기록만 연결, 기존 출고/전표의 실제 변경 비교, 과거 근거 보존.
- `files/original/retire_file/history`: 원본 불변 BLOB·SHA256, 사용 해제 후에도 원본과 이력 보존.

수량은 정수 문자열로 보존하며 잔량은 정확한 정수로 계산합니다. 생성은 기본적으로 새 작업 ID를 사용합니다.
재시도 시 동일 `operation_id`를 전달하면 중복 저장을 차단합니다. 같은 날짜·수량의 다른 실물 이동을 자동 합치지 않습니다.
정정은 `identifier/revision/why`, 취소는 같은 인자와 `cancel=True`를 사용합니다. 내부 식별값은 GUI가 관리합니다.

전환은 `Database(path,upgrade=True)`로 명시하며 DB10 전체를 별도 SQLite 백업한 후 새 표만 추가합니다.
업무돌이는 명시 확인 후 세 모듈/설정 전체 보관도 먼저 수행합니다. DB10 이하는 현재 AJ/KPP를 보존하는 복원,
DB11은 백업 당시 AJ/KPP를 복원합니다. 기존 기준정보/제품/단가/계산의 옛 백업 정책은 그대로입니다.

독립 검사: `python -m pytest libraries/uni-data/tests/test_pallets.py -q` (라이브러리 소스 경로 필요).
[DB11 적용 기록](../../docs/PALLET-DB11-IMPLEMENTATION.md), [검사·빌드 절차](../../docs/TEST-AND-BUILD-0.2.40.md).

아래는 이전 DB10 구현 기록입니다.

# UNI Data Local 0.5.0 — 출고 DB10

출고별 선택적 `Shipment.calculation`에 제품/가격 출처·당시 값·계산 근거·수기 정정값·미반영 입력을 보관합니다.
`Item` 5개 필드와 요청문/증빙 계약은 유지합니다. 행 키는 앱이 관리하고 삭제/복구/순서 변경과 함께 이동합니다.
`uni_data.shipment_calculation`은 경로·GUI·모델·네트워크 없이 선택/계산/검증 함수를 제공하며,
최종 `Database.save`에서 출고·계산·변경 이력을 하나의 트랜잭션으로 저장합니다. 계산 미확인은 기존 출고 저장 조건을 강화하지 않습니다.
금액은 정확한 십진 문자열입니다. 과거 값은 현재 단가를 조회해 재계산하지 않습니다. 새로 선택/갱신하는 기준만 최종 저장에서 다시 검증합니다.
수기 금액과 수량 확인 근거를 함께 보존하며, 준비 파레트는 실제 파레트 이동·전표 마감과 별개입니다.

DB9→10은 별도 SQLite 안전 백업 후 새 표만 생성합니다. 앱에서는 명시적 전환 승인과 공통 전체 보관을 먼저 수행합니다.
DB10 백업은 계산까지 복원하고, DB9는 당시 카탈로그를 복원하되 당시 없던 계산은 미연결로 둡니다.
현재 출고의 계산 스냅샷을 옛 출고에 이식하지 않습니다. DB8/7 이하의 기존 카탈로그/기준정보 보존 정책은 유지합니다.

관련 독립 검사:

```powershell
python -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests/test_shipment_calculation.py -q
```

아래는 이전 DB9 구현 기록입니다.

# UNI Data Local 0.4.0 — 출고 DB9

DB9는 기존 DB8 기준정보에 제품·적재 기준·거래처별 현재 단가와 Excel 검수 근거를 추가합니다.
기존 `Database(path)`의 명시적 생성/전환 경계와 기존 출고 API는 유지합니다.
`db.catalog`는 `list/get/save/set_active/history/issues`를 제공하며 경로 탐색·Qt·OCR·네트워크를 사용하지 않습니다.
제품은 `products`, 현재 가격은 `prices`로 구분합니다. UI가 받은 ID·revision은 앱이 관리하며 최종 저장 트랜잭션에서 다시 검증합니다.
단가는 문자열 원표기와 정확한 십진 문자열을 보관합니다. 거래처·제품 선택의 현재 revision을 확인하며 미정과 0을 구분합니다.
제품/가격 수정은 기존 출고·당시 이력을 바꾸지 않습니다. 출고 품목·가격 연결은 아직 구현하지 않았습니다.

옛 DB8 이하 백업에는 카탈로그가 없어 현재 카탈로그와 이력을 준비 파일에 보존합니다.
복원 후 현재 거래처가 없거나 관련 정보가 다르면 `issues`로 확인 필요를 반환하며 자동 재연결하지 않습니다.
DB7 이하 복원의 기존 업체/거래처/장소 보존 정책도 유지합니다. FK를 비활성화하지 않습니다.
구 DB8 EXE로 DB9를 열 수 없으므로 전환 전 보관본을 따로 남겨야 합니다.

관련 검사:

```powershell
python -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests/test_catalog_data.py libraries/uni-data/tests/test_reference_data.py -q
```

[DB9 구현·보존 정책](../../docs/CATALOG-DB9-IMPLEMENTATION.md), [재현 안내](../../docs/TEST-AND-BUILD-0.2.38.md).
XLSX 판독/행 검수는 애플리케이션의 별도 어댑터이며 독립 저장 라이브러리에 Excel·Qt 의존성을 추가하지 않습니다.
아래는 이전 기준정보/추출 개발 안내입니다.

# UNI Data Local 0.3.0

0.3.0은 승인된 기준정보 저장 확장입니다. 출고 DB 형식8의 우리 업체·거래처·납품 장소,
출고별 영구 연결·당시 값·납품 담당자·전화번호를 저장합니다. 저장소 코드는 독립 모듈이며
전용 테이블은 출고 DB와 같은 파일·트랜잭션을 사용합니다. 기존 OCR 엔진·모델은 바꾸지 않습니다.

`Database(path)`는 이전 형식을 자동 전환하지 않습니다. `upgrade=True`를 명시한 경우에만
기존 백업 절차를 거쳐 전환합니다. 업무돌이 통합 실행에서는 별도의 전환 전 전체 보관도 수행합니다.
구 EXE는 DB8을 지원하지 않으며, 이전 버전으로 돌아갈 때는 전환 전 보관본을 사용해야 합니다.
그 보관본에는 DB8에서 새로 작성한 자료가 들어 있지 않습니다.

`db.references`는 우리 업체(`companies`)·거래처(`customers`)·납품 장소(`places`)의
`list/get/save/history/select`와 읽기 전용 `customer_number_matches`를 제공합니다. 경로·UI·OCR·네트워크 접근은 없고,
호출자가 소유한 출고 연결과 트랜잭션을 빌립니다. `select`는 편집용 사본만 반환하며
출고와 연결·연락처는 `db.save(record)`에서 함께 저장합니다. ID·revision은 앱이 관리합니다.
새 업체의 정식 저장에는 업체명·문서 표기명·사업자번호가 필요하고, 기존 두 업체의 선택 자격은 유지합니다.

관련 단독 검사(모델·Qt 없이):

```powershell
python -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests/test_reference_data.py -q
```

현재 구현·검증·배포 범위는 [DB8 결과 보고](../../docs/REFERENCE-DB8-IMPLEMENTATION.md)를 참고하세요.
아래의 형식7 설명과 0.2.x 설치 예시는 이전 추출·증빙 개발 기록이며, 현재 형식8 전환 정책과 구분합니다.

Windows 출고도우미 3.37의 로컬 SQLite 접근 라이브러리입니다.
서버, 네트워크, GUI, OCR 인식 실행, 모델 다운로드를 사용하지 않습니다.

## 경계

- `uni_data.sqlite`: 표준 라이브러리만 사용하는 연결·읽기 전용 메타데이터·트랜잭션·백업.
- `uni_data.Database`: 경로를 명시하는 출고 저장 API. 반환값은 기존 `Shipment`, `Item`, `Task`입니다.
- 저장·원문 보관·사전·배차 계획·제이엘·증빙·배송 확인·휴지통·조회는 기존 SQL과 업무 규칙을 재사용합니다.
- 순수 날짜/권역/방문/배차 규칙과 저장 계약은 패키지 안에 있습니다. OCR 자동 분류 실행, 화면, 클립보드, 전역 단축키, QSettings는 앱에 남아 있습니다.
- `shipping` extra는 `uniocr-local==0.1.0`의 기존 Word 자료형과 문서 디코더를 사용합니다. OCR 모델 없이 테스트할 수 있습니다. OCR 엔진은 불러오지 않습니다.

기존 출고·요청서·첨부 원본 테이블은 유지하고, 형식7에서 증빙 OCR·검수 전용 테이블 4개를 추가합니다. 형식6 이하 전환 전에 백업을 남기며 이전 버전은 형식7을 열 수 없습니다.
구형 파일의 기존 업그레이드는 백업 후 그대로 재사용합니다. 외부 API는 자동 전환을 기본적으로 차단합니다.
앱의 호환용 `ShippingStore`는 기존 경로 선택·전환 동작을 유지합니다. 새 호출자는 아래 `Database`를 사용하세요.

## 설치

Python 3.12 Windows x64에서 검증했습니다. 오프라인 묶음의 `wheelhouse`를 사용합니다.

```powershell
python -m pip install --no-index --find-links ./wheelhouse "uni-data-local[shipping,test]==0.2.0"
```

공통 SQLite 기반만 필요하면 `uni-data-local==0.2.0`을 설치합니다. 이 경우 OCR/이미지 의존성이 없습니다.
이 묶음에는 DB, 요청서, 모델, 설정, 개발 로그를 포함하지 않습니다.

## 외부 호출

`uni_data.shipping_query.identifiers(store, inquiry, policy=...)`는 기존 `fetch`와 같은 조건·정렬에서
페이지 제한 없이 출고 ID만 반환하는 읽기 전용 경계입니다. 일관된 읽기 시점을 사용하고
호출자가 이미 시작한 트랜잭션을 종료하지 않으며, 원본 파일·OCR 본문이나 업무 상태를 수정하지 않습니다.
기존 `fetch`의 100건 페이지 계약과 DB 형식7은 유지합니다.

```python
from uni_data import Database, Shipment, Item

with Database("synthetic.sqlite3", create=True) as db:
    record = db.save(Shipment(
        customer="합성 거래처", shipping_company="jiwoo",
        items=[Item("합성 품목", "12", "박스", "합성 규격", "원문 비고")],
    ))
    record.memo = "검수 메모"
    record = db.save(record)  # 이전 version과 비교하여 동시 수정 충돌 차단
    print(record.id)
```

실제 DB 경로를 기본값으로 선택하지 않습니다. `create=True`는 없는 파일만 생성합니다.
구형 파일은 `MigrationRequired(version)`으로 중단합니다. 별도 사본과 백업 계획을 확인한 후에만
`Database(copy_path, upgrade=True)`를 호출하세요. 전환 전 백업 경로는 `migration_backup`입니다.
파일이 최신 형식이면 `Database(path)`로 열 수 있습니다. 파일이 없거나 손상/타 형식/미지원 미래 버전이면 수정하지 않습니다.

### 주요 메서드

| 기능 | 호출 |
| --- | --- |
| 출고/체크리스트/품목 저장 | `get`, `save`, `list`, `history` |
| OCR 결과 보관/등록/검수 | `register_request`, `register_requests`, `request_evidence`, `has_request`, `intake`, `pending_intake_count`, `review_request` |
| 로컬 승인 사전 | `dictionary_entries`, `approve_dictionary`, `delete_dictionary` |
| 배차 준비일 | `dispatch_plan`, `save_dispatch_plan`, `dispatch_history` |
| 요청문/배차 확정 | `dispatch_draft`, `save_dispatch_draft`, `record_dispatch_copy`, `dispatch_confirmation`, `save_dispatch_confirmation`, `dispatch_events` |
| 증빙 | `proof_context`, `set_pallet`, `add_proofs`, `proofs`, `proof`, `set_proof_trashed` |
| 배송 확인 | `delivery`, `set_delivery_completed` |
| 통합 조회 | `query(Inquiry(...))` (`uni_data.shipping_query`) |
| 휴지통 | `set_trashed`, `trash_entries` |
| 파일 관리 | `metadata`, `backup`, `restore`, `close` |

정확한 인자와 반환형은 `src/uni_data/api.py`에 명시되어 있습니다. 새 업무 규칙/기본값을 추가하지 않습니다.
`save()`는 새 저장 결과를 반환하므로 이후 편집은 반환값으로 계속하세요. 출고 `version`과 각 기능의 `revision`은
조회 결과를 그대로 전달합니다. 충돌/미지원 입력/저장 실패는 기존 `ShippingError`로 알립니다.
요청서 등록에는 `RegistrationEvidence`(`uni_data.request_storage`)와
`RequestPacket/SourceEvidence/PageEvidence`(`uni_data.evidence`)를 전달합니다.
`register_requests`는 전체를 하나의 트랜잭션으로 처리하며 일부 실패 시 전체를 롤백합니다.
원문/보정문·좌표·신뢰도·원본 파일 BLOB은 기존 형식을 유지합니다. 라이브러리 자체는 OCR을 수행하지 않습니다.

`record_dispatch_copy`는 기존 GUI가 확인한 **클립보드 복사 성공**을 기록하는 API입니다.
문자열 생성이나 복사 시도만으로 호출하면 안 되며, 실제 전송/기사 배정/배송 완료를 의미하지 않습니다.
`restore`는 명시적인 복원 요청이며 현재 DB의 복구용 백업을 먼저 남깁니다. 백업은 기존 파일을 덮어쓰지 않습니다.
증빙 파일의 `ProofFile`(`uni_data.proof_files`)은 기존 콘텐츠/해시/파일명 검증을 거칩니다.

## 수명과 실패 처리

인스턴스/SQLite 연결은 생성한 스레드에서만 사용하고 `with` 또는 `close()`로 닫습니다.
다중 창의 편집 충돌, 잠금/디스크 오류, 원문 등록 중 실패는 기존 트랜잭션과 버전 검사로 보호합니다.
강제 프로세스 종료, 저장장치 고장, 모든 파일시스템의 원자성까지 보장하지 않습니다.
공통 `backup()`은 미커밋 연결에서는 대기하지 않고 오류를 반환합니다. 저장/롤백 후 다시 호출하세요.
원문·DB를 로그로 출력하거나 외부 전송하지 마세요. 임의의 SQL 실행은 저장 API가 아닌 명시적인 인프라 계층의 책임입니다.

## 단독 테스트

앱 소스/Qt/엔진/모델이 없는 환경에 wheel과 test extra를 설치한 뒤:

```powershell
python -m pytest ./source/tests -q -c ./installed-tests.ini
```

`installed-tests.ini`에는 `[pytest]`만 두면 됩니다. 소스 checkout에서는:

```powershell
python -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests -q
```

`tests/test_sqlite.py`는 표준 Python과 pytest만으로 실행됩니다. 나머지는 shipping extra가 필요합니다.
검사 중 앱/Qt/RapidOCR/ONNXRuntime를 import하면 실패하는 차단기를 사용합니다.
개인 DB는 단독 테스트 입력에 포함되지 않습니다. 형식 4 보존 검사는 별도 `scripts/verify_data_copy.py`로
개발 폴더의 격리 사본에만 실행하고 요약 해시만 남깁니다.


## 증빙 OCR·사용자 검수 (0.2)

`proof_comparison`은 엔진을 실행하지 않는 보수적 비교 함수입니다. 검출한 항목명/표 머리글·행 연결을 사용하며 역할·수량·일자가 불명확하면 확인 필요로 남깁니다. 문서 날짜를 현재 날짜로 채우지 않습니다.

0.2.1은 증빙 비교에만 좌표 기반 물리 행/열을 구성합니다. 원본 OCR 영역 번호·텍스트를 바꾸지 않습니다. 주변 정확한 머리글과 단일 불확실 후보가 뒷받침하는 품목 열은 확인 필요로 표시하고, 품목 철자가 다르면 수량을 강제로 연결하지 않습니다. 반환 필드의 선택적 `lines`는 해당 원본 영역 번호들을 가리키며 기존 `line`도 유지합니다. DB 형식7과 기존 저장 계약은 그대로입니다. 이번 변경의 검증 범위는 관련 증빙 검사/업무 흐름이며 라이브러리 전체 검사를 재실행하지 않았습니다.

`proof_review`는 원문 단어/좌표/신뢰도, 실행별 결과, 사용자 확인 시각·메모와 변경 후 재확인을 보관합니다. 원본 BLOB과 체크리스트를 수정하지 않습니다. GUI/모델 없이 단독 테스트할 수 있습니다.
외부 `Database` API는 `begin_proof_ocr`, `finish_proof_ocr`, `proof_review(run_id=...)`, `confirm_proof_review`, `proof_warnings`를 제공합니다. 반환된 expected_key/run_id/revision은 호출자 내부 검증 계약이며 일반 사용자에게 입력을 요구하지 않습니다.

실제 OCR 실행은 앱의 별도 로컬 작업 프로세스가 기존 UniOCR 라이브러리로 수행합니다. 이 저장 라이브러리는 OCR을 실행하지 않습니다.
배송/수령 완료 후 필수 인수증·영수증·거래명세서 중 하나가 없으면 경고합니다. 실제 파레트 출고 있음일 때 전표가 필요하며, 파레트 없음은 전표 미첨부에서 제외합니다. 완료된 출고도 미해결 증빙 경고를 유지하고 취소·휴지통은 제외합니다. 체크리스트 해당 없음/제외로 필수 첨부 경고를 없애지 않습니다.
