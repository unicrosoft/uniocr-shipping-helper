from copy import deepcopy
from decimal import Decimal
import pytest
from model import Spec,fixtures,collect,exact,display,document


def test_year_boundaries_leap_and_validation():
    assert (Spec(2024).start,Spec(2024).end)==('2024-01-01','2024-12-31')
    rows=fixtures();rows.append(dict(rows[0],id='leap',day='2024-02-29'))
    assert collect(rows,Spec(2024))['groups'][0]['months'][1]['sources']==1
    for year in (0,10000,True):
        with pytest.raises(ValueError):collect(rows,Spec(year))


@pytest.mark.parametrize('kind,basis',[('sales','day'),('freight','confirmed'),('aj','sent')])
def test_twelve_months_annual_conservation(kind,basis):
    snap=collect(fixtures(),Spec(kind=kind,basis=basis))
    for g in snap['groups']:
        assert len(g['months'])==12
        assert g['amount']==exact(r['value'] for r in g['rows'] if r['valid'] and r['value'] is not None)


def test_separation_manual_values_cancel_and_same_name():
    source=fixtures();original=deepcopy(source);s=collect(source,Spec())
    assert len(s['groups'])==5
    g=next(g for g in s['groups'] if g['key']==('A','c1','excluded'))
    jan=g['months'][0];assert (jan['sources'],jan['lines'],jan['excluded'])==(2,3,1)
    assert jan['amount']=='1211000' # saved final, not 60 boxes * current price
    assert '000-00-00002' in document(s) and '000-00-00001' in document(s)
    assert source==original


def test_company_filter_and_missing_dates_never_year_inferred():
    s=collect(fixtures(),Spec(company='B'));assert len(s['groups'])==1 and s['groups'][0]['company']=='합성 우리 업체 B'
    s=collect(fixtures(),Spec(2024));assert not s['groups'] and len(s['unknown'])==1
    assert '연도 포함 여부' in document(s)


def test_freight_zero_missing_and_source_cancel_separate():
    rows=fixtures();s=collect(rows,Spec(kind='freight',basis='confirmed'))
    assert display('0','freight')=='0원' and display(None,'freight')=='자료 없음'
    g=next(g for g in s['groups'] if g['key']==('A','제이엘'));assert g['months'][0]['amount']=='180000' and g['months'][0]['excluded']==1
    g=next(g for g in s['groups'] if g['key']==('A','고쏙'));assert g['months'][2]['amount']=='200000'
    assert len(s['unknown'])==1


def test_aj_type_direction_stale_and_candidate():
    s=collect(fixtures(),Spec(kind='aj',basis='sent'));assert len(s['groups'])==3
    g=next(g for g in s['groups'] if g['key']==('A','AJ 1100형','출고'));assert g['months'][0]['amount']=='12' and g['months'][0]['excluded']==2
    actual=collect(fixtures(),Spec(kind='aj',basis='actual_day'));assert len(actual['unknown'])==1
    assert actual['unknown'][0]['state']=='검수 사본' and '영문 O' in actual['unknown'][0]['warning']
    assert '1O' not in [m['amount'] for g in actual['groups'] for m in g['months']]


def test_preview_whole_year_and_escaped_names():
    rows=fixtures();rows[0]['company_name']='<img src="https://invalid.test/x">'
    s=collect(rows,Spec());html=document(s)
    assert '<img ' not in html and '&lt;img' in html and '12월' in html
    assert '실제 인쇄/내보내기 미구현' in html
    assert 'sale-unknown-date' not in html # internal IDs are not UI labels


def test_group_with_valid_zero_is_not_empty():
    r=next(r for r in fixtures() if r['id']=='fare-zero');s=collect([r],Spec(kind='freight',basis='confirmed'))
    assert s['groups'][0]['months'][0]['amount']=='0'
    assert s['groups'][0]['months'][1]['amount'] is None


def test_display_large_exact_numbers():
    assert exact(['999999999999999999999999999999.25','0.75'])=='1000000000000000000000000000000.00'


