# 업무돌이 / 독립 모듈 개발

## 현재 기준 출고도우미 3.45와 업무돌이 0.2.9

현재 재현 절차는 [3.45 테스트·빌드 안내](TEST-AND-BUILD-3.45.md)에 모았다. [3.44 증빙 연속 검수](PROOF-QUEUE-3.44-VERIFICATION.md), [제이엘 복사 확인 수정](JL-COPY-20261111-VERIFICATION.md), [3.45 재검수 진입점](PROOF-RECHECK-3.45-VERIFICATION.md)의 실제 검증 범위와 제한을 구분한다. 현재 지원 저장 형식은7이며 실제 업무 DB 대신 매번 별도 시험 DB와 합성 자료를 사용한다.

Git에는 EXE·모델 가중치·로컬 의존성·개인 설정·실제 문서가 없다. 기존 오프라인 보관본으로 모델과 고정 의존성을 먼저 준비한다. 증빙 검수의 내용 확인 저장·업무 완료·다음 이동과 수동 OCR은 독립 조작이다. GUI 검사는 화면과 클립보드를 공유하므로 순서대로 실행한다. 변경하지 않은 라이브러리 전체 검사를 반복할 필요는 없으며 변경한 경계와 관련 사용자 흐름을 검증한다.

아래는 이전 구조 및 검증 기록이다. 당시의 형식6·버전·전체 검사 결과를 현재 형식7이나 이번 패치의 검증 결과로 해석하지 않는다.

업무돌이는 메뉴판이며 공통 기능을 소유하지 않습니다. [현재 구조](WORKDORI-ARCHITECTURE.md), [최종 실행·배포 결과](WORKDORI-MODULES-VERIFICATION.md), [정확한 모듈 계약과 명령](../modules/README.md)을 참조하세요.

소스·빌드에는 libraries/uniocr, uni-data, uni-ui, uni-desktop을 함께 보관합니다. 변경 범위의 test-change 프로필로 독립 모듈을 검사한 뒤 메뉴 조립을 검사하고, 배포 전 -Full로 기존 회귀를 실행합니다. 새 배포는 build-modules.ps1로 만들고 verify-modules.ps1로 각 EXE를 기본/Qt200%에서 확인합니다. 공통 설치 wheel은 verify-shared-library-package.ps1이 새 환경에서 오프라인 검사합니다.

정상 사용자는 EXE와 자료 선택 GUI만 사용합니다. DB 경로는 진입점에서 선택·주입하며 메뉴/페이지가 실제 업무 자료를 탐색하거나 자동 변환하지 않습니다. 현재 형식6 외 파일은 안내합니다. 실제 업무 DB를 개발·검사 입력으로 사용하지 않습니다. 기존 실행 경로와 배포본은 보존합니다.

이전 기록은 아래에 유지합니다.

# 2026-11-08 독립 저장 계층

[분리 구조·빌드·검사 안내](DATA-LIBRARY.md) · [API](../libraries/uni-data/README.md) · [검증 결과](DATA-LIBRARY-VERIFICATION.md)

`./scripts/test-data-library.ps1`로 앱과 분리한 검사를 실행합니다. 설치 검증은 `./scripts/verify-data-library-package.ps1 -Bundle <묶음 폴더>`입니다. 소스 복사 시 `libraries/uniocr`와 `libraries/uni-data`를 모두 포함합니다. DB 위치/형식을 변경하지 않으며 실제 업무 파일은 테스트 입력으로 사용하지 않습니다.

이전 기록은 아래에 보존합니다.

# 2026-11-08 UniOCR 라이브러리 0.1.0 분리

기존 OCR 구현을 독립 Python 패키지로 이동하고 앱에는 호환 연결부를 남겼습니다. 원문·인식 알고리즘·모델·DB 형식을 유지했습니다. 소스 단독 24조건, Qt 없는 새 환경의 최종 wheel 24조건, 기존 앱 1656조건·47소스기능, 도구 41조건을 통과했습니다. 제공 25장과 합성 4파일의 42개 비교 레코드가 이전 코드와 정확히 같았습니다. 통합 EXE 빌드·OCR444조건·두 배율 OCR 수명26조건씩·샘플 등록944조건씩도 통과했습니다. 기존 배포와 단독 UniOCR 해시를 보존했습니다. 외부 플랫폼·물리 혼합 DPI·병렬 PDF 등 제한은 검증 기록에 구분합니다.

