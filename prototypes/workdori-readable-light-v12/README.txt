업무돌이 UI 디자인 시스템 v1.2 - 폰트·아이콘 검토
2026-11-19 / 대표 8화면 / 실제 업무 미연결

검토 화면
N01 홈 / N02 출고 조회 / N05 출고 등록 / N08 AJ 전표 목록
N10 KPP 관리 / N11 마감·정산 / N12 달력 / N16 거래처 관리
기존 v1.1과 앞선 시제품을 보존하고 새 폴더에서만 작성했습니다.
제품 코드·업무 DB·원문·설정·기존 EXE는 변경하지 않았습니다.

글꼴
Pretendard 1.3.9 공식 배포본의 수정하지 않은 TTF 3종을 포함합니다.
Regular 400 / Semibold 600 / Bold 700의 실제 면을 로드합니다.
본문·표·입력 18px / 보조 16px 이상 / 화면 제목 28px Bold 700.
중요 정보·선택 행은 600입니다. 기존 색상·8px 그리드·선택 배경을 유지합니다.
Qt 리소스 design-system.rcc에서 앱 전용으로 로드하므로 OS 글꼴 설치가 없습니다.
현재 환경에서 로드 전 Pretendard 미설치 상태와 로드 후 표시를 확인했습니다.
실행 중 네트워크 다운로드가 없고, 자산 준비 단계에서만 공식 배포본을 받았습니다.

숫자
OpenType tnum 기능을 명시적으로 켭니다. 각 굵기 안에서 0~9의 폭이 같습니다.
굵기 사이에서 숫자의 실제 폭까지 동일하다는 의미는 아닙니다.
600 폭으로 줄바꿈·생략·텍스트 원점을 예약해 선택 시 배치 흔들림을 막습니다.
따라서 일부 긴 값은 조금 일찍 생략될 수 있고, 전체 값은 툴팁·상세에 유지합니다.

아이콘
Lucide 1.75.0 / 공식 lucide-static 패키지에서 SVG 30개를 선택했습니다.
일반·메뉴 24px / 선 2, 작은 도움말·검색 18px / 선 2.5.
QIconEngine과 QSvgRenderer가 요청 크기에 맞춰 벡터를 렌더링합니다.
기능별 매핑을 공통으로 사용하고 저장·취소·삭제에 한글 이름을 함께 둡니다.
체크·드롭다운 표시용 2개 SVG는 색상만 바꾼 사본이며 원본은 별도 보관합니다.
상태·선택·위험·비활성 색상은 기존 팔레트에서 가져옵니다.

라이선스와 버전
assets/THIRD-PARTY-NOTICES.txt 및 assets/licenses/에 전체 고지를 보관합니다.
Pretendard: SIL Open Font License 1.1 / Reserved Font Name Pretendard.
Lucide: ISC, Feather 유래 아이콘은 MIT 고지도 포함.
재배포 시 저작권·허가·면책 고지를 함께 보관합니다.
assets/manifest.json은 버전·커밋·원본 파일 SHA-256·공식 패키지 무결성을 기록합니다.
원본 글꼴을 개명·변환·편집하지 않았으며 PDF는 글꼴을 문서에 임베딩합니다.
공식 출처:
https://github.com/orioncactus/pretendard/releases/tag/v1.3.9
https://github.com/orioncactus/pretendard/blob/v1.3.9/LICENSE
https://github.com/lucide-icons/lucide/releases/tag/1.75.0
https://github.com/lucide-icons/lucide/blob/1.75.0/LICENSE

검증
기존 UI 보호 검사와 글꼴·아이콘·자산 검사를 포함한 세부 자동 확인 191항목 통과.
이 숫자는 업무 기능 191개를 뜻하지 않습니다. 자산 해시와 반복 조건도 포함합니다.
Qt 100/125/150% 모사는 같은 56항목을 각 조건에서 검사했습니다.
세 조건의 표 줄바꿈이 같고, 기준 긴 혼합 문구는 모두 2줄로 표시됐습니다.
각 배율에서 숫자 폭·선택 배치·SVG·스크롤 후 저장 접근을 확인했습니다.
초기 글리프 검사 3건은 검사기가 supportsCharacter에 비ASCII 문자열을 넘겨 오판했습니다.
정수 코드포인트 검사와 실제 QTextLayout 글리프 실행 결과로 교차 검증해 바로잡았습니다.
제품·OCR 라이브러리 전체 회귀 검사는 요청 범위가 아니므로 실행하지 않았습니다.

공간 제약·미검증
현재 시제품은 1920 x 1080 논리 캔버스 고정입니다.
FHD의 125/150% 논리 창에서는 가로·세로 스크롤이 필요합니다.
100%에서도 시제품 선택 도구·창 프레임 때문에 작은 스크롤 범위가 생깁니다.
이는 전체 화면 자동 맞춤이나 반응형 배치가 검증된 상태가 아닙니다.
실제 Windows 모니터 배율, 다른 PC, 고령 사용자, IME, 드문 문자·모든 이모지는 미검증.
실제 제품 EXE의 내장 자산 패키징·실행도 수행하지 않았습니다.
제품 적용 전 창 폭별 재배치와 실제 모니터 가독성은 별도 UI 검토가 필요합니다.
tnum은 Qt 6.7 이상 API를 사용하며 이번 검사는 PySide6/Qt 6.12.0입니다.
정식 제품 적용 시 해당 제품의 Qt 버전으로 리소스 재컴파일·패키징 검증이 필요합니다.

결과물
output/pdf/workdori-readable-light-v12-20261119/ 의 23쪽 PDF
output/design/workdori-readable-light-v12-20261119/after/ 의 1920 x 1080 8화면
before/ 는 같은 조건의 v1.1 맑은 고딕 시안입니다.
scales/100,125,150/ 에 배율별 전체 캔버스와 스크롤 전후 화면을 보관합니다.

개발용 재현
일반 검토자는 PDF를 열면 됩니다. 제품 EXE나 업무 자료는 필요하지 않습니다.
프로젝트 가상 환경에서 app.py를 실행하면 시제품을 조작할 수 있습니다.
기존 시제품을 참조하므로 이 폴더만 복사해서는 실행되지 않습니다.
resources.qrc를 pyside6-rcc --binary로 컴파일해 assets/design-system.rcc를 만듭니다.
QT_QPA_PLATFORM=offscreen, QT_SCALE_FACTOR=1, PYTHONUTF8=1에서
capture.py --mode before / --mode after 를 각각 실행합니다.
boards.py는 글꼴·아이콘 예시를 만들고 scale_review.py는
QT_SCALE_FACTOR=1 / 1.25 / 1.5를 각각 별도 프로세스로 사용합니다.
기존 캡처 폴더를 덮어쓰지 않으며 새 결과 폴더를 사용해야 합니다.
ReportLab·Pillow 번들 Python으로 build_pdf.py 실행 후 전 페이지를 렌더링합니다.
verify_pdf.py로 PDF·자산·기존 소스 보존을 확인합니다.
커밋·업로드·제품 EXE 빌드는 이번 작업에 포함하지 않습니다.
