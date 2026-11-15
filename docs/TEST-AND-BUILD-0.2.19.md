# 업무돌이 0.2.19 — 새싹 W 아이콘 검사·빌드

0.2.18의 현재 소스와 승인한 파란 W/초록 풀잎 SVG를 기준으로 한다. 기존 배포본·UniOCR 아이콘·업무 DB·설정·OCR 엔진/원문은 보존한다. 새로운 데이터 형식이나 업무 동작을 추가하지 않는다. 합성 자료만 사용하며 GUI 검사는 순서대로 실행한다.

## 재현

Windows·Python3.12 x64·기존 잠금 의존성과 모델이 준비된 환경을 사용한다. 가중치와 실제 업무 자료를 Git 또는 ZIP 시험 자료로 복사하지 않는다.

```powershell
$ErrorActionPreference='Stop'
.venv/Scripts/python.exe scripts/render_workdori_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Icon export failed.' }
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests -q
if ($LASTEXITCODE -ne 0) { throw 'Runtime verification failed.' }
$env:QT_SCALE_FACTOR='2'
try {
    .venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_branding.py -q
    if ($LASTEXITCODE -ne 0) { throw '200 percent brand verification failed.' }
} finally { Remove-Item Env:QT_SCALE_FACTOR -ErrorAction SilentlyContinue }
$buildName='Workdori-0.2.19-sprout-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$releasePath=Join-Path 'releases' $buildName
./scripts/build-modules.ps1 -Name $buildName -Modules menu
.venv/Scripts/python.exe scripts/verify_workdori_icon.py --release $releasePath
if ($LASTEXITCODE -ne 0) { throw 'Embedded Windows icon verification failed.' }
./scripts/verify-workspace.ps1 -Release $releasePath
```

`render_workdori_icon.py`는 `src/uni_ocr/assets/workdori.svg`만 입력으로 사용한다. 1024px 투명 PNG와16·20·24·32·40·48·64·96·128·256px ICO를 생성하며 UniOCR SVG/PNG/ICO를 건드리지 않는다. GUI가 없는 렌더링 환경에서는 해당 실행 프로세스에만 `QT_QPA_PLATFORM=offscreen`을 지정할 수 있다. 실제 EXE/트레이 검사에는 이를 지정하지 않는다.

새 브랜드4사례는 통합/단독 OCR/단독 출고의 실제 창과 소유 보조 창, 트레이의 소유 창 아이콘 선택·기존 기본값을 검사한다. `verify_workdori_icon.py`는 기존 패키징 의존성pefile로 실제 EXE의 Windows 아이콘 그룹/이미지 리소스10개를 ICO의 픽셀 데이터와 바이트 대조한다. 단순 파일 이름/버전만으로 새 아이콘 적용을 보고하지 않는다. 기존0.2.18 EXE는 이 새 아이콘 검사에서 실패하는 대조군으로 사용할 수 있으며 기존 파일을 수정하지 않는다.

실제 workspace 검사기는 새 합성 DB와 가짜 시작프로그램 저장소를 사용한다. Windows 트레이가 제공되면 실제 트레이 아이콘·다시 열기·미저장 입력 보존까지 확인하고, 제공되지 않으면 보고서 `tray_available`/`unverified`에 기록한다. Qt100/200 별도 EXE 프로세스이며 물리 혼합 DPI·고정 바로가기·Explorer 캐시 확인을 대신하지 않는다.

아이콘 SVG/PNG/ICO도 source.json의 소스 지문 대상이다. 선택한 통합 EXE와 라이선스·안내만 새 ZIP으로 묶고 기존 업무 DB·원문·개인 설정은 넣지 않는다. ZIP CRC와 포함 EXE 지문을 확인하며 기존 ZIP을 덮어쓰지 않는다. 실제 검사 결과는 ICON-0.2.19-VERIFICATION.md에 기록한다.
