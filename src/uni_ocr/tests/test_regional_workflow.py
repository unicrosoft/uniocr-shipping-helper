from qa_company import synthetic_company,selected_review
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import json,subprocess,sys
from pathlib import Path
import pytest
from PySide6.QtCore import QSettings,QDate,QTime,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from dispatch_rules import defaults,encode
from dispatch_rule_settings import RuleSettings
from regional_dispatch import Policy
from regional_calendar import ordered,date_holds
from shipping_store import Shipment,ShippingStore,Item,ShippingError
from shipping_sort_settings import SortSettings
from dispatch_request import recommended_origin,request_text
from hotkey_settings import HotkeySettings,SettingsError
from test_app import qapp
from editor_verification import settle

D='2026-11-10';NOW=datetime(2026,11,10,8,30)


@pytest.fixture
def store(tmp_path):
    value=ShippingStore(tmp_path/'synthetic.sqlite3')
    yield value
    value.close()


def shipment(store,**values):
    fields=dict(customer='합성 업체',loading_place=defaults().daeso,unloading_place='경기도 수원시 합성로 1')
    fields.update(values);return store.save(synthetic_company(Shipment(**fields)))


def rows(store,day=D,rules=None):return store.list(on_date=day,dispatch_policy=Policy(rules or defaults(),NOW))


def test_targeted_rule_settings_survive_fresh_process_and_keep_existing_preferences(tmp_path):
    path=tmp_path/'settings.ini';hotkey=HotkeySettings(path);hotkey.save('Ctrl+F2')
    backend=hotkey.backend();backend.setValue('unrelated/keep','preserved');backend.sync()
    SortSettings(path).save('registered')
    custom=replace(defaults(),lead=90,daeso='충북 음성군 대소읍 합성로 3')
    RuleSettings(path).save(custom)
    code='from dispatch_rule_settings import RuleSettings;import sys;v,w=RuleSettings(sys.argv[1]).load();assert not w and v.lead==90 and v.daeso.endswith(" 3")'
    result=subprocess.run([sys.executable,'-c',code,str(path)],cwd=Path(__file__).parents[1],capture_output=True)
    assert result.returncode==0,result.stderr
    assert RuleSettings(path).load()==(custom,'') and hotkey.load()==('Ctrl+F2','')
    assert SortSettings(path).load()==('registered','') and backend.value('unrelated/keep')=='preserved'


@pytest.mark.parametrize('raw',['bad','{}',json.dumps({**encode(defaults()),'version':2})])
def test_corrupt_settings_hold_exact_calculation_without_rewrite(tmp_path,raw,store):
    settings=RuleSettings(tmp_path/'rules.ini');backend=settings.storage.backend();backend.setValue(settings.KEY,raw);backend.sync()
    before=settings.storage.path.read_bytes();rules,warning=settings.load()
    shipment(store,loading_date=D,loading_time='16:00',request_date=D)
    row=store.list(on_date=D,dispatch_policy=Policy(rules,NOW,warning))[0]
    assert rules is None and warning and not row['dispatch_clock']
    assert settings.storage.path.read_bytes()==before


@pytest.mark.parametrize('present',[False,True])
def test_rule_save_failure_rolls_back_only_target_key(tmp_path,monkeypatch,present):
    settings=RuleSettings(tmp_path/'unused.ini')
    class Backend:
        def __init__(self):self.values={'capture/shortcut':'Ctrl+F2',**({settings.KEY:'old'} if present else {})};self.failed=False
        def sync(self):pass
        def status(self):return QSettings.Status.AccessError if self.failed else QSettings.Status.NoError
        def contains(self,key):return key in self.values
        def value(self,key):return self.values.get(key)
        def setValue(self,key,value):self.values[key]=value;self.failed=True
        def remove(self,key):self.values.pop(key,None)
    backend=Backend();before=dict(backend.values);monkeypatch.setattr(settings.storage,'backend',lambda:backend)
    with pytest.raises(SettingsError):settings.save(defaults())
    assert backend.values==before


def test_computed_day_is_in_calendar_without_writing_any_schedule_or_history(store):
    r=shipment(store,unloading_date='2026-11-11',arrival_request='09:00까지')
    before='\n'.join(store.connection.iterdump());row=rows(store)[0]
    assert row['id']==r.id and row['dispatch_day']==D and row['dispatch_clock']=='17:59'
    assert row['date_reasons']==('dispatch','morning_dispatch')
    assert len(rows(store))==1 and store.get(r.id)==r and not store.dispatch_history(r.id)
    assert '\n'.join(store.connection.iterdump())==before


def test_rule_changes_task_changes_and_schedule_changes_recalculate(store):
    r=shipment(store,loading_date=D,loading_time='16:00')
    assert rows(store)[0]['dispatch_clock']=='11:00'
    assert rows(store,rules=replace(defaults(),safety_request=630))[0]['dispatch_clock']=='10:30'
    r.loading_time='11:00';r=store.save(synthetic_company(r))
    assert rows(store)[0]['dispatch_clock']=='09:00'
    next(t for t in r.tasks if t.title=='배차 접수').state='done';r=store.save(synthetic_company(r))
    row=rows(store)[0];assert not row['dispatch_clock'] and row['regional_result']['status']=='received'
    assert store.get(r.id).loading_time=='11:00'


def test_manual_day_wins_and_recommendation_is_separately_available(store):
    r=shipment(store,loading_date='2026-11-12',loading_time='16:00')
    store.save_dispatch_plan(r.id,D,'14:00',shipment_version=r.version)
    row=rows(store)[0]
    assert row['dispatch_day']==D and row['dispatch_clock']=='14:00' and row['regional_result']['day']=='2026-11-12'
    assert rows(store,'2026-11-11')==[]


