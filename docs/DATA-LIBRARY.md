# UNI Data 독립 저장 라이브러리 0.1.0

출고도우미 3.35의 DB 접근 구현을 `libraries/uni-data`로 분리했습니다. 기존 앱은 같은 구현을 호출하며,
출고 데이터 파일 위치·형식 6·테이블·컬럼·등록 순서·완료 조건은 그대로입니다. 실제 업무 DB의 현재 형식 4는 전환하지 않았습니다.

## 책임 분리

```text
출고도우미 화면·OCR 분류·클립보드·설정
    → 기존 모듈 호환 연결부
    → uni_data 저장 구현 / 순수 업무 규칙
    → 공통 SQLite 연결·트랜잭션·백업
    → 기존 로컬 SQLite 파일

외부 Python 프로그램
    → uni_data.Database(명시적 경로)
    → 동일 저장 구현
```

공통 SQLite 기반은 표준 Python만 사용합니다. 출고 저장 기능은 기존 독립 UniOCR의 Word 자료형과
첨부 문서 검증용 디코더를 사용하지만 GUI·OCR 모델·엔진 실행은 필요하지 않습니다.
분류 엔진 실행, 텍스트 선택/복사, OCR 작업자, 캡처, 설정은 이번에 이동하지 않았습니다.

출고·품목·체크리스트·변경 이력, 요청서/원문/좌표/날짜 근거, 승인 사전,
배차 준비일, 제이엘 요청문/확정, 증빙, 배송 확인, 휴지통, 통합 조회의 기존 저장 경로를 보존합니다.
회사·거래처·기사·품목 마스터를 새로 만들거나 값을 정리·합치지 않습니다.
사전/배차 등 선택적 테이블도 기존 기능을 처음 사용할 때의 백업·생성 규칙을 유지합니다.

## 외부 호출과 단독 검사

[API·인자·독립 실행 안내](../libraries/uni-data/README.md)와 [구현](../libraries/uni-data/src/uni_data/api.py)을 참조합니다.
새 API는 DB 경로를 자동 선택하지 않습니다. 없는 파일 생성과 구형 파일 전환은 각각 명시해야 합니다.
실제 업무 DB 대신 사본에서 먼저 확인하세요. 앱의 기존 호환 API는 기존 동작을 유지합니다.

```powershell
./scripts/test-data-library.ps1
python scripts/package_data_library.py --destination releases/UNI-Data-new --ocr-bundle releases/UniOCR-library-0.1.0
./scripts/verify-data-library-package.ps1 -Bundle releases/UNI-Data-new
```

형식 4 사본 검사는 기존 사본을 다시 복사한 파일만 전환하며, 비교 결과는 건수/해시로 기록합니다.
개인 문서·DB·로그는 패키지에 포함하지 않습니다. 실제 업무 파일을 자동 탐색하는 기능도 없습니다.

## 빌드와 호환성

앱 소스 실행은 `_uni_data_library.py`가 같은 checkout의 두 라이브러리 경로를 연결합니다.
EXE 빌드는 `UniOCR.spec`에서 두 경로를 포함합니다. 기존 EXE와 단독 UniOCR는 덮어쓰지 않습니다.
프로젝트 소스를 다른 곳에 복사할 때 `src/uni_ocr`와 함께 `libraries/uniocr`, `libraries/uni-data`도 포함해야 합니다.
예전 배포/소스 묶음은 기존 상태로 보존하며 과거 묶음용 스크립트를 새 배포용으로 임의 재실행하지 않습니다.

라이브러리 인스턴스는 생성한 스레드에서 사용하고 닫아야 합니다. 원문을 로그에 출력하거나 외부로 전송하지 않습니다.
DB 스키마/기존 저장 정책을 변경하지 않았으므로 이번 분리만을 위한 업무 DB 마이그레이션은 없습니다.
형식 4→6은 기존 3.35의 전환이며, 이번에는 격리 사본에서만 검증했습니다.

[실제 검증 결과와 제한](DATA-LIBRARY-VERIFICATION.md)
