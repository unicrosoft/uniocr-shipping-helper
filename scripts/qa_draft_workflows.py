from pathlib import Path
import datetime,json,os,subprocess,sys
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'scripts'))
from qa_native_lock import exclusive_native_run
prefix='storage-guide-step9-' if any(v.startswith('step9-') for v in sys.argv[1:]) else 'save-completion-step8-' if any(v.startswith('step8-') for v in sys.argv[1:]) else 'input-protection-step7-' if any(v.startswith('step7-') for v in sys.argv[1:]) else 'link-draft-step6-' if any(v.startswith('step6-') for v in sys.argv[1:]) else 'draft-list-step5-' if any(v.startswith('step5-') for v in sys.argv[1:]) else 'missing-step4-' if any(v.startswith('step4-') for v in sys.argv[1:]) else 'auto-save-step3-' if any(v.startswith('step3-') for v in sys.argv[1:]) else 'drafts-step2-'
work=root/'.local'/(prefix+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'));work.mkdir()
plans=[
 ('step9-ui','offscreen','1',['src/uni_ocr/tests/test_storage_guide_step9.py']),
 ('step9-native100','windows','1',['src/uni_ocr/tests/test_storage_guide_step9.py']),
 ('step9-native200','windows','2',['src/uni_ocr/tests/test_storage_guide_step9.py']),
 ('step9-runtime','offscreen','1',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_storage_guide.py','modules/runtime/tests/test_draft_overview.py','modules/runtime/tests/test_settings_backup_design.py']),
 ('step9-runtime100','windows','1',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_storage_guide.py','modules/runtime/tests/test_draft_overview.py']),
 ('step9-runtime200','windows','2',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_storage_guide.py','modules/runtime/tests/test_draft_overview.py']),
 ('step8-common','offscreen','1',['-c','libraries/uni-ui/pyproject.toml','libraries/uni-ui/tests/test_action_boundary.py','libraries/uni-ui/tests/test_save_action.py','libraries/uni-ui/tests/test_missing_notice.py']),
 ('step8-ui','offscreen','1',['src/uni_ocr/tests/test_save_completion_step8.py']),
 ('step8-native100','windows','1',['src/uni_ocr/tests/test_save_completion_step8.py']),
 ('step8-native200','windows','2',['src/uni_ocr/tests/test_save_completion_step8.py']),
 ('step8-reuse-boundaries','offscreen','1',['src/uni_ocr/tests/test_sales_ui.py','src/uni_ocr/tests/test_proof_queue.py::test_confirm_complete_next_are_independent_and_originals_preserved','src/uni_ocr/tests/test_proof_queue.py::test_completion_uses_real_bound_name_and_never_guesses','src/uni_ocr/tests/test_jl_review_ui.py','src/uni_ocr/tests/test_jl_ui.py::test_failed_clipboard_keeps_task_and_draft_unchanged','src/uni_ocr/tests/test_jl_ui.py::test_copy_failure_to_commit_has_no_false_complete','src/uni_ocr/tests/test_jl_dispatch.py::test_copy_transaction_failure_does_not_partially_complete_task']),
 ('step7-ui','offscreen','1',['src/uni_ocr/tests/test_input_protection_step7.py']),
 ('step7-native100','windows','1',['src/uni_ocr/tests/test_input_protection_step7.py']),
 ('step7-native200','windows','2',['src/uni_ocr/tests/test_input_protection_step7.py']),
 ('step7-shipping-regression','offscreen','1',['src/uni_ocr/tests/test_shipping_ui.py','src/uni_ocr/tests/test_request_review.py','src/uni_ocr/tests/test_pallet_ui.py','src/uni_ocr/tests/test_kpp_movement_ui.py','src/uni_ocr/tests/test_reference_ui.py','src/uni_ocr/tests/test_link_draft_ui.py']),
 ('step7-journal','offscreen','1',['-c','modules/journal/pytest.ini','modules/journal/tests/test_page.py','modules/journal/tests/test_messages.py','modules/journal/tests/test_common_design.py','modules/journal/tests/test_review_layout.py']),
 ('step7-calendar','offscreen','1',['-c','modules/calendar/pytest.ini','modules/calendar/tests/test_page.py']),
 ('step7-other-inputs','offscreen','1',['src/uni_ocr/tests/test_jl_ui.py::test_unsaved_close_can_be_cancelled_without_losing_input','src/uni_ocr/tests/test_jl_review_ui.py::test_unsaved_manual_inputs_survive_switching_and_guard_close','src/uni_ocr/tests/test_proof_ui.py::test_unsaved_pallet_choice_close_can_be_cancelled','src/uni_ocr/tests/test_proof_queue.py::test_file_selection_reload_and_exit_protect_unsaved_note','src/uni_ocr/tests/test_proof_queue.py::test_save_failure_and_external_change_do_not_erase_draft_or_confirm','src/uni_ocr/tests/test_proof_queue.py::test_owned_ocr_must_stop_before_navigation_or_close','src/uni_ocr/tests/test_proof_queue.py::test_single_file_wrapper_preserves_existing_review_and_unsaved_guard']),
 ('step6-storage','offscreen','1',['-c','libraries/uni-data/pyproject.toml','libraries/uni-data/tests/test_link_drafts.py','libraries/uni-data/tests/test_drafts.py']),
 ('step6-ui','offscreen','1',['src/uni_ocr/tests/test_link_draft_ui.py','src/uni_ocr/tests/test_draft_manager.py','src/uni_ocr/tests/test_required_entry_forms.py']),
 ('step6-native100','windows','1',['src/uni_ocr/tests/test_link_draft_ui.py']),
 ('step6-native200','windows','2',['src/uni_ocr/tests/test_link_draft_ui.py']),
 ('step6-backup','offscreen','1',['-c','modules/common-backup/pytest.ini','modules/common-backup/tests/test_link_drafts_backup.py','modules/common-backup/tests/test_draft_backups.py']),
 ('step6-backup-observed','offscreen','1',['-c','modules/common-backup/pytest.ini','modules/common-backup/tests/test_link_drafts_backup.py','modules/common-backup/tests/test_draft_backups.py','--trace-file-denials']),
 ('step5-storage','offscreen','1',['-c','libraries/uni-data/pyproject.toml','libraries/uni-data/tests/test_drafts.py']),
 ('step5-ui','offscreen','1',['src/uni_ocr/tests/test_draft_manager.py','src/uni_ocr/tests/test_work_drafts.py','src/uni_ocr/tests/test_auto_draft_routing.py','src/uni_ocr/tests/test_missing_fields_ui.py']),
 ('step5-runtime','offscreen','1',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_draft_overview.py']),
 ('step5-runtime100','windows','1',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_draft_overview.py']),
 ('step5-runtime200','windows','2',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_draft_overview.py']),
 ('step5-native100','windows','1',['src/uni_ocr/tests/test_draft_manager.py']),
 ('step5-native200','windows','2',['src/uni_ocr/tests/test_draft_manager.py']),
 ('step4-common','offscreen','1',['-c','libraries/uni-ui/pyproject.toml','libraries/uni-ui/tests/test_missing_notice.py','libraries/uni-ui/tests/test_save_action.py','libraries/uni-ui/tests/test_required_forms.py']),
 ('step4-ui','offscreen','1',['src/uni_ocr/tests/test_missing_fields_ui.py','src/uni_ocr/tests/test_auto_draft_routing.py','src/uni_ocr/tests/test_work_drafts.py','src/uni_ocr/tests/test_required_entry_forms.py','src/uni_ocr/tests/test_customer_required_ui.py']),
 ('step4-startup','offscreen','1',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_startup_module.py','modules/runtime/tests/test_startup_target.py']),
 ('step4-startup100','windows','1',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_startup_module.py','modules/runtime/tests/test_startup_target.py']),
 ('step4-startup200','windows','2',['-c','modules/runtime/pytest.ini','modules/runtime/tests/test_startup_module.py','modules/runtime/tests/test_startup_target.py']),
 ('step4-startup-legacy','windows','1',['src/uni_ocr/tests/test_startup.py']),
 ('step4-native100','windows','1',['src/uni_ocr/tests/test_missing_fields_ui.py','src/uni_ocr/tests/test_auto_draft_routing.py']),
 ('step4-native200','windows','2',['src/uni_ocr/tests/test_missing_fields_ui.py','src/uni_ocr/tests/test_auto_draft_routing.py']),
 ('step4-journal-layout200','windows','2',['-c','modules/journal/pytest.ini','modules/journal/tests/test_common_design.py::test_common_layout_fixed_actions_independent_scroll_and_full_source']),
 ('step4-reuse200','windows','2',['src/uni_ocr/tests/test_required_entry_forms.py::test_required_forms_visible_controls_and_fixed_save']),
 ('step3-common','offscreen','1',['-c','libraries/uni-ui/pyproject.toml','libraries/uni-ui/tests/test_save_action.py','libraries/uni-ui/tests/test_required_forms.py']),
 ('step3-ui','offscreen','1',['src/uni_ocr/tests/test_auto_draft_routing.py','src/uni_ocr/tests/test_work_drafts.py']),
 ('step3-reuse','offscreen','1',['src/uni_ocr/tests/test_required_entry_forms.py','src/uni_ocr/tests/test_customer_required_ui.py']),
 ('step3-editor','offscreen','1',['src/uni_ocr/tests/test_shipping_ui.py::test_grouped_editor_workflow','src/uni_ocr/tests/test_shipping_ui.py::test_editor_save_failure_stays_open_without_modifying_previous_data','src/uni_ocr/tests/test_shipping_ui.py::test_dirty_editor_cancel_can_resume_or_discard_and_never_autosaves','src/uni_ocr/tests/test_shipping_ui.py::test_excluded_checklist_can_be_restored_in_editor']),
 ('step3-native100','windows','1',['src/uni_ocr/tests/test_auto_draft_routing.py']),
 ('step3-native200','windows','2',['src/uni_ocr/tests/test_auto_draft_routing.py']),
 ('storage','offscreen','1',['-c','libraries/uni-data/pyproject.toml','libraries/uni-data/tests/test_drafts.py']),
 ('draft-ui','offscreen','1',['src/uni_ocr/tests/test_work_drafts.py']),
 ('backup','offscreen','1',['-c','modules/common-backup/pytest.ini','modules/common-backup/tests']),
 ('backup-followup','offscreen','1',['-c','modules/common-backup/pytest.ini','modules/common-backup/tests/test_draft_backups.py']),
 ('standalone-backup','offscreen','1',['-c','modules/backups/pytest.ini','modules/backups/tests']),
 ('journal','offscreen','1',['-c','modules/journal/pytest.ini','modules/journal/tests']),
 ('calendar','offscreen','1',['-c','modules/calendar/pytest.ini','modules/calendar/tests']),
 ('shipping-kpp','offscreen','1',['src/uni_ocr/tests/test_kpp_movement_ui.py','src/uni_ocr/tests/test_shipment_calculation_ui.py','src/uni_ocr/tests/test_required_markers_policy.py','src/uni_ocr/tests/test_request_review.py']),
 ('backup-design','offscreen','1',['modules/runtime/tests/test_settings_backup_design.py']),
 ('native100','windows','1',['src/uni_ocr/tests/test_work_drafts.py']),
 ('native200','windows','2',['src/uni_ocr/tests/test_work_drafts.py']),
]
boundary_targets=next(p[3] for p in plans if p[0]=='step8-reuse-boundaries')
for name,filenames in [('step8-sales',('test_sales_ui.py',)),('step8-proof',('test_proof_queue.py',)),('step8-jl',('test_jl_review_ui.py','test_jl_ui.py')),('step8-jl-storage',('test_jl_dispatch.py',))]:
    plans.append((name,'offscreen','1',[target for target in boundary_targets if Path(target.split('::')[0]).name in filenames]))
jl_targets=next(p[3] for p in plans if p[0]=='step8-jl')
plans.extend([('step8-jl-native100','windows','1',jl_targets),('step8-jl-native200','windows','2',jl_targets)])
plans.append(('step8-reuse-native100','windows','1',boundary_targets))
if len(sys.argv)>1:plans=[p for p in plans if p[0] in sys.argv[1:]]
results=[]
with exclusive_native_run():
 for name,platform,scale,targets in plans:
    folder=work/name;folder.mkdir();env=dict(os.environ,QT_QPA_PLATFORM=platform,QT_SCALE_FACTOR=scale,PYTHONUTF8='1',PYTHONFAULTHANDLER='1')
    for key,sub in [('LOCALAPPDATA','local'),('APPDATA','roaming'),('TEMP','temp'),('TMP','temp')]:
        p=folder/sub;p.mkdir(exist_ok=True);env[key]=str(p)
    print('START '+name,flush=True)
    with (folder/'console.log').open('w',encoding='utf-8') as log:
        p=subprocess.run([sys.executable,'-m','pytest',*targets,'-q','--basetemp='+str(folder/'pytest'),'--junitxml='+str(folder/'tests.xml')],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900)
    row=dict(name=name,platform=platform,scale=scale,exit_code=p.returncode,folder=str(folder.relative_to(root)));results.append(row)
    (work/'runs.json').write_text(json.dumps(results,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
    if p.returncode:raise SystemExit(p.returncode)
print(str(work),flush=True)
