"""The summary may group evidence, but must never hide failures or missing coverage."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('feature_report',ROOT/'scripts/feature_report.py')
reporter=importlib.util.module_from_spec(spec);spec.loader.exec_module(reporter)


def catalog():
    return {'features':[{'id':'copy','title':'원문 복사','modules':['copy','copy_more'],'native_families':[],'counted':True}], 'overrides':[]}


def case(name='test_copy_word',module='test_copy',state='passed'):
    return {'id':module+'.'+name,'function':module+'.'+name.split('[',1)[0],'module':module,'state':state}


def test_parameters_modules_and_repeat_conditions_count_one_feature():
    result=reporter.group_results(catalog(),[case('test_copy_word[1]'),case('test_copy_word[2]'),case(module='test_copy_more')])
    assert result['counted_features']==result['passed_features']==1 and result['raw_scenarios']==3
    assert result['features'][0]['function_count']==2 and len(result['features'][0]['cases'])==3


@pytest.mark.parametrize('state,expected',[('failed','failed'),('error','failed'),('skipped','partial')])
def test_nonpassing_evidence_is_kept_and_cannot_be_counted_as_passed(state,expected):
    result=reporter.group_results(catalog(),[case(),case('test_copy_failure',state=state)])
    assert result['features'][0]['status']==expected and result['passed_features']==0
    assert result['features'][0]['outcomes'][state]==1 and len(result['features'][0]['cases'])==2


def test_missing_and_skipped_features_remain_unverified_in_catalog():
    definition=catalog();definition['features'].append({'id':'other','title':'다른 기능','modules':['other'],'native_families':[],'counted':True})
    result=reporter.group_results(definition,[case(state='skipped')])
    assert result['counted_features']==2 and result['unverified_features']==2 and result['passed_features']==0


def test_verification_helpers_are_preserved_but_not_product_features():
    definition=catalog();definition['features'][0]['counted']=False
    result=reporter.group_results(definition,[case()])
    assert result['counted_features']==0 and result['raw_scenarios']==1 and result['features'][0]['status']=='passed'


def test_unclassified_test_requires_review_instead_of_silent_omission():
    with pytest.raises(ValueError,match='Unclassified'):reporter.group_results(catalog(),[case(module='test_new')])


def test_duplicate_results_and_catalog_rules_are_rejected():
    with pytest.raises(ValueError,match='Duplicate test result'):reporter.group_results(catalog(),[case(),case()])
    definition=catalog();definition['overrides']=[{'test':'test_copy.test_copy_word','feature':'copy'}]*2
    with pytest.raises(ValueError,match='Duplicate or unknown'):reporter.group_results(definition,[case()])


def test_stale_override_is_not_silently_ignored():
    definition=catalog();definition['overrides']=[{'test':'test_copy.test_removed','feature':'copy'}]
    with pytest.raises(ValueError,match='absent tests'):reporter.group_results(definition,[case()])


def test_different_features_stay_separate_even_if_test_titles_are_similar():
    definition=catalog();definition['features'].append({'id':'preview','title':'부분 복사','modules':['preview'],'native_families':[],'counted':True})
    result=reporter.group_results(definition,[case(),case(module='test_preview')])
    assert result['counted_features']==2 and result['passed_features']==2


def test_junit_preserves_exact_case_outcomes_and_rejects_incorrect_totals(tmp_path):
    path=tmp_path/'result.xml'
    xml='<testsuites><testsuite tests="2" failures="1" errors="0" skipped="0"><testcase classname="tests.test_copy" name="test_copy_word[1]"/><testcase classname="tests.test_copy" name="test_copy_word[2]"><failure/></testcase></testsuite></testsuites>'
    path.write_text(xml,encoding='utf-8');cases=reporter.read_cases(path)
    assert [c['state'] for c in cases]==['passed','failed']
    path.write_text(xml.replace('tests="2"','tests="3"'),encoding='utf-8')
    with pytest.raises(ValueError,match='totals disagree'):reporter.read_cases(path)


def test_current_catalog_covers_source_functions_without_loading_the_application():
    import ast
    definition=reporter.read_json(ROOT/'docs/test-feature-catalog.json')
    cases=[]
    for path in (ROOT/'src/uni_ocr/tests').glob('test_*.py'):
        tree=ast.parse(path.read_text(encoding='utf-8-sig'))
        cases.extend(case(node.name,module=path.stem) for node in tree.body
                     if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_'))
    result=reporter.group_results(definition,cases)
    assert result['counted_features']==46
    assert any(f['id']=='list_sort' and f['scenario_count']>0 for f in result['features'])
    assert result['raw_scenarios']==sum(f['scenario_count'] for f in result['features'])==len(cases)
    assert all(f['scenario_count']>0 for f in result['features'])


def release_fixture(tmp_path,*,native_passed=True,legacy_passed=True):
    import json
    directory=tmp_path/'verification/native';directory.mkdir(parents=True)
    summary={'Passed':native_passed,'SHA256':'abc','Scales':[{'Factor':1,'Checks':1}]}
    (directory/'summary.json').write_text(json.dumps(summary),encoding='utf-8')
    evidence={'version':'synthetic','exe_sha256':'abc','tests':{'tests':1,'errors':0,'failures':0,'skipped':0},
        'native':{'copy-family':{'path':'verification/native/summary.json','summary':summary}},
        'legacy_ocr':{'passed':legacy_passed,'checks':2},'verified_313_migration':{'checks':[]},'unverified':[]}
    path=tmp_path/'evidence.json';path.write_text(json.dumps(evidence),encoding='utf-8')
    definition=catalog();definition['features'][0]['native_families']=['copy-family'];definition['legacy_feature_ids']=['copy']
    return definition,path


@pytest.mark.parametrize('native,legacy',[(False,True),(True,False)])
def test_failed_integrated_evidence_cannot_be_hidden_by_passed_unit_tests(tmp_path,native,legacy):
    definition,path=release_fixture(tmp_path,native_passed=native,legacy_passed=legacy)
    cases=[case()];result=reporter.group_results(definition,cases)
    reporter.attach_release(tmp_path,path,cases,result,definition)
    assert result['features'][0]['status']=='failed'
    assert result['passed_features']==0 and result['failed_features']==1


def test_changed_native_report_is_rejected_before_publication(tmp_path):
    import json
    definition,path=release_fixture(tmp_path)
    changed=tmp_path/'verification/native/summary.json'
    data=json.loads(changed.read_text());data['SHA256']='other';changed.write_text(json.dumps(data),encoding='utf-8')
    cases=[case()]
    with pytest.raises(ValueError,match='another EXE'):
        reporter.attach_release(tmp_path,path,cases,reporter.group_results(definition,cases),definition)


def test_real_sample_limit_is_not_hidden_by_passing_synthetic_and_native_checks(tmp_path):
    import json
    definition,path=release_fixture(tmp_path);data=json.loads(path.read_text())
    data['feature_limitations']={'copy':'Actual sample accuracy target not met; manual review required.'}
    path.write_text(json.dumps(data),encoding='utf-8')
    cases=[case()];result=reporter.group_results(definition,cases)
    reporter.attach_release(tmp_path,path,cases,result,definition)
    assert result['features'][0]['status']=='partial' and result['unverified_features']==1 and result['passed_features']==0
    assert data['feature_limitations']['copy'] in reporter.markdown(result,Path('synthetic.xml'))

def test_release_without_a_new_migration_audit_does_not_invent_one(tmp_path):
    import json
    definition,path=release_fixture(tmp_path)
    evidence=json.loads(path.read_text());evidence.pop('verified_313_migration')
    path.write_text(json.dumps(evidence),encoding='utf-8')
    cases=[case()];result=reporter.group_results(definition,cases)
    reporter.attach_release(tmp_path,path,cases,result,definition)
    assert result['release']['migration'] is None
    assert not any(line.startswith('- DB 전환 ') for line in reporter.markdown(result,Path('synthetic.xml')).splitlines())

def test_cli_dotted_version_stem_keeps_full_filename_and_refuses_overwrite(tmp_path):
    import json,subprocess,sys
    xml=tmp_path/'result.xml';xml.write_text('<testsuites><testsuite tests="1" errors="0" failures="0" skipped="0"><testcase classname="tests.test_copy" name="test_copy_word"/></testsuite></testsuites>',encoding='utf-8')
    config=tmp_path/'catalog.json';config.write_text(json.dumps(catalog()),encoding='utf-8')
    stem=tmp_path/'features-3.15'
    command=[sys.executable,str(ROOT/'scripts/feature_report.py'),'--junit',str(xml),'--catalog',str(config),'--output',str(stem)]
    first=subprocess.run(command,capture_output=True,timeout=15)
    assert first.returncode==0,first.stderr.decode(errors='replace')
    out=tmp_path/'features-3.15.json';md=tmp_path/'features-3.15.md'
    assert out.is_file() and md.is_file() and not (tmp_path/'features-3.json').exists()
    before=out.read_bytes();second=subprocess.run(command,capture_output=True,timeout=15)
    assert second.returncode!=0 and out.read_bytes()==before