def test_new_time_groups_visit_arrival_preparation_received_closed_and_registration_ties(store):
    closed=shipment(store,status='completed',shipment_type='visit',visit_date=D,visit_start='06:00')
    received=shipment(store,request_date=D);next(t for t in received.tasks if t.title=='배차 접수').state='done';store.save(synthetic_company(received))
    later=shipment(store,request_date=D,loading_date='2026-11-13',loading_time='16:00')
    prep11=shipment(store,loading_date=D,loading_time='16:00',urgent=True)
    prep09=shipment(store,loading_date=D,loading_time='11:00')
    arrived=shipment(store,unloading_date=D,arrival_request='11:00')
    visit=shipment(store,shipment_type='visit',visit_date=D,visit_start='10:00')
    result=ordered(rows(store),D,'priority',NOW)
    assert [r['id'] for r in result]==[visit.id,prep09.id,prep11.id,later.id,received.id,arrived.id,closed.id]


def test_unresolved_year_provenance_holds_but_manual_correction_releases(store):
    from dataclasses import replace
    from request_classification import classify
    from test_request_document import packet
    from request_storage import RegistrationEvidence
    source=packet(['거래처: 합성 업체','상차일: 1/2'])
    source=replace(source,engine={**source.engine,'year_reference_date':'2026-12-30'})
    draft=classify(source)
    saved=store.register_request(synthetic_company(draft.record),RegistrationEvidence(source,draft.evidence()),automatic=True)
    result=store.list(dispatch_policy=Policy(defaults(),NOW))[0]
    assert result['dispatch_date_holds']==('loading_date',) and not result['dispatch_clock']
    original=store.request_evidence(saved.id)
    saved.loading_date=D;saved.loading_time='16:00';saved.loading_place=defaults().daeso
    saved.unloading_place='경기도 수원시 합성로 1';store.save(synthetic_company(saved))
    result=rows(store)[0]
    assert not result['dispatch_date_holds'] and result['dispatch_clock']=='11:00'
    assert store.request_evidence(saved.id)==original


def test_address_choices_and_request_text_preserve_original_data(store):
    r=shipment(store,loading_place='',items=[Item('상조용품','2','박스')],special='수작업 하차\n원문 보존')
    assert recommended_origin(r.items,defaults())==defaults().sinnaero
    assert not recommended_origin(r.items,defaults(),'원문 상차지')
    assert not recommended_origin([Item('종이컵')],defaults())
    with pytest.raises(ShippingError,match='상차지'):request_text(r)
    r.loading_place=defaults().sinnaero;before=deepcopy(r);text=request_text(r)
    assert '상차지: '+defaults().sinnaero in text and r.special in text and '2 박스' in text and r==before
    assert store.get(r.id).loading_place==''


def test_region_queries_are_batched_and_readonly_with_many_shipments(store):
    for i in range(20):shipment(store,loading_date=D,loading_time='16:00')
    queries=[];before='\n'.join(store.connection.iterdump())
    store.connection.set_trace_callback(queries.append)
    assert len(rows(store))==20
    store.connection.set_trace_callback(None)
    assert len(queries)<20 and not any(q.lower().startswith(('insert','update','delete')) for q in queries)
    assert '\n'.join(store.connection.iterdump())==before


def test_rule_editor_cancel_validation_save_and_origin_selection(qapp,tmp_path,store,monkeypatch):
    from dispatch_rules_ui import RuleEditor
    from shipping_ui import ShipmentEditor
    settings=RuleSettings(tmp_path/'settings.ini');dialog=RuleEditor(settings,defaults());dialog.show();settle(qapp)
    dialog.lead.setValue(90)
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Cancel)
    dialog.reject();assert dialog.isVisible() and not settings.storage.path.exists()
    dialog.lunch_end.setTime(QTime(11,0));dialog.save();assert dialog.isVisible() and dialog.error.text()
    dialog.lunch_end.setTime(QTime(13,0));dialog.save();assert dialog.saved and settings.load()[0].lead==90
    record=shipment(store,loading_place='',items=[Item('상조용품','1','박스')])
    editor=selected_review(ShipmentEditor(store,record));editor.show();settle(qapp)
    assert '신내로 추천' in editor.editor_layout.origin_hint.text() and not editor.inputs['loading_place'].text()
    editor.editor_layout.choose_origin(editor.inputs['loading_place'],defaults().sinnaero)
    editor.save();assert editor.saved.loading_place==defaults().sinnaero
    assert store.get(record.id).loading_place==defaults().sinnaero


def test_visible_clock_boundary_refreshes_without_writing_data(qapp,tmp_path,store):
    from shipping_ui import ShippingWorkspace
    r=shipment(store,loading_date=D,loading_time='11:00')
    now=[NOW];workspace=ShippingWorkspace(store,sort_settings=SortSettings(tmp_path/'settings.ini'),clock=lambda:now[0])
    workspace.day.setDate(QDate.fromString(D,'yyyy-MM-dd'));workspace.show();settle(qapp)
    before='\n'.join(store.connection.iterdump())
    assert workspace.rows[0]['regional_result']['status']=='today'
    now[0]=datetime(2026,11,10,9,1);workspace.refresh_dispatch_clock()
    assert workspace.rows[0]['regional_result']['status']=='due' and '\n'.join(store.connection.iterdump())==before
    workspace.close();workspace.deleteLater();settle(qapp)
