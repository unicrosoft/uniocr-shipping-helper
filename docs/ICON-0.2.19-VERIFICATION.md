# 업무돌이 0.2.19 — 승인한 새싹 W 적용

2026-11-13. 사용자가 W 시안과 초록 풀잎 포인트를 승인한 뒤 업무돌이 전용 아이콘으로 적용했다. 실제 업무 DB·원문·개인 설정은 사용하지 않는다. UniOCR 엔진/원문·출고 형식7·업무일지 형식1과 기존 기능은 유지한다.

## 변경

- 승인한 SVG를 `assets/workdori.svg`로 보존하고 투명 PNG와10해상도 Windows ICO를 내보냈다. 작은 크기에서도 W를 먼저 읽고 오른쪽 위의 초록 새싹을 구분하도록 기존 시안의 모양을 유지한다.
- WorkdoriWindow가 명시적으로 제품 아이콘을 소유한다. OCR 초기화는 이 명시적 아이콘이 있으면 보존하고, 없으면 기존 UniOCR 아이콘을 사용한다.
- 공용 트레이 어댑터는 자기 소유 창의 아이콘을 사용한다. 소유 창에 없으면 기존 UniOCR 기본값을 유지한다. 전역 QApplication 아이콘/팔레트나 사용자 레지스트리를 바꾸지 않는다.
- 메뉴 모드 EXE에만 Workdori.ico를 포함하고 PE 아이콘으로 지정한다. OCR·출고 단독 빌드의 기존 UniOCR 아이콘 선택은 유지한다. 독립 EXE는 이번에 다시 만들지 않는다.
- source.json에는 고정 assets 폴더의 SVG/PNG/ICO 지문도 포함한다. 실제 문서 이미지나 모델 가중치를 지문 대상에 확대하지 않았다.

기능 코드는 `workdori_branding.py`, `workdori_app.py`, `ocr_runtime.py`, `uni-desktop/tray_controller.py`의 아이콘 소유/선택 부분이다. 그 외는 아이콘 원본/출력·패키징·검증·버전·안내 변경이다. 저장소·업무 판정·백업 수명·기존 캡처/원문 복사 동작은 바꾸지 않는다.

## 검사 이력

신규 브랜드 검사 수정 전2실패·2통과: 업무돌이의 새 아이콘이 없고 단독 모드만 기존대로 동작했다. 적용 후4통과, Qt200% 별도 반복4통과. 기존 통합 실행 회귀와 합쳐66검사가 통과했다. 독립 라이브러리 전체 검사는 반복하지 않았다.

10개의 ICO 크기 모두에서 투명 배경과 초록 포인트 픽셀 존재를 확인했다. 기존0.2.18 EXE는 새 PE 리소스 검사에서 거부돼 잘못된 기존 아이콘을 통과시키지 않는 대조군을 확인했다. 실제 소스 실행의96항목에서 창·실제 트레이 아이콘·다시 열기·미저장 입력·기존 로컬 OCR/복사/PDF 상태·출고/설정 보존을 통과했다.

자동검사: `verification/icon-019-runtime.xml`, `icon-019-branding-200.xml`. 소스 실행: `verification/icon-019-source/result.json`. 대조군: `verification/icon-019-negative-control.json`. 이 경로는 로컬 시험 기록이며 Git에 업무 자료 또는 원본 검사 산출물을 넣지 않는다.

## 최종 EXE·ZIP

최종 통합 EXE: `releases/Workdori-0.2.19-sprout-icon/업무돌이-0.2.19.exe`.

- 실제 EXE의 PE 아이콘 그룹/이미지10개가 승인 ICO와 모두 바이트 일치: `icon-verification.json`.
- 최종 EXE Qt100/200 각각96확인 통과. 두 환경 모두 실제 트레이 사용 가능, 새 아이콘/다시 열기/미저장 입력 보존 확인: `verification/workspace-exe-20261113-172201-517/summary.json`.
- 이전0.2.18의 태그 있는 합성 자료로 Qt100/200 각2회, 총4회 별도 재실행 통과. 매번 출고/업무일지 DB 두 파일 바이트 동일: `verification/icon-019-restarts/summary.json`.
- 소스 지문478파일이 빌드 이후에도 동일하며 아이콘 SVG/PNG/ICO가 포함됐다.
- 이전0.2.18 배포와 ZIP165파일, UniOCR 원본 아이콘, 저장/엔진/백업 수명 코드의 바이트 보존을 확인했다. 실제 업무 자료를 검사에 사용하지 않았다.

EXE SHA256: `4B6DAABA471D1F2F7110CC92E063A99D096BC6869F62D7E8A7E5A48AEBD63F6B`.

[실제 EXE 화면 모음](../releases/Workdori-0.2.19-sprout-icon/실행화면.html). 소스 시안이 아니라 실제 창과 QSystemTrayIcon에서 읽은 아이콘 이미지도 포함한다.

최종 검사/보존 정보는 배포의 `brand-verification.json`에 기록한다. ZIP은 별도 무결성 검사 후 보고한다.

## 한계

Qt200%는 배율 모의 검사이며 실제 혼합 DPI 모니터·Windows 표시 배율 설정 변경·다른 PC를 검증한 것은 아니다. Windows 고정 바로가기/Explorer 아이콘 캐시를 자동으로 지우거나 변경하지 않는다. 기존 버전의 입력을 저장하고 트레이 ‘완전 종료’ 뒤 새 이름의 EXE를 실행한다. 업무일지는 기존 출고 백업과 별도 보관된다.

기존0.2.18 배포·ZIP·UniOCR 아이콘과 관련 저장/엔진 코드의 바이트 보존 여부도 최종 검사에서 확인한다. 이번 요청에는 Git 커밋·업로드를 포함하지 않는다. 재현은 [TEST-AND-BUILD-0.2.19.md](TEST-AND-BUILD-0.2.19.md)를 따른다.

## ZIP 결과

`releases/Workdori-0.2.19-Windows-x64.zip`, 177329335바이트. 포함165파일의 CRC와 원본 파일 일치, 포함 EXE 지문을 확인했다. 업무 DB·원문·개인 설정은 포함하지 않는다. 다른 PC 실행 자체를 검증한 것으로 보고하지 않는다. ZIP SHA256: `8E300EA6769DC856EDFBCDFC8F3E39030A73C5CAED7AEA71B5355F5B67ED621B`. 이 후속 ZIP 기록은 작업공간 일지에 추가했으며 이미 검증한 EXE·기존 배포·ZIP 내용은 다시 변경하지 않았다.
