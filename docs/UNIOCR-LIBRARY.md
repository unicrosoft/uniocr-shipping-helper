# UniOCR 독립 라이브러리 — 구조와 호출 경계

2026-11-08. 출고도우미 3.35의 OCR 구현을 `libraries/uniocr`에 분리했습니다. 배포명은 `uniocr-local`, Python import 이름은 `uniocr`, 라이브러리 버전은 `0.1.0`입니다. 출고도우미와 라이브러리 버전은 별도로 관리합니다. 기존 3.35 배포본과 단독 UniOCR 2.0 RC3는 보존합니다.

## 코드 경계

| 위치 | 역할 |
| --- | --- |
| `libraries/uniocr/src/uniocr/_core.py` | 기존 문서 렌더링·단어 좌표·신뢰도·OCR 엔진. 인식 알고리즘 그대로 이동 |
| `libraries/uniocr/src/uniocr/_adapter.py` | 기존 RapidOCR 문자별 점수 정렬 어댑터 |
| `libraries/uniocr/src/uniocr/region.py` | 기존 영역 재인식 후보·명시적 병합 |
| `libraries/uniocr/src/uniocr/numeric.py` | 기존 숫자 전용 영역 보정 후보 |
| `libraries/uniocr/src/uniocr/api.py` | 외부 호출용 동기 API와 불변 페이지·문서 결과 |
| `src/uni_ocr/core.py`, `region.py`, `numeric_correction.py`, `ocr_adapter.py` | 기존 import를 보존하는 얇은 호환 연결부 |
| `src/uni_ocr/_uniocr_library.py` | 소스 실행 시 형제 라이브러리 경로 연결. 외부 설치 패키지는 사용하지 않음 |
| `src/uni_ocr/UniOCR.spec` | EXE에 형제 라이브러리를 포함하도록 검색 경로 추가 |

OCR 구현은 한 곳에만 있습니다. 기존 앱의 `LocalOCR`는 모델 경로만 기존 `models`/`_MEIPASS/models`로 전달합니다. 새 라이브러리는 출고도우미의 폴더를 탐색하거나 앱·DB·Qt를 import하지 않습니다. 구형 소스 import를 제거하지 않았으므로 기존 작업 스레드·콜백·원문 복사·날짜 판단·출고 저장 코드는 변경하지 않았습니다. 저장된 OCR JSON의 필드도 그대로입니다.

## 인터페이스

```python
from uniocr import UniOCR

ocr = UniOCR(model_root="models")
document = ocr.recognize_file("request.pdf")
for page in document.pages:
    print(page.index, page.text)

# memory_image는 PIL.Image
page = ocr.recognize_image(memory_image, enhance=False, rotation=0)
```

호출·좌표 기준·모델 준비·영역/숫자 후보·오류·협조적 취소·스트림 해제의 상세 계약과 예시는 [라이브러리 안내](../libraries/uniocr/README.md)에 있습니다. `iter_file`을 중간에 종료하면 `.close()` 또는 `contextlib.closing`을 사용합니다. 결과에는 원시 OCR 문자열·polygon·line·order·confidence를 보존합니다. 보정 후보는 자동으로 적용하거나 복사하지 않습니다.

## 오프라인과 데이터 보존

기존 로컬 모델 2개와 SHA256 검증·전처리·엔진 설정을 유지합니다. 새 모델·외부 서버·자동 다운로드는 추가하지 않았습니다. 라이브러리 import나 생성은 호스트의 전역 네트워크 정책을 바꾸지 않습니다. 전용 OCR 프로세스 전체에서 Python 네트워크도 차단하려면 기존 `install_offline_guard()`를 명시적으로 호출합니다. 기존 앱의 오프라인 차단 호출은 그대로입니다.

GUI·화면 캡처·선택·클립보드·출고 분류·DB·사전·일정·검수창은 앱에 남깁니다. 라이브러리는 파일을 읽고 결과를 반환하며 출고를 자동 생성하거나 입력 필드를 수정하지 않습니다. 실제 업무 DB는 테스트에 사용하지 않습니다.

## 개발·검증

```powershell
# 저장소의 독립 테스트; GUI 테스트 설정과 분리
scripts/test-library.ps1

# 기존 프로그램 전체 회귀 테스트
scripts/test.ps1

# 기존 로컬 wheel과 모델만으로 새 배포 폴더에 라이브러리 묶음 생성
scripts/build-library.ps1 -Name UniOCR-library-custom

# Qt가 없는 새 환경에 오프라인 설치 후, 설치된 wheel의 테스트 실행
scripts/verify-library-package.ps1 -Bundle releases/UniOCR-library-custom
```

`scripts/verify_library_parity.py`는 이전 소스 ZIP과 설치한 라이브러리를 별도 프로세스에서 비교합니다. 개인 샘플 설정은 인자로만 전달하고, 결과에는 문자열 대신 인식 텍스트·좌표·신뢰도 해시를 기록합니다. 샘플 사본은 성공 후 경계가 확인된 임시 폴더에서만 정리합니다.

앞으로 출고도우미의 전체 소스를 복사하거나 압축할 때는 기존 `src/uni_ocr`, `scripts` 등에 **`libraries/uniocr`도 함께 포함**해야 합니다. 앱 폴더만 복사하는 구형 배포 스크립트를 새 버전에 그대로 재사용하지 않습니다. 독립 라이브러리 묶음에는 자체 소스·테스트·오프라인 의존성·모델·라이선스가 포함됩니다.

Windows 11 / Python 3.12 x64 기준입니다. API는 동기이며 호출자는 GUI 작업 스레드를 관리해야 합니다. 한 인스턴스의 병렬 호출이나 여러 스레드의 PDF 동시 렌더링은 지원하지 않습니다. 다른 OS·다른 Python 버전은 별도 검증 대상입니다. 실제 실행 결과와 미검증 범위는 [검증 기록](UNIOCR-LIBRARY-VERIFICATION.md)에 구분합니다.
