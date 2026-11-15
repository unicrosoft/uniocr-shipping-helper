"""Verifier boundaries; constrained/not-run cases must never count as passes."""
import pytest
from work_calendar.layout_verification import ratio_finding, assess, summary, finding


def metrics(first=600, *, layout='wide', legal=(117, 851), total=1000):
    return dict(layout=layout, page_size=[1500 if layout=='wide' else 640, 950],
                outer_orientation='Horizontal' if layout=='wide' else 'Vertical',
                inner_orientation='Vertical' if layout=='wide' else 'Horizontal',
                split_sizes=[first,total-first], first_size_range=list(legal),
                dpr=2.0, panes_usable=True, list_readable=True,
                document_readable=True, actions_reachable=True)


@pytest.mark.parametrize('first,status', [(569,'fail'),(570,'fail'),(571,'pass'),
                                         (600,'pass'),(629,'pass'),(630,'fail'),(631,'fail')])
def test_original_strict_ratio_bounds_apply_at_dpr_two(first,status):
    assert ratio_finding(metrics(first))['status']==status


def test_legal_range_without_original_ratio_is_space_constraint_not_pass():
    result=ratio_finding(metrics(400,legal=(117,400)))
    assert result['status']=='space_constraint'
    counts=summary([{'findings':[result]}])
    assert counts['status_counts']['pass']==0 and not counts['all_applicable_passed']


def test_possible_ratio_with_wrong_actual_size_is_failure_not_constraint():
    assert ratio_finding(metrics(640,legal=(610,700)))['status']=='fail'


def test_compact_is_not_a_vertical_ratio_pass():
    result=assess(metrics(333,layout='compact',legal=(160,872)))
    ratio=next(f for f in result['findings'] if f['name']=='actual month list detail 60 40')
    assert ratio['status']=='not_applicable'
    assert not any(f['status']=='fail' for f in result['findings'])


def test_wrong_orientation_is_failure_and_ratio_is_not_run():
    value=metrics();value['inner_orientation']='Horizontal'
    result=assess(value)
    assert result['findings'][0]['status']=='fail'
    assert result['findings'][1]['status']=='not_run'


@pytest.mark.parametrize('name',['panes_usable','list_readable','document_readable','actions_reachable'])
def test_ratio_pass_cannot_hide_inaccessible_controls(name):
    value=metrics();value[name]=False
    result=assess(value)
    assert result['findings'][1]['status']=='pass'
    assert summary([result])['failures']==1


def test_missing_native_window_does_not_make_verification_complete():
    result=summary([{'findings':[finding('native wide','not_run','Screen too small.')]}])
    assert result['status_counts']['pass']==0 and not result['all_applicable_passed']


def test_measured_row_space_shortage_remains_incomplete_not_pass():
    value=metrics();value.update(list_readable=False,list_has_insufficient_space=True)
    sample=assess(value)
    row=next(f for f in sample['findings'] if f['name']=='month complete list row or empty message')
    assert row['status']=='space_constraint'
    assert not summary([sample])['all_applicable_passed']


def test_collapsed_and_inconsistent_geometry_cannot_pass():
    assert ratio_finding(metrics(0,legal=(0,1000)))['status']=='fail'
    assert ratio_finding(metrics(600,legal=(610,900)))['status']=='fail'


def test_stale_layout_label_cannot_skip_a_wide_ratio_failure():
    value=metrics(700);value['layout']='compact'
    assert ratio_finding(value)['status']=='fail'


def test_only_inapplicable_or_unknown_results_never_make_an_implicit_pass():
    assert not summary([{'findings':[finding('ratio','not_applicable','Compact.')]}])['all_applicable_passed']
    with pytest.raises(ValueError):summary([{'findings':[{'status':'unknown'}]}])
