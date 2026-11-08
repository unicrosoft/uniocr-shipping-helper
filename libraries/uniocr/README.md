# UniOCR Local 0.1.0

출고도우미 3.35에서 분리한 **독립 Python OCR 라이브러리**입니다. GUI·출고 분류·DB·설정·트레이·캡처·클립보드에 의존하지 않습니다. 기존 RapidOCR 3.10 / PP-OCRv5 한국어·영어 엔진, 파라미터, 전처리, 단어 좌표·신뢰도, 숫자 보정 후보 규칙을 그대로 사용합니다. 기존 데스크톱 프로그램도 이 구현에 위임합니다.

## 설치와 모델

Python 3.12 x64와 기존 의존성이 필요합니다. 검증한 버전은 `pyproject.toml`과 `requirements-runtime-lock.txt`에 기록합니다. 패키지·의존성·모델을 준비한 뒤 인식은 인터넷 없이 실행됩니다. 자동 설치·모델 다운로드 기능은 없습니다.

```powershell
python -m pip install --no-index --find-links .\wheelhouse uniocr-local
```

코드 wheel과 모델은 분리합니다. 제공한 모델 폴더의 기존 `manifest.json` 및 다음 파일을 **함께** 유지하고 `model_root`로 전달하세요. 로딩 시 기존 SHA256 검사를 수행하며 파일이 없거나 손상되면 실패합니다. 모델 파일을 수정·재학습하지 않습니다.

- `ch_PP-OCRv5_det_mobile.onnx`
- `korean_PP-OCRv5_rec_mobile.onnx`

## 외부 호출

```python
from pathlib import Path
from PIL import Image
from uniocr import UniOCR, install_offline_guard

# 전용 OCR 프로세스에서 모든 Python 네트워크 호출도 차단할 때만 명시적으로 호출.
# 라이브러리 import/생성은 호스트 프로그램의 전역 네트워크 정책을 바꾸지 않음.
install_offline_guard()
ocr = UniOCR(model_root=Path("models"))

result = ocr.recognize_file("request.pdf")  # PDF/JPG/JPEG/PNG
for page in result.pages:
    print(page.index, page.width, page.height, page.text)
    for word in page.words:
        print(word.text, word.polygon, word.line, word.order, word.confidence)

# 0부터 시작하는 페이지 번호; 선택 순서 유지. None=전체, []=빈 결과.
second = ocr.recognize_file("request.pdf", pages=[1], enhance=True)

image = Image.new("RGB", (800, 600), "white")
memory_result = ocr.recognize_image(image, rotation=1)  # 90도 시계 방향
data = result.to_dict()  # JSON으로 직렬화 가능; 파일 저장·전송은 하지 않음
```

`PageResult`/`DocumentResult`/`Word`는 불변 결과입니다. `text`는 기존 `selection_text`와 같은 줄·단어 순서이고 문서 전체는 페이지 사이에 빈 줄을 넣습니다. 결과에는 최초 인식 문자열을 그대로 담으며 숫자 보정을 자동 적용하지 않습니다. `to_dict()`의 좌표는 tuple이며 JSON 직렬화하면 배열이 됩니다.

파일 렌더링은 기존과 같습니다. PDF는 기존 배율로 렌더링하고 이미지 파일은 EXIF 방향·흰 배경·최대 변 길이 4000px를 처리합니다. 좌표는 **원본 파일의 픽셀이나 PDF 포인트가 아니라 렌더링 후 회전한 이미지의 픽셀** 기준입니다. 메모리 PIL 이미지는 캡처처럼 주어진 픽셀을 사용하며 크기를 줄이거나 EXIF 방향을 다시 적용하지 않습니다. 회전은 0~3, 대비 보정은 명시적 `enhance=True`일 때만 적용합니다. 원본 파일·PIL 이미지는 변경하지 않습니다.

## 영역 재인식과 숫자 후보

```python
from uniocr import LocalOCR, recognize_region, merge_region, propose_numeric_correction

engine = LocalOCR(model_root="models")  # 기존 저수준 recognize(image, enhance=False)
words = engine.recognize(image)
candidate = recognize_region(image, words, (20, 20, 300, 100), engine)
# 사용자 승인 후에만 직접 적용. words는 변경되지 않음.
applied = merge_region(words, candidate)

proposal = propose_numeric_correction("12O34", numeric_context=True)
assert proposal.original == "12O34"
assert proposal.corrected == "12034"
```

## 오류·취소·수명

동기 API이므로 GUI에서는 호출하는 앱이 기존처럼 작업 스레드를 사용하세요. 같은 인스턴스의 병렬 호출 및 PDFium 문서의 스레드 간 동시 렌더링은 지원하지 않습니다. GPU·새 모델·네이티브 크래시 격리 프로세스·HTTP 서버·C DLL API는 이번 분리에 추가하지 않았습니다.

- `DocumentError`: 입력 파일, 모델 검증, 좌표·옵션 문제. 기존 메시지와 저수준 예외 동작을 유지합니다. 그 밖의 엔진 예외는 호출자에게 전달되며 로그에 원문을 자동 기록하지 않습니다.
- `CancelledError`: `cancelled=lambda: ...`가 참이면 페이지 전후에 취소. 진행 중인 네이티브 인식을 강제 중단하지 않습니다. `recognize_file`은 취소 시 완성된 결과로 반환하지 않습니다.
- `iter_file`은 페이지별 결과를 순차 제공하므로 이미 전달한 페이지는 호출자가 보유합니다. 중간에 멈출 때 `contextlib.closing(ocr.iter_file(...))` 또는 `.close()`로 PDF를 해제하세요. 오류·취소·정상 소진 시 자동 해제됩니다.
- 저수준 `Document`를 직접 사용하면 기존처럼 `try/finally`에서 `.close()`하세요.
- 어떤 API도 출고를 등록하거나 체크리스트·클립보드·DB·파일 내용을 수정하지 않습니다. 모델 로딩 전 ONNX Runtime 원격측정도 기존처럼 비활성화합니다. 인터넷을 사용하는 별도 기능과 함께 임베딩할 때는 `install_offline_guard()`가 **프로세스 전체에 영구 적용되는 명시적 선택**임에 유의하세요.

## 단독 테스트

데스크톱 코드나 Qt를 import하지 않는 별도 테스트입니다. 합성 PDF/JPG/PNG와 로컬 모델로 실제 인식·한영 텍스트·좌표·신뢰도·회전·영역 후보·숫자 후보·취소·실패·파일 해제를 확인합니다.

```powershell
$env:UNIOCR_TEST_MODELS = (Resolve-Path .\models).Path
# 합성 한글 렌더링용 글꼴만 필요. 기본은 Windows malgun.ttf.
python -m pytest -c .\pyproject.toml .\tests
```

저장소에서는 `scripts/test-library.ps1`로 실행합니다. GUI 전체 회귀 테스트는 기존 `scripts/test.ps1`로 별도 실행합니다. 단독 라이브러리 테스트를 기존 기능 수에 중복 합산하지 않습니다.
