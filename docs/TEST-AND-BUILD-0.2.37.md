# 업무돌이0.2.37 / 출고 코드3.55 재현 절차

실제 자료를 가져오지 않고 합성 자료와 새 시험 폴더만 사용한다. 준비 환경·38개 잠금 의존성·기존 모델2개와 공통 폰트/아이콘은 [이전 재현 안내](REPRODUCE-0.2.36.md)의 준비 절차를 재사용한다. 새 모델 다운로드·Windows 실행 정책 변경은 없다.

## 저장 계층 단독 검사

데스크톱/Qt/OCR 엔진 import를 금지한 독립 라이브러리 검사다. 전체 라이브러리 검사는 반복하지 않는다.

```powershell
.venv/Scripts/python.exe -m pytest -c libraries/uni-data/pyproject.toml libraries/uni-data/tests/test_reference_data.py libraries/uni-data/tests/test_repository.py libraries/uni-data/tests/test_proof_review.py -q
```

## 관련 모듈 → 통합

GUI 검사는 순차 실행한다. 실행기는 SQLite를 실행마다 만든 시험 경로로 제한하고 네트워크와 실제 Windows Run 쓰기를 차단한다. Windows 네이티브 단축키·캡처·클립보드는 일반 데스크톱 접근 권한이 필요하다. 접근 거부를 제품 실패나 통과로 바꾸지 않는다.

```powershell
.venv/Scripts/python.exe scripts/qa_integration.py reference
.venv/Scripts/python.exe scripts/qa_integration.py module:input
.venv/Scripts/python.exe scripts/qa_integration.py module:closing
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
.venv/Scripts/python.exe scripts/qa_integration.py core
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
.venv/Scripts/python.exe scripts/verify_integration_exe.py source reference
```

`reference`에는 미저장 닫기·저장 실패·동명 거래처 번호 구분·중복 임시 저장/정식 전환·장소명 없이 주소 선택·선택 적용/출고 저장 분리·수신인/납품 연락처 분리·옛 검수 근거 보존·과거 복원/전환 전 백업 검사가 포함된다. 실제 결과와 실행 시점은 [구현 결과](REFERENCE-DB8-IMPLEMENTATION.md)에 구분한다.

## 새 통합 EXE

```powershell
.venv/Scripts/python.exe scripts/check_environment.py .local/environment-037.json
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.37-reference-db8-final
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.37-reference-db8-final/업무돌이-0.2.37.exe
```

이미 있는 배포 폴더는 덮어쓰지 않는다. 다시 빌드할 때는 별도 이름을 지정한다. 최종 명령은 내장 실행 환경에서18단계를 순차 검증하며 시스템 경로만 PATH에 남긴다. 조율에 개발 Python을 사용했다는 사실과 클린 PC에서 Python을 제거하고 실행했다는 사실은 다르다. 실제 클린 PC는 미검증이다.

새 `reference`의 생성/별도 재실행은 GUI 폼·직접 적용·명시적 출고 저장을 사용한다. 그 중 복원은 모든 연결을 닫은 후 내장 API로 실행한다. 이를 복원 확인창의 실제 클릭 검사라고 표현하지 않는다. 기존 백업 UI와 실패 되돌리기는 별도 관련 검사/백업 EXE 시나리오로 확인한다.

## 형식과 운영

출고8·업무일지1·달력2, 통합 백업 ZIP1이다. 앱의 명시적 전환 승인 전에 전체 보관본을 만들고, DB 전환 자체는 별도 SQLite 백업과 트랜잭션을 사용한다. 외부 `Database(path)`는 이전 형식이면 기본적으로 거부하며 `upgrade=True`를 명시해야 전환한다.

옛 DB7 이하 백업 복원은 현재 기준정보를 보존하고 과거 출고에 자동 연결하지 않는다. DB8 전체 복원은 당시 기준정보와 연결을 함께 복원한다. 원본 백업은 수정하지 않는다. 이전 EXE는 DB8을 열 수 없으며 DB8의 신규 작업을 DB7로 자동 역변환하지 않는다.

시험은 배포 폴더의 ‘시험용으로 실행.cmd’로 시작한다. 데이터가 없는 새 폴더에서 최초 생성되며, 재실행 시 그 시험 자료를 보존한다. EXE 직접 실행은 실제 기본 경로를 사용할 수 있으므로 개발 시험에 사용하지 않는다.
