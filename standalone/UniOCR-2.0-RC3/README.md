# UniOCR

Windows에서 PDF·JPG·PNG를 로컬 OCR하고 원본 위에서 글자를 선택·복사하는 프로그램입니다.
현재 배포 후보는 **2.0 RC3**입니다. RC2를 기준으로 하단 ‘선택한 글자 미리보기’에서 필요한 글자만 드래그해 Ctrl+C·우클릭·선택 복사로 복사합니다. 미리보기는 읽기 전용이고 기존 OCR·원문·클립보드 보호·로컬 오프라인 처리를 유지합니다.

[RC3 사용 안내](docs/RC-2.0-RC3-GUIDE.txt) · [RC3 변경·검증](docs/RC-2.0-RC3-VERIFICATION.md)


## 프로그램 실행

새 실행 파일은 `releases/UniOCR-2.0-RC3/UniOCR.exe`에 생성합니다. RC1과 1.18~1.22 배포본은 별도로 보존합니다.
기존 UniOCR가 실행 중이라면 트레이에서 **완전 종료**한 뒤 실행하세요.
PDF 페이지별 OCR·확대·스크롤·선택·회전 복원은 실행 중 메모리에만 유지합니다.
RC2의 이미지 복사·실행·업그레이드·복귀 방법은 [배포 안내](docs/RC-2.0-RC2-GUIDE.txt)를 먼저 참고하세요.
캡처 직후 다른 앱에서 Ctrl+V로 이미지를 붙일 수 있습니다. 글자를 복사하면 현재 클립보드는 텍스트로 바뀝니다. Win+V 저장 기록 제외는 기존 보안 정책 그대로입니다.
[RC2 수정·검증 결과](docs/RC-2.0-RC2-VERIFICATION.md)
[RC 검증 결과와 미확인 항목](docs/RC-2.0-VERIFICATION.md) · [마감 체크리스트](docs/RC-2.0-CHECKLIST.md)
자세한 기능 안내는 [사용 안내](src/uni_ocr/README.txt)를 참고하세요.
새 검토 기능은 [확인 권장 단어 검토 안내](docs/REVIEW-1.20.md)에 설명되어 있습니다.
영역 후보 적용·취소·처음 OCR 보존은 [영역 비교 안내](docs/REGION-COMPARE-1.21.md)를 참고하세요.
테스트와 EXE 검증 범위는 [1.21 검증 보고서](docs/REGION-VERIFICATION-1.21.md)에 기록합니다.
색 표시의 의미와 검증 범위는 [1.22 변경 표시 안내](docs/DIFFERENCE-1.22.md)를 참고하세요.
최종 테스트·배율·EXE 검증 기록은 [1.22 검증 보고서](docs/DIFFERENCE-VERIFICATION-1.22.md)에 정리합니다.
1.20 기준 P3의 합성 자료 비교 결과와 측정 한계는 [인식 품질 평가 보고서](docs/P3-QUALITY-1.20.md)에 정리했습니다.

## 프로젝트 구조

| 경로 | 내용 |
|---|---|
| `src/uni_ocr/` | 앱 코드·테스트·아이콘·모델·라이선스. 1.18 기준 해시와 비교 가능 |
| `scripts/` | 새 경로용 환경 준비·테스트·빌드·EXE 검증·소스 대조 스크립트 |
| `docs/` | 개발 절차, 소스 기준 해시, 이전 검증 결과 |
| `licenses/third-party/` | 기존 배포본의 외부 배포용 라이선스 고지 |
| `.venv/` | 이 프로젝트 전용 Python 환경 — Git 제외 |
| `.local/` | 로컬 휠·빌드·임시 파일 — Git 제외 |
| `verification/` | 합성 자료를 사용한 테스트 보고서·화면 캡처 — Git 제외 |
| `releases/` | 새 경로에서 생성한 배포물 — Git 제외 |

## 개발용 실행 순서

Windows의 PowerShell 7, Python 3.12 x64를 기준으로 합니다.
프로젝트 루트에서 다음 순서로 실행합니다. 이미 설치한 환경에서는 setup을 반복할 필요가 없습니다.

```powershell
.\scripts\setup.ps1 -PythonExe 'C:\path\to\Python312\python.exe'
.\scripts\test.ps1
.\scripts\build.ps1
.\scripts\verify-exe.ps1 -Exe '.\releases\생성된-폴더\UniOCR.exe'
```

설치 스크립트는 기본적으로 `.local/wheels`의 고정 버전 패키지만 사용합니다.
다른 PC에서의 준비와 정확한 옵션은 [개발 절차](docs/DEVELOPMENT.md)를 참고하세요.
원본 소스 대조는 다음 명령으로 수행합니다. 향후 기능을 수정하면 차이가 표시되는 것이 정상입니다.

```powershell
.\.venv\Scripts\python.exe .\scripts\check_source.py --strict
```

## 자료 취급

실제 회사 문서·OCR 결과·자격 증명을 프로젝트나 배포본에 포함하지 않습니다.
이 폴더는 OneDrive 경로이므로 개발 검증에는 합성 자료만 사용합니다.
모델 가중치·가상환경·로컬 캐시·검증 산출물은 Git에서 제외합니다. 앱의 오프라인 처리와 메모리 상태 유지 방식은 변경하지 않았습니다.

원본 폴더 보존 여부와 이 경로에서 실제 확인한 결과는 [이전 검증 보고서](docs/MIGRATION-1.18.md)에 정리합니다.