[구조와 API](UNIOCR-LIBRARY.md) · [검증 기록](UNIOCR-LIBRARY-VERIFICATION.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.35 연속 OCR 도구줄 정리 보완

원본 3.34 EXE의 격리 25장 검사 5회 중 2회 접근 오류를 재현하고, 오류 순간 원문 도구줄의 가로 배치 객체와 유효하지 않은 참조를 확인했습니다. 컨트롤을 넣기 전에 도구줄을 화면에 연결하는 기존 한 줄의 순서만 이동했습니다. 수정 전 실패하는 소유 회귀 검사와 수정 후 4조건, 전체 1656조건·47기능, 같은 EXE의 28묶음 두 배율·OCR444조건·기존 재현 조건 25장 3회 재검을 통과했습니다. 기능별 EXE 결과는 46통과·증빙1부분 확인입니다. 기존 3.34·단독 UniOCR·원문·설정·저장 형식6을 보존했고 업무 DB는 사용하지 않았습니다. 증빙 OCR은 보류합니다. 수정 범위는 재현한 3.34 경로이며 과거 모든 종료 원인이나 물리 혼합 DPI·다른 PC·실제 파일 선택기 검증을 완료한 것으로 일반화하지 않습니다.

[사용 안내](LIFETIME-3.35-GUIDE.txt) · [조사 및 검증](LIFETIME-3.35-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.35.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.34 트레이 캡처 조사·보완 테스트 배포

검사 코드가 Windows 커서 이동 실패를 무시해 이벤트를 기다리던 경로를 재현해 즉시 오류로 구분하고 버튼 해제를 보완했습니다. 별도로 200%·음수 좌표 화면에서 크기 없는 식별 창이 주 모니터로 잘못 연결되는 오류를 재현해 크기 지정 한 줄을 수정했습니다. 전체 1652조건·47기능, 최종 EXE28묶음 두 배율·기존 OCR444조건을 검증했습니다. 초기 200% 샘플 검사에서 GC 중 접근 오류가 재발했고 같은 EXE 재검사는 통과했으나 원인 해결로 보지 않습니다. 기존 3.33·원문·저장 형식6·실제 업무 DB는 보존합니다. Windows API 실패의 이유와 이전 샘플 종료 원인은 아직 미확정이며 물리 혼합 DPI·다른 PC·실제 파일 선택기는 미검증입니다.

[사용 안내](TRAY-3.34-GUIDE.txt) · [조사 및 검증](TRAY-3.34-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.34.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.33 통합 조회 테스트 배포

일력과 같은 출고를 전체·배차 대기/접수/완료·배송 완료로 조회하고, 기간·회사·수단·유형·상태·검색·정렬을 결합하도록 연결했습니다. 배송/방문 수령 완료는 직접 확인하며 기존 진행 상태·체크리스트와 독립입니다. 형식 6 전환 전 백업과 합성 DB 복원을 검증했습니다. 최종 소스 자동 검사는 1636통과·트레이 물리 입력 시간 초과 1실패이며 전체 실행에서 발생한 실패 이력은 최종 소스 재검 통과로 덮어쓰지 않습니다. 최종 동일 소스 단독 재검 1개와 최종 EXE27묶음 두 배율·OCR444검사는 통과했습니다. 상세 근거는 별도 검증 기록에 구분합니다. 기능별 소스 집계는 46통과·1실패입니다. 원래 비정상 종료의 정확한 발생 조건은 미확정이며 실제 업무 DB·물리 혼합 DPI·파일 선택기 직접 조작은 미검증입니다.

[사용 안내](INQUIRY-3.33-GUIDE.txt) · [검증 기록](INQUIRY-3.33-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.33.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.32 샘플 검사 종료 조사

원래 3.31의 단발 접근 오류는 추가 25장 소스·객체 정리 조건·검사 EXE 4회·빠른 완료 1500회에서 재현되지 않았으며 직접 원인은 미확정입니다. 기능 코드를 추측으로 변경하지 않았습니다. 검사 모드만 마지막 단계·오류 스택 위치를 남기도록 보완했습니다. 일반 OCR·원문·저장·DB 형식 5는 유지합니다. 자동 1582조건, 최종 EXE26묶음 두 배율·기존 OCR444조건은 통과했습니다. 기능별 EXE 연계 결과는 44통과·2부분 확인입니다. 실제 업무 DB·물리 혼합 DPI·파일 선택기 직접 조작은 미검증입니다.

[사용 안내](CRASH-3.32-GUIDE.txt) · [조사 및 검증 기록](CRASH-3.32-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.32.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.31 증빙 첨부 및 완료 조건

영수증·인수증·거래명세서와 파레트 전표를 실제 원본으로 첨부하고 확인 후 완료하도록 연결했습니다. 파레트 여부는 직접 선택하며 기존 완료 기록·원문은 유지합니다. 기존 DB는 백업 후 형식 5로 전환하며 이전 버전은 전환 전 백업이 필요합니다. 소스 자동 검사 1575조건·46기능이 통과했습니다. EXE 연계 기능별 결과는 45통과·증빙 1부분 확인이며, EXE26묶음 두 배율·OCR444조건은 통과했습니다. 초기 좁은 창 행 높이 단발 실패와 샘플 EXE 비정상 종료의 직접 원인은 미확정이며 검사·대기시간을 바꾸지 않고 최종 전체·EXE 결과와 구분해 보존했습니다. 실제 업무 DB·물리 혼합 DPI·실제 Windows 파일 선택기 직접 조작은 미검증입니다.

[사용 안내](PROOFS-3.31-GUIDE.txt) · [검증 기록](PROOFS-3.31-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.31.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.30 하단 상차정보 분류 보완

3.29 흐름 점검에서 재현한 상차시간·상차지 누락을 보완했습니다. 같은 합성 양식을 실제 OCR로 읽어 회사 선택부터 요청문·접수·기사·확정 운임·재실행까지 수동 상차정보 보완 없이 확인했습니다. 전체 1536조건·45기능, EXE25묶음 두 배율, 단독 OCR444조건을 검증했습니다. 원문·기존 데이터·기존 배포본·오프라인 원칙은 유지하며 3.29 대비 추가 DB 형식 전환은 없습니다. 실제 업무 DB·물리 혼합 DPI·실배차는 미검증입니다.

[사용 안내](FOOTER-3.30-GUIDE.txt) · [검증 기록](FOOTER-3.30-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.30.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.29 — 제이엘 요청·배차 확정

출고별 회사 직접 선택, 별도 요청문 초안·보호 클립보드 확인 후 접수, 기존/확정 운임 분리와 기사 배정 이력을 구현했습니다. 기존 원문·업무 데이터는 개발 중 접근하지 않았으며, 구 DB는 실행 시 백업 후 형식 4로 전환합니다. 이전 버전은 전환 전 백업이 필요합니다. 전체 1520검사·45개 기능·EXE24묶음 두 배율·독립 OCR444조건을 검증했습니다. 실제 업무 DB 실사용·물리 혼합 DPI·실제 OS 클립보드 잠금 장애는 미검증입니다.

[사용 안내](JL-3.29-GUIDE.txt) · [검증 기록](JL-3.29-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.29.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.28 — 상차일·방문·익일 하차 정렬

날짜순, 날짜별 방문 → 일반 상차 → 정확한 오후 상차·익일 하차 순이며 각 그룹은 시간순입니다. 미정은 확인 필요로 남기고 같은 조건은 등록순을 유지합니다. 배차 계산·경과 경고·일력 대상과 건수·DB·원문·체크리스트 이력은 보존했습니다. 전체 1478개·44개 기능, EXE23묶음 두 배율·독립 OCR444조건을 검증했습니다. 업무 DB 실사용과 물리 혼합 DPI 등은 미검증입니다.

[사용 안내](LOADING-3.28-GUIDE.txt) · [검증 기록](LOADING-3.28-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.28.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.27 — 수정창 Tab 검사 준비·진단 보완

다른 합성 창이 활성화된 조건에서, 수정창의 내부 Tab 이동은 올바르지만 기존 검사가 전체 포커스를 비교해 실패하는 조건을 재현했습니다. 검사 준비·키 전후 상태 기록과 실제 잘못된 순서 검출을 보완했습니다. 제품 Tab 순서·저장·OCR·배차 동작과 DB 형식은 보존합니다. 역사적 단발 실패의 직접 원인은 미확정입니다. 전체 1457개·44개 기능과 EXE23묶음 두 배율·독립 OCR444조건을 검증했습니다.

[사용 안내](TAB-3.27-GUIDE.txt) · [검증 기록](TAB-3.27-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.27.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.26 — 지역별 배차 권장 · 상차지 선택

명시 일정·권역과 로컬 업무 경험 규칙으로 권장시각·근거·정보 부족을 표시합니다. 대소·신내로 선택과 상조용품 추천, 정확한 주소의 요청문 복사를 연결했습니다. 원문·기존 일정·체크리스트·DB 형식은 보존합니다. 전체 1450개·44개 기능 및 독립 OCR444조건, EXE22묶음 두 배율이 통과했습니다. 실제 운송 가능성과 업무 DB 실사용은 미검증입니다.

[사용 안내](REGIONAL-3.26-GUIDE.txt) · [검증 기록](REGIONAL-3.26-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.26.md)

이전 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.25 — 중복 실행·미저장 설정 검사 보완

수정 전 EXE 반복 중복 실행 36번과 전체 독립 검사 443개에서는 실제 입력 손실이 재현되지 않았습니다. 역사적 1회 실패의 직접 원인은 미확정입니다. 별도로 재현한 검사 조기 완료 관찰을 보완하고, 입력 준비·같은 창/값·요청 완료 확인과 실패 전후 기록을 강화했습니다. 제품의 복원·설정 저장·OCR·출고 관리와 DB 형식은 유지했습니다.

전체 1397개·42개 기능, 전용 EXE 두 배율 각각 95조건 및 전체 독립 검사 444개가 통과했습니다. 업무 DB는 열지 않았고 기존 3.24·원문·사용자 설정은 보존했습니다. 실제 입력 손실을 고쳤다고 단정하지 않으며 다른 PC·물리 혼합 DPI 등은 미검증입니다.

[사용 안내](INSTANCE-3.25-GUIDE.txt) · [검증 기록](INSTANCE-3.25-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.25.md)

기존 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.24 — 일력 시간순·배차 준비 정렬

기본 정렬을 당일 방문 → 당일 도착 → 익일 오전 미배차 → 기타 배차 준비로 구성하고 정렬 메뉴와 재실행 저장을 추가했습니다. 시간 미정은 뒤, 완료·취소는 마지막이며 긴급 표시는 앞의 시간순을 뒤집지 않습니다. 익일 오전 미배차는 전날 오늘 배차 필요·16:00경 권장으로 표시하고 자동 마감하지 않습니다.

전체 1387개·42개 기능 집계와 EXE 두 배율을 확인했습니다. DB 형식·저장 경로·OCR 원문·업무 DB·기존 3.23은 보존했습니다. 다른 PC·물리 혼합 DPI·실제 업무 DB는 미검증입니다.

[사용 안내](SORTING-3.24-GUIDE.txt) · [검증 기록](SORTING-3.24-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.24.md)

기존 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.23 — 그룹형 OCR 검수와 큰 거래처명

OCR 검수 입력을 3.22 수정창의 공통 그룹 배치로 정리했습니다. 원문·텍스트 지정·자동 분류·날짜 근거·하차지 후보 승인과 저장을 유지하며 메인 오른쪽 거래처명은 23px에서 46px로 키웠습니다. 기존 3.22·DB 형식·업무 데이터·원문·오프라인 원칙은 보존합니다.

전체 1338개·41개 기능 집계와 최종 EXE 두 배율을 확인했습니다. 실제 업무 DB와 다른 PC·Windows 배율 직접 전환·물리 혼합 DPI는 미검증입니다.

[사용 안내](REVIEW-3.23-GUIDE.txt) · [검증 기록](REVIEW-3.23-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.23.md)

기존 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.22 — 그룹형 출고 수정창

일반 수정창을 기본 정보·상하차·운송·상태로 묶고 좁은 창의 두 열 재배치와 하단 고정 저장·취소를 적용했습니다. 방문 일정 우선 표시, 날짜 미지정 안내, 넓은 주소/메모 편집, Tab 순서와 기존 닫기 확인을 점검했습니다. 기존 3.21과 DB 형식·업무 데이터·원문·OCR 검수 흐름을 보존합니다.

전체 1334개·41개 기능 집계, 새 EXE 두 배율과 새 프로세스 복원을 확인했습니다. 실제 업무 DB와 다른 PC·물리 혼합 DPI는 미검증입니다.

[사용 안내](EDITOR-3.22-GUIDE.txt) · [검증 기록](EDITOR-3.22-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.22.md)

기존 기록은 아래에 보존합니다.

# 2026-11-08 출고도우미 3.21 — 업무 흐름 보완

수량과 명시적 단위 항목명이 붙은 OCR의 분리를 보완하고 자동 접수 안내를 정리했습니다. 오른쪽 상세 거래처명은 19px에서 23px로 키웠습니다. 실제 업무 DB·원문·기존 배포본·저장 형식은 유지합니다.

전체 1329개와 41개 기능 집계, 새 EXE 두 배율 및 합성 연속 업무 흐름을 검증했습니다. 실제 업무와 다른 PC·물리 혼합 DPI는 미검증입니다.

[사용 안내](WORKFLOW-PATCH-3.21-GUIDE.txt) · [검증 기록](WORKFLOW-PATCH-3.21-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.21.md)

기존 버전과 기록은 아래에 보존합니다.

# 현재 3.20 연말 예외와 날짜 근거

2026-11-07. 12월 접수의 연도 없는 1월 일정은 연도 확인 필요로 유지하고, 날짜별 네 가지 판별 근거와 원문 위치를 보관합니다. 기존 건과 원문은 유지합니다. DB 형식과 기존 업무 데이터는 유지합니다.

[사용 안내](DATE-BASIS-3.20-GUIDE.txt) · [검증 기록](DATE-BASIS-3.20-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.20.md)

기존 버전과 기록은 아래에 보존합니다.

# 현재 3.19 접수 연도 추정

2026-11-07. 연도 없는 월·일을 접수 연도로 제안하고 검수 화면에 추정 근거를 표시합니다. 25장 중 8건을 보완했으며 기존 건과 원문은 유지합니다. DB 형식과 기존 업무 데이터는 유지합니다.

[사용 안내](YEAR-3.19-GUIDE.txt) · [검증 기록](YEAR-3.19-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.19.md)

기존 버전과 기록은 아래에 보존합니다.

# 현재 3.18 샘플 날짜 재검증

2026-11-07. 제공된 25장으로 날짜·도착시간을 재검증하고 시간 범위 보존과 승인한 도착시각 해석을 보완했습니다. 연도 없음과 충돌은 확인 필요로 유지합니다. DB 형식과 기존 업무 데이터는 유지합니다.

[사용 안내](DATES25-3.18-GUIDE.txt) · [검증 기록](DATES25-3.18-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.18.md)

기존 버전과 기록은 아래에 보존합니다.

# 현재 3.17 방문 날짜 보완

2026-11-07. 같은 로컬 OCR 엔진으로 손상된 방문 날짜 영역을 두 번 확인합니다. 방문출고 샘플 업체 샘플의 2026-11-10 연결과 원문 보존을 실제 EXE에서 확인했습니다. DB 형식과 기존 업무 데이터는 유지합니다.

[사용 안내](DATE-3.17-GUIDE.txt) · [검증 기록](DATE-3.17-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.17.md)

기존 버전과 기록은 아래에 보존합니다.

# 현재 3.16 방문출고

출고도우미 3.16은 방문출고 유형·일정·장소·배차 해당 없음과 상태 복원을 추가합니다. 기존 데이터는 검증된 백업 후 형식 3으로 전환합니다. 실제 업무 DB는 개발 테스트에 사용하지 않았습니다.

[사용 안내](VISIT-3.16-GUIDE.txt) · [검증 기록](VISIT-3.16-VERIFICATION.md) · [41개 기능별 결과](TEST-FEATURE-SUMMARY-3.16.md)

기존 버전과 검증 기록은 아래에 보존합니다.

# 개발·검증·빌드 절차

## 3.15 체크리스트 행 클릭·완료 해제 확인

상태 조작은 `ShipmentDetails.request_task_change`에서 저장된 표시로 되돌린 뒤 `ShippingWorkspace.on_task_change`로 전달합니다. 완료 해제 확인 후 기존 `change_task` 저장 경로를 사용합니다. ⋯ 메뉴는 별도이며 수정 창의 일괄 저장 정책은 유지합니다. [검증 기록](CHECKLIST-3.15-VERIFICATION.md) · [기능별 결과](TEST-FEATURE-SUMMARY-3.15.md). GUI 검사는 순차 실행합니다.

## 기능별 테스트 집계

같은 기능은 여러 조건·단위/통합/EXE 검사에서 반복되어도 한 건으로 집계합니다. [집계 기준](TESTING.md) · [3.14 기능별 결과](TEST-FEATURE-SUMMARY.md). 기존 실행 기록과 배포본은 보존합니다. 전체 테스트 실행 시 기능별 보고서도 함께 생성합니다.

## 3.14 출고 정보 중심 화면과 품목 필드

기본 상세는 출고 정보 → 품목 표 → 특이사항 원문 → 체크리스트 → 접힌 보조 정보 순서입니다. 신규 기본 업무는 5개이며 기존 건의 저장된 업무는 그대로 유지합니다. 규격·비고 필드는 기존 Item의 마지막에 추가해 원래 3개 위치 인자와 OCR 수량/단위 수동 지정 열을 유지했습니다. OCR 분류는 기존 품명을 추측해 규격으로 분리하지 않습니다.

저장 형식은 2로 올렸습니다. 형식 1은 검증된 자동 백업 후 명시적 SQLite 트랜잭션으로 두 TEXT 열만 추가합니다. 기존 행과 이력 JSON·원문 BLOB·확장 테이블은 갱신하지 않습니다. 복원 시 이전 형식 백업은 읽기 전용으로 열고 임시 복사본만 전환합니다. 이전 3.13 코드는 새 형식을 거부하며 복귀에는 전환 전 백업이 필요합니다. 개발/검증에서 실제 업무 DB를 열지 않습니다.

```powershell
.\scripts\test.ps1
.\scripts\verify-information.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.14
.\scripts\verify-information.ps1 -Exe '.\releases\ShippingHelper-3.14\출고도우미-3.14.exe'
```

GUI 검사는 모두 순차 실행합니다. 전체 회귀와 기존 출고·OCR 기능 묶음도 같은 EXE에서 확인합니다. [사용 및 백업 안내](INFORMATION-3.14-GUIDE.txt).

## 3.13 요청서 양식 검증

[검증 기록](SAMPLES-3.13-VERIFICATION.md). 실제 문서는 배포 소스/fixture에 넣지 않습니다. 새 형식 회귀는 `tests/test_sample_forms.py`의 합성 자료로 재현합니다. 실제 GUI 표본 검사는 내부에서 생성한 로컬 경로/기대값 명세를 `scripts/verify-local-samples.ps1 -Config ... -Exe ...`에 전달하고 검증 뒤 임시 DB를 제거합니다. 이 명세와 검증 폴더는 배포하지 않습니다. 원문·업체·주소·전화번호 로그 및 실제 문서 화면 캡처를 만들지 않습니다. GUI 검사는 병렬로 실행하지 않습니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.13
```

## 3.12 미리보기 부분 복사 이식

단독 RC3의 PreviewText는 그대로 복사했습니다. DB 마이그레이션은 없고 GUI 검사는 합성 문서와 분리 DB로 순차 실행합니다. [검증 기록](PREVIEW-COPY-3.12-VERIFICATION.md).

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.12
.\scripts\verify-shipping-preview.ps1 -Exe '.\releases\ShippingHelper-3.12\출고도우미-3.12.exe'
.\scripts\verify-exe.ps1 -Exe '.\releases\ShippingHelper-3.12\출고도우미-3.12.exe'
```
기존 ocr-liveness / destination-dictionary / destination / row-focus / rows / classification / daily / request / dictionary / shipping / filter 검증도 같은 EXE로 각각 순차 실행했습니다.

## 3.11 OCR 완료 순서 검증

GUI 검증은 합성 문서와 별도 DB로 반드시 순차 실행합니다. 과거 간헐 정지는 아직 원인 미확정이며, 재현된 완료 순서 문제만 보완했습니다. [조사 기록](OCR-LIVENESS-3.11-VERIFICATION.md).

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.11
.\scripts\verify-ocr-liveness.ps1 -Exe '.\releases\ShippingHelper-3.11\출고도우미-3.11.exe'
.\scripts\verify-exe.ps1 -Exe '.\releases\ShippingHelper-3.11\출고도우미-3.11.exe'
```
기존 verify-destination-dictionary / destination / row-focus / rows / classification / daily / request / dictionary / shipping / filter도 같은 EXE로 각각 순차 실행했습니다. 정상 실행에는 QA 감시/문서 로그가 추가되지 않습니다.

## 3.10 승인형 하차지 사전

하차지 표현은 별도 선택 테이블에 최초 승인 때만 백업 후 저장합니다. 기존 데이터 변환과 소급 적용을 하지 않습니다. GUI 검사는 합성 자료/분리 DB로 순차 실행합니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.10
.\scripts\verify-destination-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-destination.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-row-focus.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-rows.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
.\scripts\verify-filter.ps1 -Exe '.\releases\ShippingHelper-3.10\출고도우미-3.10.exe'
```

아래 이전 버전 절차는 이력입니다.


## 3.9 하차지 후보

주의사항 주소는 검토 후보이며 자동 확정하지 않습니다. 이전 보관 자료는 저장된 OCR에서 읽기만 합니다. GUI 검사는 합성 자료/분리 DB로 순차 실행합니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.9
.\scripts\verify-destination.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
.\scripts\verify-row-focus.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
.\scripts\verify-rows.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
.\scripts\verify-filter.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.9\출고도우미-3.9.exe'
```

아래 이전 버전 절차는 이력입니다.


## 3.8 원본 행 강조

기존 저장된 행 근거를 읽는 UI 기능이며 DB 변환/재OCR를 하지 않습니다. GUI 검사는 순차 실행하고 합성 자료/분리 DB만 사용합니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.8
.\scripts\verify-row-focus.ps1 -Exe '.\releases\ShippingHelper-3.8\출고도우미-3.8.exe'
.\scripts\verify-rows.ps1 -Exe '.\releases\ShippingHelper-3.8\출고도우미-3.8.exe'
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.8\출고도우미-3.8.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.8\출고도우미-3.8.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.8\출고도우미-3.8.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.8\출고도우미-3.8.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.8\출고도우미-3.8.exe'
.\scripts\verify-filter.ps1 -Exe '.\releases\ShippingHelper-3.8\출고도우미-3.8.exe'
```

아래 이전 버전 절차는 이력입니다.


## 3.7 표 행별 자동 접수

기존 DB v1과 모델을 유지합니다. GUI 검사는 순차 실행하며 회사 자료 대신 합성 자료/분리 DB를 사용합니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.7
.\scripts\verify-rows.ps1 -Exe '.\releases\ShippingHelper-3.7\출고도우미-3.7.exe'
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.7\출고도우미-3.7.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.7\출고도우미-3.7.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.7\출고도우미-3.7.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.7\출고도우미-3.7.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.7\출고도우미-3.7.exe'
.\scripts\verify-filter.ps1 -Exe '.\releases\ShippingHelper-3.7\출고도우미-3.7.exe'
```

아래 이전 버전 절차는 이력입니다.


## 3.6 시안 반영

업무/저장/엔진 규칙을 유지하는 UI 변경입니다. 아래 GUI 검사는 동시에 실행하지 않습니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.6
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.6\출고도우미-3.6.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.6\출고도우미-3.6.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.6\출고도우미-3.6.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.6\출고도우미-3.6.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.6\출고도우미-3.6.exe'
.\scripts\verify-filter.ps1 -Exe '.\releases\ShippingHelper-3.6\출고도우미-3.6.exe'
```

합성 DB/분리 설정만 사용하고 요청/실제 창 크기를 각각 기록합니다. 아래 이전 절차는 이력입니다.


## 3.5 컴팩트 UI·업무 가독성

현재 3.5는 저장·날짜 규칙·원문/엔진을 유지합니다. 표시 요약은 읽기 전용입니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.5
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.5\출고도우미-3.5.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.5\출고도우미-3.5.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.5\출고도우미-3.5.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.5\출고도우미-3.5.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.5\출고도우미-3.5.exe'
```

분류 검증에 각 Qt 배율의 1·10·20건/세 창 크기와 재실행 검사를 포함합니다. 실제 업무 DB와 회사 원본을 테스트에 사용하지 않습니다. 아래 이전 버전 절차는 이력입니다.


## 3.4 간결한 업무 화면

현재 3.4는 기존 스택·저장 구조를 유지합니다. 이전 배포 폴더를 덮어쓰지 않습니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name ShippingHelper-3.4
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.4\출고도우미-3.4.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.4\출고도우미-3.4.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.4\출고도우미-3.4.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.4\출고도우미-3.4.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.4\출고도우미-3.4.exe'
```

검사는 합성 자료·별도 DB/설정을 사용하며 실제 업무 DB를 테스트 대상으로 쓰지 않습니다. 아래 이전 버전 절차는 이력으로 보존합니다.


## 3.3 업무 우선순위·검수·휴지통

현재 제품은 **3.3**입니다. `scripts/build.ps1 -Name ShippingHelper-3.3`으로 별도 빌드하고 아래 기존 검증기에 최종 EXE 경로를 지정합니다. 이전 배포 폴더는 덮어쓰지 않습니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.3'
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.3\출고도우미-3.3.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.3\출고도우미-3.3.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.3\출고도우미-3.3.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.3\출고도우미-3.3.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.3\출고도우미-3.3.exe'
```

분류 검증은 실제 로컬 OCR로 합성 양식을 읽고 같은 문서 연도 보완·일력 카드 업무명·검수 상태·미확인 날짜 표시·실제 Qt 우클릭 메뉴/확인창의 취소·휴지통 이동·복원·별도 프로세스 재실행을 확인합니다. 테스트 자료와 UI 캡처는 가상 정보입니다. 제공된 회사 양식은 별도 메모리 검사만 수행하며 개발 폴더·배포본에 원본이나 OCR을 저장하지 않습니다.

기본 출고 스키마·원문 보관·엔진·숫자 규칙은 유지합니다. 휴지통을 처음 쓸 때 백업 후 별도 메타/보관 테이블을 원자적으로 만들며, 읽기만 해서는 저장 영역을 만들지 않습니다. 출고/배차 편집은 휴지통 여부와 버전을 확인합니다. 백업·복원은 보관 상태를 포함합니다. 이전 버전은 휴지통 필터를 모르므로 동일 DB에서 숨긴 출고를 다시 표시할 수 있습니다.

`request_dates.py`는 문서별로 명시된 완전한 날짜의 연도를 모으고 충돌이 없는 경우만 부분 날짜를 완성합니다. 원문 후보·좌표는 바꾸지 않으며 적용 근거를 기존 경고/근거 목록에 저장합니다. 첨부 파일 간 연도 전파·현재 연도 추정·다중 일정 선택은 하지 않습니다.

## 3.2 표와 배송 안내 분류

현재 제품 버전은 **3.2**, 파일은 `출고도우미-3.2.exe`입니다. `product_version.py`와 Windows 버전 리소스를 함께 갱신합니다. 3.1 배포본과 검증 기록은 보존합니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.2'
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.2\출고도우미-3.2.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.2\출고도우미-3.2.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.2\출고도우미-3.2.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.2\출고도우미-3.2.exe'
```

분류 QA에는 합성 열 머리글 표의 실제 OCR → 미검토 자동 접수 → 품목·수량·배송 문구 입력 → 사후 검토 → 원문 보존 → 새 프로세스 복원을 추가했습니다. 자동 테스트의 배치·단어·내용은 가상 자료입니다. 실제 제공 문서는 별도로 메모리에서만 읽고 원문·OCR·출고 DB를 개발 폴더나 배포본에 저장하지 않습니다. 실제 자료의 검증 기록에는 항목 존재 여부·행 수·원본 불변 여부만 남깁니다. 이것은 인식 문자 전체의 정답률 검증과 구분합니다.

`request_tables.py`는 여러 열의 머리글·수량 행·병합 셀 및 배송 안내를 상대 위치와 항목명으로 읽습니다. 기존 `request_layout.py`의 행 추출에는 처리한 원문 인덱스를 제외하는 경계만 추가했습니다. 승인한 사전 표현은 그대로 우선하며, 알 수 없는 역할·연도·날짜를 추정하지 않습니다. DB 테이블/저장 형식·기존 설정·OCR 엔진·숫자 규칙은 변경하지 않았습니다.

## 3.1 자동 분류와 버전 표시

`product_version.py`의 버전을 창·트레이·배포 이름·EXE 파일명에 사용합니다. 현재는 **3.1**이며 실행 파일은 `출고도우미-3.1.exe`입니다. Windows 파일 속성은 `assets/ShippingHelper.version`으로 넣으며 버전 일치 테스트로 확인합니다. 다음 기능 버전은 3.2처럼 번호를 올리고 같은 리소스도 갱신합니다. 기존 배포 폴더는 덮어쓰지 않습니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.1'
.\scripts\verify-classification.ps1 -Exe '.\releases\ShippingHelper-3.1\출고도우미-3.1.exe'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.1\출고도우미-3.1.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.1\출고도우미-3.1.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.1\출고도우미-3.1.exe'
```

`verify-classification`은 항목명·값이 분리된 합성 표를 실제 기존 OCR로 읽고 9개 항목 자동 입력·보조 창 필드 표시·수동 원문 지정·과거 빈칸 재분류·기존 입력/원문 보존·3.1 표시·새 프로세스 복원을 검증합니다. 전체 소스 검사와 EXE의 실행 검증, 합성 양식과 실제 회사 문서 검증을 구분합니다. 원본 문제 문서가 제공되지 않았다면 실제 원인이 확정됐다고 보고하지 않습니다.

## 일력 업무형 배포

기본 빌드는 `ShippingHelper-3.0-Daily-날짜/출고도우미.exe`입니다. OCR 뒤 미검토 자동 접수, 접수일 일력 연결, 체크리스트와 사후 검토를 지원합니다. 기존 데이터의 일괄 변환 없이 첫 자동 접수 저장 전에 백업하고 접수 상태 확장을 만듭니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.0-Daily'
.\scripts\verify-daily.ps1 -Exe '.\releases\ShippingHelper-3.0-Daily\출고도우미.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.0-Daily\출고도우미.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.0-Daily\출고도우미.exe'
.\scripts\verify-filter.ps1 -Exe '.\releases\ShippingHelper-3.0-Daily\출고도우미.exe'
```

`verify-daily`는 합성 PDF·PNG·JPG를 실제 기존 OCR 엔진으로 자동 접수하고, 일력 기본 진입·자동 분류·체크리스트 선처리·사후 검토·원문 불변·미확인 접수·미검토 검색·백업/복원·별도 재실행을 두 배율에서 검사합니다. `verify-request`는 새 자동 접수 뒤 보조 검토 창을 사용하며 최초 입력값과 사후 수정값을 구분해 검사합니다. 실제 사용자 DB·원본은 테스트하지 않습니다. 아래는 이전 배포별 절차 기록입니다.

## 배차 준비 건 필터 배포

기본 빌드는 `ShippingHelper-3.0-PrepFilter-날짜/출고도우미.exe`입니다. 기존 일력 조회의 준비일 판별을 화면 필터에서 재사용하며 DB·저장 형식·설정은 변경하지 않습니다. 필터는 일력에만 적용하고 세션 중 유지하며 재실행은 꺼짐으로 시작합니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.0-PrepFilter'
.\scripts\verify-filter.ps1 -Exe '.\releases\ShippingHelper-3.0-PrepFilter\출고도우미.exe'
.\scripts\verify-calendar.ps1 -Exe '.\releases\ShippingHelper-3.0-PrepFilter\출고도우미.exe'
.\scripts\verify-dispatch.ps1 -Exe '.\releases\ShippingHelper-3.0-PrepFilter\출고도우미.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.0-PrepFilter\출고도우미.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.0-PrepFilter\출고도우미.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.0-PrepFilter\출고도우미.exe'
.\scripts\verify-exe.ps1 -Exe '.\releases\ShippingHelper-3.0-PrepFilter\출고도우미.exe'
```

`verify-filter`는 합성 출고·원문 fixture와 실제 Windows 창으로 필터·집계·검색 독립·날짜/예정 변경·조회 실패·백업·새 프로세스 재실행을 100%/200% Qt 배율에서 검증합니다. 실제 OCR 엔진은 기존 `verify-request`로 별도 확인합니다. 실제 사용자 DB는 테스트하지 않습니다.

아래는 이전 배포 절차 기록입니다.

## 배차 준비일 일력 배포

기본 빌드는 `ShippingHelper-3.0-Calendar-날짜/출고도우미.exe`입니다. `dispatch_calendar.py`의 조회 확장으로 기존 출고 날짜와 준비일을 묶으며 테이블·인덱스·저장 형식은 바꾸지 않습니다. 기존 날짜 인덱스로 후보 ID를 합치고 배차 정보를 한 번에 읽은 뒤 기존 권장 규칙으로 판별합니다. 자동 권장값을 저장하지 않습니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.0-Calendar'
.\scripts\verify-calendar.ps1 -Exe '.\releases\ShippingHelper-3.0-Calendar\출고도우미.exe'
.\scripts\verify-dispatch.ps1 -Exe '.\releases\ShippingHelper-3.0-Calendar\출고도우미.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.0-Calendar\출고도우미.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.0-Calendar\출고도우미.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.0-Calendar\출고도우미.exe'
.\scripts\verify-exe.ps1 -Exe '.\releases\ShippingHelper-3.0-Calendar\출고도우미.exe'
```

`verify-calendar`는 합성 출고·원본/OCR fixture로 준비일 우선순위·중복 집계·날짜 변경·목록 이유·검색·좁은 창 스크롤·백업·새 프로세스 재실행을 100%/200% Qt 배율에서 검증합니다. 실제 OCR 엔진은 `verify-request`, 기존 캡처/단축키 등은 `verify-exe`로 별도 검증합니다. 실제 사용자 DB는 테스트하지 않습니다.

아래는 이전 배포 절차 기록입니다.

## 배차 요청 준비 시각 배포

기본 빌드는 `ShippingHelper-3.0-Dispatch-날짜/출고도우미.exe`입니다. 조회는 DB를 변경하지 않고 권장을 계산합니다. 최초 직접 지정 저장 때 자동 백업 후 별도 확장 테이블 3개만 추가합니다. 기존 출고·요청서·사전 테이블과 버전은 유지합니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.0-Dispatch'
.\scripts\verify-dispatch.ps1 -Exe '.\releases\ShippingHelper-3.0-Dispatch\출고도우미.exe'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.0-Dispatch\출고도우미.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.0-Dispatch\출고도우미.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.0-Dispatch\출고도우미.exe'
.\scripts\verify-exe.ps1 -Exe '.\releases\ShippingHelper-3.0-Dispatch\출고도우미.exe'
```

`verify-dispatch`는 합성 출고와 원문 fixture로 권장·예정 지정/해제·일정 변경 재확인·이력·원본/사전 보존·백업·새 프로세스 재실행을 100%/200% Qt 배율에서 검증합니다. 실제 기존 OCR 엔진·다중 페이지 입력은 `verify-request`, 캡처/단축키 등은 `verify-exe`로 별도 검증합니다. 실제 업무 DB로 테스트하지 않습니다.

아래는 이전 배포 절차 기록입니다.

## 승인형 로컬 분류 사전 배포

기본 빌드는 `ShippingHelper-3.0-Dictionary-날짜/출고도우미.exe`입니다. 기존 DB와 요청서 보관은 유지하고 최초 승인 시 자동 백업 후 사전 테이블 2개만 추가합니다. 사용한 사전 규칙은 분류 근거 JSON 안의 등록 당시 스냅샷으로 보존합니다. 기존 출고·요청서 테이블 형식과 버전은 바꾸지 않습니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.0-Dictionary'
.\scripts\verify-dictionary.ps1 -Exe '.\releases\ShippingHelper-3.0-Dictionary\출고도우미.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.0-Dictionary\출고도우미.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.0-Dictionary\출고도우미.exe'
.\scripts\verify-exe.ps1 -Exe '.\releases\ShippingHelper-3.0-Dictionary\출고도우미.exe'
```

`verify-dictionary`는 합성 이미지와 정해진 OCR 단어 fixture로 승인·수정·삭제·검수·원문 복사·보관·백업·새 프로세스 재실행을 100%/200% Qt 배율에서 검증합니다. 실제 OCR 엔진·다중 페이지 PDF/PNG/JPG 흐름은 `verify-request`, 기존 캡처·숫자·회전 등은 `verify-exe`로 별도 검증합니다. 실제 업무 DB는 테스트하지 않습니다.

아래 요청서/기존 UI 절차는 이전 배포 기록입니다.

## 요청서 OCR 등록 배포

현재 기본 빌드는 `ShippingHelper-3.0-Requests-날짜/출고도우미.exe`입니다. 문서별 실제 사용자 저장소를 사용하지 않는 합성 QA를 추가했습니다.

```powershell
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.0-Requests'
.\scripts\verify-exe.ps1 -Exe '.\releases\ShippingHelper-3.0-Requests\출고도우미.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.0-Requests\출고도우미.exe'
.\scripts\verify-request.ps1 -Exe '.\releases\ShippingHelper-3.0-Requests\출고도우미.exe'
```

`verify-request`는 실제 기존 로컬 OCR로 합성 PDF/PNG/JPG를 읽고 검수·수정·등록·원본 재열기·복사·내보내기·백업/복원과 별도 프로세스 재실행을 100%/200% Qt 배율에서 검증합니다. 실제 사용자 DB의 문서 확장은 사용자가 첫 검수 등록을 확정할 때만 이루어집니다. 최초 추가 전 자동 백업을 만들고 문서와 출고를 한 트랜잭션에 저장합니다. 기존 출고 테이블의 컬럼과 기본 스키마 버전 1은 유지하고 문서 확장 메타 버전 1을 별도로 둡니다.

아래는 이전 UI/Phase 1 배포 기록입니다.

## 3.0 Phase 1 추가 절차

현재 기본 빌드는 `ShippingHelper-3.0-UI-날짜` 폴더에 `출고도우미.exe`와 출고 안내를 생성합니다. UniOCR은 문서 인식 파트이며 기존 내부 경로·설정 ID는 유지합니다. 아래 본문의 2.0 폴더 이름은 이전 배포 절차 기록입니다.
새 기능을 포함한 전체 테스트는 기존 `scripts/test.ps1`에 자동 포함됩니다.

```powershell
.\.venv\Scripts\python.exe src\uni_ocr\app.py
.\scripts\test.ps1
.\scripts\build.ps1 -Name 'ShippingHelper-3.0-UI'
.\scripts\verify-exe.ps1 -Exe '.\releases\ShippingHelper-3.0-UI\출고도우미.exe'
.\scripts\verify-shipping.ps1 -Exe '.\releases\ShippingHelper-3.0-UI\출고도우미.exe'
```

`verify-shipping`은 합성 전용 DB·설정과 분리한 EXE로 100%·200% Qt 배율에서 출고 등록·수정·상태·메모·검색·백업·복원·재실행·OCR 전환을 검증합니다. DB는 `verification/`에만 만듭니다. 실제 업무 DB로 테스트하지 마세요. 직접 개발 실행은 실제 사용자 로컬 DB를 사용합니다. 배율 검증은 물리적인 서로 다른 DPI 모니터 검증과 구분합니다.
출고 모듈·데이터 위치·지원 범위는 [구조 분석](SHIPPING-3.0-ARCHITECTURE.md), [배포 안내](SHIPPING-3.0-GUIDE.txt)를 참고하세요.

## 기준 환경

- Windows 11 x64, 대화형 데스크톱
- PowerShell 7
- Python 3.12 x64 — 이전 검증에 사용한 버전은 3.12.14
- `src/uni_ocr/requirements-lock.txt`의 패키지 38개 고정 버전
- `src/uni_ocr/models/manifest.json`에 지정된 로컬 모델 2개

1.18~1.22 배포본과 기준 해시는 보존합니다. 2.0 RC1은 새 기능 없이 버전·배포 안내를 정리하며 기존 requirements·spec·OCR 엔진·모델·숫자 규칙은 유지합니다.
새 프로젝트의 스크립트는 루트 위치를 기준으로 경로를 계산하며 이전 프로젝트의 가상환경을 참조하지 않습니다.
가상환경은 설치된 기본 Python 인터프리터에 의존하지만 패키지는 새 `.venv`에 별도로 설치합니다.

## 1. 환경 준비

```powershell
.\scripts\setup.ps1 -PythonExe 'C:\path\to\Python312\python.exe'
```

기본은 네트워크를 사용하지 않는 설치입니다. `.local/wheels` 또는 `-Wheelhouse`로 지정한 폴더에서 패키지를 찾습니다.
별도 위치의 휠을 사용할 경우:

```powershell
.\scripts\setup.ps1 -PythonExe 'C:\path\to\Python312\python.exe' -Wheelhouse 'D:\approved-wheels'
```

개발 의존성의 패키지 인덱스 다운로드를 명시적으로 선택하는 옵션도 있습니다.
이번 이전 검증에서는 이 옵션을 사용하지 않았으며 다른 PC의 온라인 설치는 미검증입니다.

```powershell
.\scripts\setup.ps1 -PythonExe 'C:\path\to\Python312\python.exe' -AllowPackageIndex
```

setup은 기본 Python을 변경하지 않고 `.venv`를 생성합니다. 임시 작업은 `.local/temp`에 두고 환경 변수는 종료 시 복원합니다.
설치 후 `pip check`, 고정 버전 대조, 모델 SHA256 대조를 수행하고 `verification/setup-날짜/`에 기록합니다.
모델을 자동 다운로드하지 않습니다. Git에서 받은 프로젝트에 가중치가 없다면 승인된 1.18 소스 배포본의 `models/*.onnx`를 같은 위치로 준비해야 합니다.

이 PC의 오프라인 휠 준비 기록은 `.local/wheels-manifest.json`에 있습니다.
37개는 기존 다운로드 캐시를 사용했고, setuptools 84.2.1은 기존 설치 파일의 RECORD 해시를 확인한 뒤 순수 Python 휠로 재구성했습니다.
패키지 버전은 바꾸지 않았으며 기존 `.venv` 폴더를 복사하지 않았습니다.

## 2. 전체 테스트

```powershell
.\scripts\test.ps1
```

469개는 1.18 기준 개수입니다. 향후 테스트 추가를 허용하기 위해 스크립트에 개수를 고정하지 않았습니다.
새 실행마다 `verification/tests-날짜/`에 로그·JUnit XML·요약 JSON을 생성합니다. 실패와 건너뛴 항목을 보고서에서 구분합니다.
원본 PDF나 회사 자료 대신 테스트가 생성한 합성 문서를 사용합니다.
GUI·클립보드·전역 키 검증은 잠금이 풀린 Windows 데스크톱에서 수행해야 합니다.

## 3. Windows EXE 빌드

```powershell
.\scripts\build.ps1
```

기본은 날짜가 붙은 새 `releases/UniOCR-2.0-RC1-날짜/` 폴더입니다. 폴더 이름을 지정할 수도 있습니다.

```powershell
.\scripts\build.ps1 -Name 'UniOCR-2.0-RC1'
```

이미 있는 배포 폴더는 덮어쓰지 않고 중단합니다. 재빌드할 때는 다른 이름을 사용하세요.
기존 `UniOCR.spec`를 새 소스 폴더에서 실행하며 `.local` 안에 별도의 PyInstaller 작업/캐시/임시 폴더를 만듭니다.
EXE·사용 안내·라이선스를 생성하고 `verification/build-날짜/`에 로그와 빌드 해시를 기록합니다.
빌드 성공만으로 독립 실행 검증 완료라고 판단하지 않습니다.

## 4. EXE 독립 실행 검증

```powershell
.\scripts\verify-exe.ps1 -Exe '.\releases\UniOCR-2.0-RC1\UniOCR.exe'
```

EXE를 `.local/standalone/날짜/`에 복사하고 Python 경로 없이 실행합니다.
자식 프로세스의 PATH는 Windows 폴더만 제공하고 PYTHONHOME/PYTHONPATH를 제거한 뒤 종료 시 복원합니다.
1.18의 `--verify`를 그대로 사용해 합성 문서 OCR·페이지/파일 복원·선택/복사·숫자 비교·캡처·트레이 등의 흐름을 확인합니다.
검증용 창은 키 입력을 받을 수 있도록 표시합니다. 사용자 설정/시작 항목 대신 격리 설정과 시험 레지스트리를 사용합니다.
`verification/exe-날짜/result/verification.json`과 요약 JSON을 확인하세요. 1.18 기준은 399항목입니다.

다른 PC·Windows 10·회사 보안 환경·탐색기 직접 드래그·실제 재부팅·혼합 DPI 하드웨어의 검증 여부는 별도로 구분합니다.
자동 검증에서 합성 이미지를 저장하는 동작은 일반 앱의 문서/메모리 캐시 정책과 다릅니다.

P1 화면 및 P2 검토 이동의 별도 배율 검증은 아래 명령으로 실행합니다. Windows 디스플레이 설정은 변경하지 않고 각 시험 프로세스에 QT_SCALE_FACTOR를 적용합니다. 기본은 100/125/150/175/200%이며, GUI 시험끼리는 동시에 실행하지 마세요.

```powershell
.\scripts\verify-layout.ps1 -Exe '.\releases\UniOCR-2.0-RC1\UniOCR.exe'
```

EXE를 생략하면 소스 실행을 검증합니다. 결과는 `verification/layout-날짜/summary.json`과 배율별 `layout-verification.json`에 기록됩니다. 논리 창 크기·OCR·스크롤 도구 Tab 접근·원본 복사·숫자 후보 별도 복사·설정/비교 창의 화면 내 배치를 확인합니다. 이는 서로 다른 실제 모니터 DPI 간 이동 검증과 구분합니다.

1.21의 비교 시험은 실제 로컬 영역 OCR의 전후 표시·별도 복사·적용/취소와 두 폭의 비교 창 배치를 확인합니다. 두 번째 적용에는 의도적으로 다른 후보를 넣어 처음 OCR·현재 결과 분리와 페이지/파일 복원을 검사합니다. 이 통제 후보는 정확도 평가 자료가 아닙니다.

## 5. 소스 보존 대조

```powershell
.\.venv\Scripts\python.exe .\scripts\check_source.py --strict
```

`docs/source-baseline.json`에 있는 배포 소스 171개와 해시를 비교합니다.
빌드 작업 폴더와 Python 바이트코드는 별도로 취급하므로 비교 대상에 포함하지 않습니다.
향후 기능 변경 시 기준 1.18과 달라진 파일을 확인하는 용도로 사용하며 일반 빌드를 차단하지 않습니다.

## 배포와 작업 자료

- 모델 가중치는 이 PC에 준비되어 있으나 Git에서 제외합니다. 소스 공유 시 모델·라이선스 제공 방법도 함께 안내하세요.
- `.venv`, `.local`, `verification`, `releases`는 로컬 산출물입니다. Git에 추가하지 않습니다.
- 실제 원문·OCR 결과·민감한 화면 캡처는 이 OneDrive 프로젝트에 저장하지 않습니다.
- P2의 검토 위치는 실행 중 메모리 상태에만 추가합니다. 설정 마이그레이션, 디스크 저장 형식 변경, 모델 교체는 없습니다.

## P3 합성 자료 품질 측정

```powershell
.\scripts\benchmark-quality.ps1
```

이 도구는 제품 소스를 변경하지 않고 1.20 기준 해시를 확인한 뒤 기본 OCR·대비 보정·영역 재인식을 호출합니다. 1.21 작업 소스에서는 의도적으로 기준 불일치로 중단하므로, 재현에는 보존된 1.20 소스와 환경을 사용해야 합니다. 실제 문서를 입력받지 않고 작은 글자·흐린 글자·번호·금액·영문 혼합 코드 120개와 빈 화면 대조군 6개를 생성합니다. 각 경로를 6회씩 순서를 균형 있게 바꿔 실행합니다. 기존 결과를 덮어쓰지 않으며 `verification/quality-날짜/results/`에 입력·정답·원시 출력·시간·보고서를 기록합니다.

CER는 공백만 제외하며 대소문자·구분자·숫자를 그대로 비교합니다. 공백·줄바꿈을 포함한 일치율도 별도로 기록합니다. 영역의 ROI는 자료 생성 시 고정하고, 실제 기본 OCR의 단어를 사용해 기존 영역 확장·패딩·대비 보정 경로를 실행합니다. 영역 후보 원문과 후보 적용을 가정한 병합 결과는 별도 지표입니다. 숫자 후처리 후보를 적용하지 않습니다.

시간은 예열된 엔진의 처리 시간입니다. 모델 준비·최초 추론을 별도 기록하며 파일 생성·GUI·사람의 영역 선택은 제외합니다. 영역 시간은 기본 OCR을 마친 뒤의 추가 시간입니다. 실행 중단·일부 결과만 있는 경우 완료 보고서를 만들지 않습니다. 원시 JSONL은 완료한 실행까지 남습니다.

평가 도구 자체는 다음 명령으로 검사합니다.

```powershell
.\.venv\Scripts\python.exe -m pytest scripts/tests/test_quality_benchmark.py -q
```

1.22의 추가 GUI 시험은 통제된 문자열로 변경·추가·누락 색과 범례, 보존본 탭 기준 전환, 서식 없는 원문 복사, 클립보드 보호 형식, 좁은 창과 적용/취소/되돌리기를 검사합니다. 실제 인식 정확도 평가와 구분합니다.

## 2.0 RC1 마감

이번 RC는 앱 제목 외 기능 코드가 1.22와 동일해야 합니다. 기존 테스트/검증 조건을 수정하지 않고 531개 회귀, EXE 399항목, 다섯 배율 각각 150항목을 실행합니다. build.ps1은 배포안내.txt도 동봉합니다.

실제 사용자 설정과 Run 등록은 scripts/rc_audit.py로 전후 읽기 전용 해시를 기록합니다. 출력은 verification/에만 만들며 설정 원문은 저장하지 않습니다. 전후 대조가 실패하면 실제 설정을 자동 복원하거나 RC 완료로 처리하지 않습니다.

검증 후 scripts/finalize_rc.py에 --tests, --exe, --layout, --build 실행 폴더와 --before, --after 감사 JSON, --identity 실행/서명 관찰 JSON을 전달하면 증거·고지·기존 배포본·ZIP·소스 해시를 대조하고 새 ZIP을 만듭니다. 입력은 verification/로 제한하고 기존 ZIP은 덮어쓰지 않습니다. 고지 목록에 없는 테스트 전용 4개 패키지가 EXE에 없음을 빌드 모듈 목록으로 확인합니다.

[RC 배포 안내](RC-2.0-GUIDE.txt) · [실제 결과와 미검증 범위](RC-2.0-VERIFICATION.md)
