# UniOCR 1.18 작업 폴더 이전 검증

2026-10-25 · Windows 11 x64 · 앱 기능 변경 없음

## 결과

기존 배포 소스 **171개를 바이트 변경 없이** 새 프로젝트로 복사했습니다.
원래 소스와 배포 파일 **2,613개의 이전 전후 경로·크기·SHA256이 동일**합니다. 원본은 이동하거나 삭제하지 않았습니다.

| 구분 | 경로 |
|---|---|
| 원래 프로젝트 | `C:\Users\unicr\Documents\Codex\2026-10-22\referenced-chatgpt-conversation-this-is-an` |
| 새 프로젝트 | `C:\Users\unicr\OneDrive\문서\ChatGPT\UNIOCR` |
| 새 소스 | `src/uni_ocr/` |
| 새 개발 환경 | `.venv/` |
| 새 빌드 | `releases/UniOCR-1.18-relocated/UniOCR.exe` |

## 새 경로에서 실제 검증한 것

- 새 가상환경에서 1.18 고정 버전 의존성 38개 일치, `pip check` 통과.
- 로컬 모델 2개의 SHA256 일치. 새 모델 다운로드 없음.
- 기본 Python 3.12.14 x64로 별도 가상환경 생성. 기존 가상환경을 복사하지 않았습니다.
- 모듈 검색 경로에 이전 작업 폴더가 없으며 사용자 site-packages도 비활성입니다.
- 기본 임시 폴더 접근 오류를 피하도록 프로젝트 임시 폴더를 사용하고, 깨끗한 가상환경/pip 초기화도 별도로 확인했습니다.
- 새 `scripts/test.ps1`로 **469개 통과**, 실패·오류·건너뜀 0. JUnit 실행 시간 149.978초.
- 새 `scripts/build.ps1`로 EXE 빌드 성공. 기존 spec과 앱 코드는 그대로 사용했습니다.
- 새 `scripts/verify-exe.ps1`로 **399항목 통과**, 종료 코드 0.
- 복사한 EXE를 별도 폴더에서 Windows 전용 PATH로 실행하고 PYTHONHOME/PYTHONPATH를 제거했습니다.
- PDF·이미지 OCR, 파일/페이지 메모리 복원, 원본 선택·복사, 숫자 비교, 캡처·트레이 등 기존 통합 검증을 수행했습니다.
- 원본 보존 해시는 `.local/migration/original-before.json`과 `original-after.json`에서 대조했습니다.

## 재실행 절차와 증거

개발 절차는 [DEVELOPMENT.md](DEVELOPMENT.md), 소스 기준은 [source-baseline.json](source-baseline.json)을 참고하세요.

- 환경 기록: [`verification/setup-20261025-163407-648/environment.json`](../verification/setup-20261025-163407-648/environment.json)
- 테스트: [`verification/tests-20261025-163531-165/pytest.xml`](../verification/tests-20261025-163531-165/pytest.xml)
- 빌드 로그: [`verification/build-20261025-163528-325/build.log`](../verification/build-20261025-163528-325/build.log)
- EXE 검증: [`verification/exe-20261025-163926-565/result/verification.json`](../verification/exe-20261025-163926-565/result/verification.json)
- 요약: [migration-verification.json](migration-verification.json)

## 의존성 준비 방식

외부 다운로드 없이 기존 로컬 캐시의 휠 37개를 사용했습니다.
캐시에 없는 setuptools 84.2.1은 기존 설치의 RECORD 해시를 검증하고 순수 Python 휠로 재구성했습니다.
패키지 버전은 원래 requirements-lock.txt와 같습니다. 휠 출처·해시는 `.local/wheels-manifest.json`에 기록했습니다.
setup의 명시적 온라인 설치 옵션은 이번 검증에서 사용하지 않았습니다.

## 유지한 것과 검증 범위

OCR 엔진·모델·설정 저장 형식·문서 처리·복사·숫자 규칙·메모리 복원 기능을 변경하지 않았습니다.
앱 소스, 기존 테스트, requirements, spec은 1.18 배포 ZIP과 동일합니다.
새 스크립트/문서/기준 해시/Git 제외 규칙만 프로젝트 루트에 추가했습니다.
모델·가상환경·로컬 캐시·검증 결과·배포물은 이 PC에 존재하지만 Git에서 제외합니다.
새 EXE는 빌드 경로와 빌드 정보가 달라 원래 EXE와 바이트 동일성을 요구하지 않았습니다.
소스/모델 동일성과 실제 회귀·독립 실행 검증으로 확인했습니다.

다른 PC·Windows 10·회사 보안 환경·온라인 의존성 설치는 미검증입니다.
탐색기 직접 드래그·실제 재부팅/로그인·혼합 DPI 하드웨어의 전체 흐름도 기존과 같이 미검증입니다.
성능 향상이나 다른 PC 호환성을 이번 이전 작업으로 입증하지 않았습니다.
이 OneDrive 프로젝트에는 실제 회사 원문이나 OCR 결과를 넣지 않았으며, 검증에는 합성 자료만 사용했습니다.
