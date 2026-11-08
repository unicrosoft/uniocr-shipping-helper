# 개발·검증·빌드 절차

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
