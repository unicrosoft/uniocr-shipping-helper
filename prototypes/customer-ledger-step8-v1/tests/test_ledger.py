from copy import deepcopy
from dataclasses import replace
import pytest
from model import Spec,fixtures,collect,document,totals,exact


def first():return collect(fixtures(),Spec())['groups'][0]


def test_ids_separate_company_tax_and_preserve_manual_values():
    source=fixtures();before=deepcopy(source);s=collect(source,Spec());g=s['groups'][0]
    assert len(s['groups'])==4 and (g['count'],g['lines'])==(2,3)
    assert g['totals']==dict(included='2000',excluded='1050000')
    assert len(g['excluded'])==2 and len(g['unknown'])==1
    assert source==before


def test_selected_preview_never_contains_other_customer_or_company():
    s=collect(fixtures(),Spec());html=document(s,s['groups'][0])
    assert '1,050,000원' in html and '2,000원' in html
    assert '500,000원' not in html and '70,000원' not in html and '000-00-00002' not in html
    assert '999,999원' not in html and '123,456원' not in html
    assert '선택 거래처 1곳' in html


def test_missing_date_not_forced_into_period_and_zero_not_unknown():
    s=collect(fixtures(),Spec('2025-01-01','2025-12-31'));assert len(s['groups'])==1
    assert not s['groups'][0]['rows'] and len(s['groups'][0]['unknown'])==1
    zero=collect(fixtures(),Spec())['groups'][3]
    assert zero['totals']==dict(unknown='0') and '0원' in totals(zero) and zero['business']==''


@pytest.mark.parametrize('start,end',[('','2026-11-30'),('2026-11-30','2026-11-01'),('2026-02-30','2026-11-30')])
def test_invalid_period_rejected(start,end):
    with pytest.raises(ValueError):collect(fixtures(),Spec(start,end))


def test_company_and_search_are_explicit():
    s=collect(fixtures(),Spec(company='B'));assert len(s['groups'])==1 and s['groups'][0]['company']=='합성 우리 업체 B'
    s=collect(fixtures(),Spec(query='000-00-00002'));assert len(s['groups'])==1 and s['groups'][0]['key']==('A','c2')
    assert not collect(fixtures(),Spec(query='조회없음'))['groups']


def test_whole_selected_121_lines_and_exact_amount():
    base=fixtures()[0];source=[dict(base,id=f'synthetic-{i}',final='1') for i in range(121)]
    s=collect(source,Spec());g=s['groups'][0]
    assert (g['count'],g['lines'])==(121,121) and g['totals']['excluded']=='121'
    assert document(s,g).count('합성 종이컵')==121
    assert exact(['999999999999999999999999999999.25','.75'])=='1000000000000000000000000000000.00'


def test_html_literal_and_no_accounting_balance():
    rows=fixtures();rows[0]['note']='<img src="https://invalid.test/x">';s=collect(rows,Spec());body=document(s,s['groups'][0])
    assert '<img' not in body and '&lt;img' in body and '잔액' in body and '계산하지 않습니다' in body


def test_guard_blocks_storage_network_and_product():
    from preview import guard
    import importlib
    for event in ('sqlite3.connect','socket.connect','winreg.SetValue'):
        with pytest.raises(PermissionError):guard(event,())
    with pytest.raises(AssertionError):importlib.import_module('monthly_closing_data')


def test_reference_geometry_and_readonly_fields(page,qapp):
    from PySide6.QtWidgets import QAbstractItemView
    assert (page.width(),page.height())==(1920,1080)
    assert page.records.rowCount()==3 and page.groups.rowCount()==4
    assert page.records.editTriggers()==QAbstractItemView.EditTrigger.NoEditTriggers
    assert page.records.columnWidth(0)>=page.records.fontMetrics().horizontalAdvance('2026-11-30')+40
    for w in (page.query,page.exclusions,page.preview):assert page.rect().contains(w.mapTo(page,w.rect().bottomRight()))


def test_pending_query_preserves_snapshot_and_blocks_preview(page,qapp):
    old=page.snapshot;page.search.setText('000-00-00002')
    assert page.snapshot is old and not page.preview.isEnabled()
    page.query.click();qapp.processEvents();assert page.group()['key']==('A','c2') and page.preview.isEnabled()


def test_failure_and_empty_query_keep_valid_selection_rules(page,qapp,monkeypatch):
    import preview
    old=page.snapshot
    def fail(*_):raise ValueError('합성 조회 실패 · 기존 자료 유지')
    monkeypatch.setattr(preview,'collect',fail);page.query.click();assert page.snapshot is old and not page.preview.isEnabled()
    monkeypatch.setattr(preview,'collect',collect);page.search.setText('없는거래처');page.query.click()
    assert page.group() is None and page.records.rowCount()==0 and not page.preview.isEnabled()


def test_explicit_exclusion_and_preview_modal_flow(page,qapp):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QPushButton
    seen=[]
    def close():
        d=QApplication.activeModalWidget();assert d is page.child;seen.append(d)
        if hasattr(d,'print'):assert not d.print.isEnabled() and not d.body.openExternalLinks()
        next(b for b in d.findChildren(QPushButton) if b.text()=='닫기').click()
    original=deepcopy(page.source)
    for b in (page.exclusions,page.preview):
        QTimer.singleShot(30,close);b.click();qapp.processEvents();assert page.child is None
    assert len(seen)==2 and page.source==original
