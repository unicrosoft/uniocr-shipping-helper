# uni-desktop-local

Windows 공통 어댑터다. 업무돌이·출고·OCR·DB를 import하지 않는다.
캡처(원본 픽셀), 전역 단축키, 트레이, 단일 실행, 설정 저장과 선택적 자동 실행을 제공한다.

호출자가 창·동작·설정 파일·실행 namespace를 명시한다. import만으로 DB·설정·레지스트리를
열거나 수정하지 않는다. 자동 실행 변경은 `WindowsStartup.apply`를 명시적으로 호출할 때만 한다.
기존 호환용 기본 설정 경로/레지스트리 이름은 유지되어 있으며, 새로운 앱 조립에서는 경로를 주입한다.

`capture.CaptureError`는 라이브러리의 오류다. 기존 OCR 어댑터는 기존 `DocumentError` 계약을 유지한다.
트레이의 native 소유 창과 작업 콜백 객체를 별도로 주입할 수 있다.

단독 검사: 저장소의 `scripts/test-desktop-library.ps1`.
설치한 wheel 검사는 업무 모듈·OCR 엔진이 없는 별도 환경에서도 수행한다.
