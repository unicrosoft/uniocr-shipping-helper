import sys
from collections import Counter
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from quality_benchmark import MODES, edit_counts, normalized, render, score, specs


@pytest.mark.parametrize('expected,actual,errors',[
    ('','',0),('abc','',3),('','abc',3),('kitten','sitting',3),('0123','O12',2),
    ('AB0O','ABO0',2),('1,234.50','123450',2),('abc','ABC',3),('한글','한글',0)])
def test_edit_distance_and_operation_accounting(expected,actual,errors):
    result=edit_counts(expected,actual)
    assert result['errors']==errors
    assert sum(result[k] for k in ['substitutions','deletions','insertions'])==errors


def test_scoring_preserves_case_punctuation_and_numeric_ambiguity():
    assert normalized(' A\n0\tO 1l,원 ' )=='A0O1l,원'
    assert score('1,234.50','123450')['errors']==2
    assert score('0O1l','O01I')['errors']>0
    assert score('한 글\nA B','한글 AB')['exact']
    assert not score('한 글\nA B','한글 AB')['copy_exact']
    assert score('가','가')['errors']==0
    assert score('','')['cer'] is None
    assert not score('','',True)['exact']


def test_corpus_is_balanced_and_not_selected_after_recognition():
    plan=specs()
    assert len(plan)==126 and len({s['id'] for s in plan})==126
    assert Counter(s['category'] for s in plan)==dict(small=24,faint=24,number=24,amount=24,code=24,blank=6)
    assert Counter(s['font'] for s in plan if s['category']!='blank')==dict(malgun=60,batang=60)
    assert Counter(s['context'] for s in plan)==dict(compact=63,large=63)
    import itertools
    schedule=list(itertools.permutations(MODES))
    assert all(Counter(order[position] for order in schedule)==dict(baseline=2,contrast=2,region=2) for position in range(3))


@pytest.mark.parametrize('category',['small','faint','number','amount','code','blank'])
def test_synthetic_render_has_valid_fixed_roi_and_is_deterministic(category):
    spec=next(s for s in specs() if s['category']==category)
    first,roi=render(spec);second,other=render(spec)
    assert roi==other and first.tobytes()==second.tobytes()
    assert 0<=roi[0]<roi[2]<=first.width and 0<=roi[1]<roi[3]<=first.height


def summary_fixture():
    from quality_report import summarize
    cases={s['id']:s for s in specs()}
    first=next(iter(cases))
    rows=[]
    for case_id,case in cases.items():
        expected='' if case['category']=='blank' else '001' if case_id==first else '0'
        for mode,seconds in [('baseline',.2),('contrast',.1),('region',.05)]:
            actual=expected if mode!='baseline' else '' if not expected else '0' if case_id==first else 'O'
            for repeat in range(6):
                rows.append({'case_id':case_id,'mode':mode,'repetition':repeat,'seconds':seconds,
                             'text':actual,'failed':False,'score':score(expected,actual),
                             **({'merged_score':score(expected,actual)} if mode=='region' else {})})
    return summarize,cases,rows


def test_report_uses_weighted_character_error_and_every_repetition():
    summarize,cases,rows=summary_fixture()
    result=summarize(cases,rows,6)
    assert result['text_cases']==120 and result['blank_cases']==6
    assert result['overall']['characters']==122
    assert result['overall']['modes']['baseline']['cer_percent']==pytest.approx(100*121/122)
    assert result['overall']['modes']['contrast']['cer_percent']==0
    assert result['overall']['modes']['contrast']['paired']==dict(better=120,same=0,worse=0)
    assert result['overall']['modes']['region']['median_case_ms']==50
    assert result['overall']['estimated_base_plus_region_median_ms']==250
    assert result['blank']['baseline']['false_positive_cases']==0


@pytest.mark.parametrize('change',['missing','duplicate'])
def test_report_rejects_partial_or_duplicate_measurements(change):
    summarize,cases,rows=summary_fixture()
    if change=='missing':rows.pop()
    else:rows[-1]=rows[-2]
    with pytest.raises(ValueError):summarize(cases,rows,6)
