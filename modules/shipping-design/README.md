# 출고 공통 디자인 단독 검사

실제 ShippingWorkspace/ShipmentEditor와 합성 DB만 사용한다. 다른 앱 조립·OCR 엔진·일지·달력 런타임 import를 차단한다. 필수값·저장·조회·배차·증빙 판정은 기존 제품을 재사용한다.

저장소 루트에서:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c modules/shipping-design/pytest.ini modules/shipping-design/tests -q
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/dashboard/tests -q
.venv/Scripts/python.exe -m pytest libraries/uni-ui/tests/test_explicit_presentation.py -q
.venv/Scripts/python.exe -m pytest -c modules/input/pytest.ini modules/input/tests/test_input.py -q -k 'choices_are_explicit or cancelled_and_trashed or item_add_remove_restore or ctrl_s_commits or existing_required_company or editor_shortcut_does_not_save_parent'
```

실제 Windows 검토는 `scripts/출고화면_검토.cmd`를 사용한다. 호출마다 새 합성 DB와 시험 INI를 QA 폴더에 만든다. 이 개발용 실행기는 기존 배포본을 변경하지 않는다.

[범위·결과·제한](../../docs/UI-DESIGN-STEP4-SHIPPING.md). 전체 통합 검사와 최종 배포 빌드는 마지막 단계에 수행한다.