def test_ui_reference_geometry_and_no_new_paji(page,qapp):
    assert (page.width(),page.height())==(1920,1080)
    assert set(page.tabs)=={'sales','freight','aj'}
    assert page.months.rowCount()==12
    for w in (page.query,page.detail,page.unknown,page.preview):assert page.rect().contains(w.mapTo(page,w.rect().bottomRight()))


def test_pending_disables_drilldown_and_preserves_snapshot(page,qapp):
    old=page.snapshot;page.months.selectRow(0);assert page.detail.isEnabled()
    page.year.setValue(2025);qapp.processEvents()
    assert page.snapshot is old and not page.detail.isEnabled() and not page.preview.isEnabled()
    page.reload();assert page.snapshot is not old and page.snapshot['spec'].year==2025


def test_tabs_basis_requires_explicit_query(page,qapp):
    page.tabs['aj'].click();assert page.basis.currentData()=='sent' and not page.preview.isEnabled()
    page.reload();assert page.preview.isEnabled();page.basis.setCurrentIndex(1);assert not page.preview.isEnabled()
    page.reload();assert page.snapshot['spec'].basis=='actual_day'


def test_month_selection_does_not_change_source(page,qapp):
    old=deepcopy(page.source)
    for i in range(12):page.months.selectRow(i);qapp.processEvents()
    assert page.source==old and page.detail.isEnabled()


def test_failure_preserves_display(page,monkeypatch):
    import preview
    old=page.snapshot;count=page.groups.rowCount()
    def fail(*_):raise ValueError('합성 조회 실패 · 기존 자료 유지')
    monkeypatch.setattr(preview,'collect',fail);page.reload()
    assert page.snapshot is old and page.groups.rowCount()==count and not page.preview.isEnabled()


def test_preview_is_readonly_unprinted(page,qapp):
    from preview import Preview
    d=Preview(page.snapshot,page);d.show();qapp.processEvents()
    assert not d.print.isEnabled() and not d.body.openExternalLinks() and not d.body.openLinks()
    assert '연간' in d.body.toPlainText();d.close()


def test_explicit_detail_unknown_and_preview_flow(page,qapp):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QPushButton
    seen=[]
    def close_dialog():
        d=QApplication.activeModalWidget();assert d is page.child
        seen.append(d.windowTitle())
        next(b for b in d.findChildren(QPushButton) if b.text()=='닫기').click()
    page.months.selectRow(0)
    for b in (page.detail,page.unknown,page.preview):
        assert b.isEnabled();QTimer.singleShot(40,close_dialog);b.click();qapp.processEvents()
        assert page.child is None
    assert '원기록' in seen[0] and '미확인' in seen[1] and '연간' in seen[2]


def test_zero_one_many_sources_and_full_preview():
    assert not collect([],Spec())['groups']
    rows=fixtures();base=rows[0]
    one=collect([base],Spec());assert one['groups'][0]['months'][0]['sources']==1
    many=[dict(base,id=f'synthetic-{i}',value='1') for i in range(121)]
    s=collect(many,Spec());g=s['groups'][0]
    assert g['months'][0]['sources']==121 and g['amount']=='121'
    from xml.etree import ElementTree as ET
    html=ET.fromstring('<root>'+document(s)+'</root>')
    values=[''.join(c.itertext()) for c in html.findall('.//tr')[1]]
    assert values==['1월','121','121원','0'] # inspect meaning, allowing alignment attributes


def test_design_storage_network_and_product_boundaries():
    from preview import guard
    import importlib
    for event in ('sqlite3.connect','socket.connect','winreg.SetValue'):
        with pytest.raises(PermissionError):guard(event,())
    with pytest.raises(AssertionError):importlib.import_module('monthly_closing_data')


def test_longest_basis_label_fits_input(page,qapp):
    page.switch('freight');qapp.processEvents()
    assert page.basis.width()>=page.basis.fontMetrics().horizontalAdvance('배차 확정일')+48
