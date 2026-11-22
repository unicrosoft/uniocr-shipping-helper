from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import pytest
from model import Spec,fixtures,collect,sales_groups,customer_groups,freight_groups,aj_groups,document,money


def test_sales_confirmed_only_separate_company_and_tax():
    s=collect(fixtures(),Spec());g=sales_groups(s)
    assert len(g)==4
    assert g[('합성 우리업체 A','included')]==Decimal('2000000')
    assert g[('합성 우리업체 A','excluded')]==Decimal('2400000')
    assert g[('합성 우리업체 A','unknown')]==Decimal('3600000')
    assert g[('합성 우리업체 B','included')]==Decimal('4000000')


def test_manual_amount_not_repriced_and_source_is_unchanged():
    source=fixtures();before=deepcopy(source);source['sales'][1]['price']='99999'
    s=collect(source,Spec())
    assert sales_groups(s)[('합성 우리업체 A','excluded')]==Decimal('2400000')
    assert source['sales'][1]['final']==before['sales'][1]['final']
    assert money('1234567.50')=='1,234,567.5원'


def test_carrier_only_affects_freight_and_zero_is_known():
    data=fixtures();a=collect(data,Spec());b=collect(data,replace(Spec(),carrier='제이엘'))
    assert a['sales']==b['sales'] and a['aj']==b['aj']
    assert len(b['freight'])==2
    assert freight_groups(a)[('합성 우리업체 A','고쏙')]==Decimal('330000')
    assert a['freight'][3]['fare']=='0' and money('0')=='0원'
    assert a['freight'][2]['fare'] is None


def test_customer_filter_only_sales_and_preserves_group_meaning(page):
    old=page.snapshot
    page.customer.setCurrentText('합성 새봄상사')
    assert not page.print_scope.isEnabled()
    page.query.click();s=page.snapshot
    assert s['freight']==old['freight'] and s['aj']==old['aj']
    assert len(s['sales'])==2
    assert customer_groups(s)=={('합성 우리업체 A','합성 새봄상사','excluded'):Decimal('2400000'),('합성 우리업체 A','합성 새봄상사','unknown'):Decimal('3600000')}


def test_aj_actual_not_stated_or_reviewed_or_ocr():
    s=collect(fixtures(),Spec());g=aj_groups(s)
    assert g=={('합성 우리업체 A','AJ 1100형','출고'):Decimal('12')}
    assert s['aj'][1]['actual']=='8' and s['aj'][2]['ocr']=='1O'


def test_actual_day_unknown_remains_separate():
    s=collect(fixtures(),replace(Spec(),aj_basis='실제 이동일'))
    assert len(s['aj'])==2 and len(s['aj_undated'])==2
    assert {r['id'] for r in s['aj']} .isdisjoint({r['id'] for r in s['aj_undated']})


def test_selected_date_meanings_not_interchangeable():
    s=Spec(start='2026-11-16',end='2026-11-16')
    assert len(collect(fixtures(),s)['freight'])==4
    assert not collect(fixtures(),replace(s,freight_basis='상차 예정일'))['freight']


def test_snapshot_is_detached_and_html_escaped():
    source=fixtures();source['sales'][0]['customer']='<script>alert(1)</script>'
    s=collect(source,Spec());source['sales'][0]['final']='999'
    html=document(s,['sales'])
    assert s['sales'][0]['final']=='2000000'
    assert '<script>' not in html and '&lt;script&gt;' in html
    assert '검수 사본' in html and '취소' in html


def test_empty_and_bad_date():
    s=collect(fixtures(),Spec(start='2026-12-01',end='2026-12-31'))
    assert not s['sales'] and '조회된 내용이 없습니다.' in document(s,['sales'])
    with pytest.raises(ValueError):collect(fixtures(),Spec(start='2026-12-01'))


def test_pending_requires_explicit_query(page,qapp):
    from PySide6.QtCore import QDate
    old=page.snapshot;page.start.setDate(QDate(2026,11,16));qapp.processEvents()
    assert not page.print_scope.isEnabled() and page.snapshot is old
    assert '조회 조건 변경' in page.notice.text()
    page.query.click();assert page.print_scope.isEnabled() and page.snapshot is not old


def test_invalid_query_preserves_snapshot(page):
    from PySide6.QtCore import QDate
    old=page.snapshot;page.start.setDate(QDate(2026,12,10));page.query.click()
    assert page.snapshot is old and not page.print_scope.isEnabled()
    assert '시작일' in page.notice.text()


def test_navigation_and_selection_do_not_change_sources(page):
    old=deepcopy(page.source);s=page.snapshot
    page.sales_table.selectRow(1);assert '수기 최종금액 보존' in page.evidence.text()
    page.operations_tab.click();page.sales_tab.click()
    assert page.snapshot is s and page.source==old


def test_full_result_preview_beyond_100(qapp):
    from preview import Workspace
    data=fixtures();base=data['sales'][0];data['sales']=[dict(base,id=f'big-{i}') for i in range(121)]
    page=Workspace(data);assert page.sales_table.rowCount()==100 and page.next.isEnabled()
    page.next.click();assert page.sales_table.rowCount()==21 and page.previous.isEnabled()
    html=document(page.snapshot,['sales']);assert html.count('합성 종이컵')==121
    assert sales_groups(page.snapshot)[('합성 우리업체 A','included')]==Decimal('242000000')
    page.close();page.deleteLater();qapp.processEvents()


def test_scope_targets_and_actual_print_disabled(page):
    from preview import PrintScope,Preview
    d=PrintScope(page.snapshot,'operations',page)
    for t in d.targets.values():t.setChecked(False)
    assert not d.go.isEnabled()
    d.targets['aj'].setChecked(True);assert d.go.isEnabled()
    p=Preview(page.snapshot,['aj'],page)
    assert not p.print.isEnabled() and not p.body.openExternalLinks()
    assert p.snapshot is page.snapshot and p.sections==('aj',)
    p.close();d.close()


def test_wide_layout_and_main_actions(page,qapp):
    from PySide6.QtCore import QRect,QPoint
    page.operations_tab.click();qapp.processEvents()
    assert page.size().width()==1920 and page.size().height()==1080
    for w in (page.query,page.print_scope,page.freight_table,page.aj_table):
        assert page.rect().contains(QRect(w.mapTo(page,QPoint()),w.size()))
    assert abs(page.freight_table.mapTo(page,QPoint()).y()-page.aj_table.mapTo(page,QPoint()).y())<=8
    assert page.query.minimumHeight()>=48
