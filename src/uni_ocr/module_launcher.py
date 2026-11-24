"""Executable composition root, shared by three thin launch entry points.

No application owns the common libraries. This root owns an explicitly selected
repository and native instance guard until all borrowed pages/workers stop.
"""
import argparse
from pathlib import Path
from dataclasses import replace
import sys

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from core import install_offline_guard
from hotkey_settings import HotkeySettings, SettingsError
from windows_startup import STARTUP_FLAG, WindowsStartup
from single_instance import SingleInstance, InstanceError
from desktop_composition import DesktopComposition

MODULE_VERSION = '0.2.49'


def run(application, *, mode, settings_store, database=None, startup=False,
        enable_tray=True, namespace='Main', startup_manager=None, observer=None,
        select_database=None, guard_factory=SingleInstance, show_errors=True,restart=None,journal_path=None,calendar_path=None):
    guard = None
    composition = None
    store = None
    connected = False
    previous_quit_mode = application.quitOnLastWindowClosed()
    safe_errors = (SettingsError, InstanceError)
    if mode not in ('ocr', 'shipping', 'menu'):
        raise ValueError('Unknown module mode')
    try:
        guard = guard_factory(namespace)
        if not guard.enter(startup=startup):
            return 0
        application.setQuitOnLastWindowClosed(True)
        if mode != 'ocr':
            from shipping_launch import (DatabaseChoice, DatabaseChoiceDialog, remembered_database,
                                          remember_database, open_repository)
            from shipping_store import ShippingError
            from uni_data.api import MigrationRequired
            from daily_backup import BackupError
            safe_errors += (ShippingError,BackupError)
            choice = DatabaseChoice(Path(database).absolute(), create=True) if database is not None else remembered_database(settings_store)
            while store is None:
                if choice is None:
                    if startup:
                        return 1  # Never create a new empty DB during unattended logon.
                    if select_database is not None:
                        choice = select_database()
                    else:
                        dialog = DatabaseChoiceDialog()
                        accepted = dialog.exec() == QDialog.DialogCode.Accepted
                        choice = dialog.choice if accepted else None
                        dialog.deleteLater()
                    if choice is None:
                        return 0
                try:
                    from daily_backup import recover_pending
                    from workspace_backup.format import targets as backup_targets
                    from workspace_backup.restore import recover_pending as recover_workspace
                    from work_journal.store import default_path as journal_default
                    from work_calendar.store import default_path as calendar_default
                    paths=backup_targets(choice.path, journal_path or journal_default(),
                                         calendar_path or calendar_default(), settings_store.path)
                    recover_workspace(paths)
                    recover_pending(choice.path,settings_store.path)
                    from shipping_launch import backup_before_upgrade
                    backup_before_upgrade(choice, paths)
                    store = open_repository(choice)
                except MigrationRequired:
                    if database is not None or not show_errors:
                        raise
                    if startup:return 1
                    answer=QMessageBox.question(None,'출고 자료 백업 후 전환',
                        '계정·잔량 없는 KPP 출납과 정정·취소 이력을 보관하려면 출고 자료를 형식13으로 전환해야 합니다. 기존 출고·기준정보·계산·AJ·KPP·판매 자료는 보존합니다.\n전환 전 전체 보관본과 이전 버전용 DB 백업을 먼저 남깁니다. 이전 EXE는 새 자료를 열 수 없으며 이전 보관본에 신규 작업은 포함되지 않습니다.\n백업 후 전환할까요?',
                        QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                    choice=replace(choice,upgrade=True) if answer==QMessageBox.StandardButton.Yes else None
                except ShippingError as exc:
                    if database is not None or not show_errors:
                        raise
                    if not startup:
                        QMessageBox.warning(None, '출고 자료 연결', str(exc))
                    if startup:
                        return 1
                    choice = None
            # Targeted preference write; no document or DB content in settings.
            if database is None:
                remember_database(settings_store, store.path)
        composition = DesktopComposition(store=store, settings_store=settings_store, mode=mode,
            startup_manager=startup_manager, enable_tray=enable_tray, journal_path=journal_path, calendar_path=calendar_path)
        composition.attach_instance(guard)
        application.aboutToQuit.connect(guard.stop_accepting)
        connected = True
        if observer is not None:
            observer(composition, guard)
        composition.start(startup=startup)
        return application.exec()
    except Exception as exc:
        if not show_errors:
            raise
        if not startup:
            message = str(exc) if isinstance(exc, safe_errors) else '프로그램을 준비하지 못했습니다. 기존 자료는 유지됩니다. 잠시 후 다시 실행해 주세요.'
            QMessageBox.warning(None, '업무 화면 열기', message)
        return 1
    finally:
        if composition is not None:
            composition.request_exit()
            while composition.ocr.thread.isRunning():
                application.processEvents()
                QThread.msleep(5)
            if composition.shipping is not None:composition.shipping.backups.shutdown()
            composition.close_journal()
            composition.close_calendar()
            composition.host.hide()
            composition.host.deleteLater()
        if connected:
            application.aboutToQuit.disconnect(guard.stop_accepting)
        if store is not None:
            store.close()
        pending=(composition.shipping.backups.pending_restore if composition is not None and composition.shipping is not None else None)
        if pending:
            from backup_restore import restore_closed
            from daily_backup import BackupError
            try:
                if composition.backups is not None:
                    from workspace_backup.restore import restore as restore_workspace
                    restore_workspace(composition.backups.paths,pending,legacy=composition.backups.pending_legacy)
                else:
                    restore_closed(store.path,settings_store,pending)
            except Exception as exc:
                message=str(exc) if isinstance(exc,(BackupError,SettingsError)) else '선택한 백업으로 복원하지 못했습니다. 정상 백업을 확인한 뒤 다시 시도해 주세요.'
                if show_errors:QMessageBox.warning(None,'백업 복원 결과',message+'\n복원 전 보관본이 만들어졌다면 자료 폴더의 ‘복원 전 보관’에서 확인할 수 있습니다. 중단된 복원은 다음 실행 시 먼저 복구합니다.')
        if guard is not None:
            guard.close()
        if pending:
            if restart is not None:restart()
            else:
                from backup_restore import restart_application
                if not restart_application(mode,settings_store.path,store.path,namespace,enable_tray,
                                           journal=journal_path,calendar=calendar_path) and show_errors:
                    QMessageBox.information(None,'복원 후 다시 열기','자료 복원 절차가 끝났습니다. 프로그램을 다시 실행해 자료를 확인해 주세요.')
        application.setQuitOnLastWindowClosed(previous_quit_mode)


def main(default_mode='menu', argv=None):
    install_offline_guard()
    parser = argparse.ArgumentParser(description='업무돌이 모듈 실행')
    parser.add_argument('--module', choices=('menu', 'ocr', 'shipping'), default=default_mode)
    parser.add_argument('--settings', type=Path)
    parser.add_argument('--database', type=Path)
    parser.add_argument('--journal-database', type=Path)
    parser.add_argument('--calendar-database', type=Path)
    parser.add_argument('--namespace', default='Main')
    parser.add_argument('--no-tray', action='store_true')
    parser.add_argument(STARTUP_FLAG, action='store_true', dest='startup')
    parser.add_argument('--verify-module', type=Path)
    parser.add_argument('--verify-startup-target', type=Path)
    parser.add_argument('--startup-phase', choices=('create','reopen'), default='create')
    parser.add_argument('--verify-proof-flow',type=Path)
    parser.add_argument('--verify-backup-flow',type=Path)
    parser.add_argument('--verify-dashboard',type=Path)
    parser.add_argument('--verify-input',type=Path)
    parser.add_argument('--verify-request-items',type=Path)
    parser.add_argument('--verify-review-workspace',type=Path)
    parser.add_argument('--verify-inquiry-workspace',type=Path)
    parser.add_argument('--verify-destination-picker',type=Path)
    parser.add_argument('--review-phase',choices=('create','reopen'),default='create')
    parser.add_argument('--verify-proof-queue',type=Path)
    parser.add_argument('--verify-jl-review',type=Path)
    parser.add_argument('--verify-workspace',type=Path)
    parser.add_argument('--verify-reference',type=Path)
    parser.add_argument('--verify-catalog',type=Path)
    parser.add_argument('--verify-calculation',type=Path)
    parser.add_argument('--verify-pallets',type=Path)
    parser.add_argument('--verify-kpp-movements',type=Path)
    parser.add_argument('--verify-sales',type=Path)
    parser.add_argument('--verify-monthly-closing',type=Path)
    parser.add_argument('--verify-annual-closing',type=Path)
    parser.add_argument('--verify-customer-ledger',type=Path)
    parser.add_argument('--verify-three-column',type=Path)
    parser.add_argument('--verify-day-scope',type=Path)
    parser.add_argument('--scope-phase',choices=('create','reopen'),default='create')
    parser.add_argument('--verify-workflow-repairs',type=Path)
    parser.add_argument('--verify-journal',type=Path)
    parser.add_argument('--verify-work-calendar',dest='verify_calendar',type=Path)
    parser.add_argument('--verify-common-backup',type=Path)
    parser.add_argument('--verify-closing',type=Path)
    parser.add_argument('--closing-phase',choices=('create','reopen'),default='create')
    parser.add_argument('--backup-phase',choices=('create','reopen','returned'),default='create')
    parser.add_argument('--calendar-phase',choices=('create','reopen'),default='create')
    parser.add_argument('--journal-phase',choices=('create','reopen'),default='create')
    args = parser.parse_args(argv)
    application = QApplication.instance() or QApplication(sys.argv[:1])
    application.setApplicationName('업무돌이' if args.module == 'menu' else 'UniOCR' if args.module == 'ocr' else '출고도우미')
    application.setApplicationVersion(MODULE_VERSION)
    if args.verify_kpp_movements is not None:
        if args.module!='menu':raise ValueError('Movement QA requires integrated menu mode')
        from kpp_movement_probe import run as verify_movements
        return verify_movements(application,args.verify_kpp_movements,args.review_phase)
    if args.verify_sales is not None:
        if args.module!='menu':raise ValueError('Sales QA requires integrated menu mode')
        from sales_probe import run as verify_sales
        return verify_sales(application,args.verify_sales,args.review_phase)
    if args.verify_customer_ledger is not None:
        if args.module!='menu':raise ValueError('Customer ledger QA requires integrated menu mode')
        from customer_ledger_probe import run as verify_customer_ledger
        return verify_customer_ledger(application,args.verify_customer_ledger,args.review_phase)
    if args.verify_annual_closing is not None:
        if args.module!='menu':raise ValueError('Annual closing QA requires integrated menu mode')
        from annual_closing_probe import run as verify_annual
        return verify_annual(application,args.verify_annual_closing,args.review_phase)
    if args.verify_monthly_closing is not None:
        if args.module!='menu':raise ValueError('Monthly closing QA requires integrated menu mode')
        from monthly_closing_probe import run as verify_monthly
        return verify_monthly(application,args.verify_monthly_closing,args.review_phase)
    if args.verify_pallets is not None:
        if args.module!='menu':raise ValueError('Pallet QA requires integrated menu mode')
        from pallet_probe import run as verify_pallets
        return verify_pallets(application,args.verify_pallets,args.review_phase)
    if args.verify_calculation is not None:
        if args.module!='menu':raise ValueError('Calculation QA requires integrated menu mode')
        from calculation_probe import run as verify_calculation
        return verify_calculation(application,args.verify_calculation,args.review_phase)
    if args.verify_catalog is not None:
        if args.module!='menu':raise ValueError('Catalog QA requires integrated menu mode')
        from catalog_probe import run as verify_catalog
        return verify_catalog(application,args.verify_catalog,args.review_phase)
    if args.verify_reference is not None:
        if args.module!='menu':raise ValueError('Reference QA requires integrated menu mode')
        from reference_probe import run as verify_reference
        return verify_reference(application,args.verify_reference,args.review_phase)
    if args.verify_startup_target is not None:
        if args.module!='menu':raise ValueError('Startup target QA needs the integrated workspace')
        from startup_target_probe import run as verify_startup_target
        return verify_startup_target(application,args.verify_startup_target,args.startup_phase,args.startup)
    if args.verify_destination_picker is not None:
        if args.module=='ocr':raise ValueError('Destination QA needs shipping or menu mode')
        from destination_probe import run as verify_destination
        return verify_destination(application,args.verify_destination_picker,args.module,args.review_phase)
    if args.verify_inquiry_workspace is not None:
        if args.module=='ocr':raise ValueError('Inquiry QA needs shipping or menu mode')
        from inquiry_workspace_probe import run as verify_inquiry_workspace
        return verify_inquiry_workspace(application,args.verify_inquiry_workspace,args.module,args.review_phase)
    if args.verify_review_workspace is not None:
        if args.module=='ocr':raise ValueError('Review QA needs shipping or menu mode')
        from review_workspace_probe import run as verify_review_workspace
        return verify_review_workspace(application,args.verify_review_workspace,args.module,args.review_phase)
    if args.verify_closing is not None:
        if args.module=='ocr':raise ValueError('Closing QA requires shipping or menu mode')
        from closing_probe import run as verify_closing
        return verify_closing(application,args.verify_closing,args.module,args.closing_phase)
    if args.verify_day_scope is not None:
        if args.module=='ocr':raise ValueError('Shipping scope QA requires menu or shipping mode')
        from day_scope_probe import run as verify_scope
        return verify_scope(application,args.verify_day_scope,args.module,args.scope_phase)
    if args.verify_common_backup is not None:
        if args.module!='menu':raise ValueError('Common backup QA needs menu mode')
        from workspace_backup.probe import run as verify_backup
        return verify_backup(application,args.verify_common_backup,args.backup_phase)
    if args.verify_calendar is not None:
        if args.module!='menu':raise ValueError('Calendar QA requires the integrated workspace')
        from work_calendar.probe import run as verify_calendar
        return verify_calendar(application,args.verify_calendar,args.calendar_phase)
    if args.verify_journal is not None:
        if args.module!='menu':raise ValueError('Notebook QA requires the integrated workspace')
        from work_journal.probe import run as verify_journal
        return verify_journal(application,args.verify_journal,args.journal_phase)
    if args.verify_workflow_repairs is not None:
        if args.module=='ocr':raise ValueError('Workflow QA needs shipping')
        from workflow_repair_probe import run as verify_workflow
        return verify_workflow(application,args.verify_workflow_repairs,args.module)
    if args.verify_workspace is not None:
        if args.module != 'menu': raise ValueError('Workspace QA needs menu mode')
        from workspace_probe import run as verify_workspace
        return verify_workspace(application, args.verify_workspace)
    if args.verify_three_column is not None:
        if args.module=='ocr':raise ValueError('Shipping QA needs menu or shipping mode')
        from three_column_probe import run as verify_three_column
        return verify_three_column(application,args.verify_three_column,args.module)
    if args.verify_jl_review is not None:
        if args.module=='ocr':raise ValueError('JL review QA needs shipping')
        from jl_review_probe import run as verify_jl_review
        return verify_jl_review(application,args.verify_jl_review,args.module)
    if args.verify_proof_queue is not None:
        if args.module=='ocr':raise ValueError('Proof queue QA needs shipping')
        from proof_queue_probe import run as verify_proof_queue
        return verify_proof_queue(application,args.verify_proof_queue,args.module)
    if args.verify_request_items is not None:
        if args.module=='ocr':raise ValueError('Request item QA needs shipping')
        from request_items_probe import run as verify_items
        return verify_items(application,args.verify_request_items,args.module)
    if args.verify_input is not None:
        if args.module=='ocr':raise ValueError('Input QA needs shipping')
        from input_probe import run as verify_input
        return verify_input(application,args.verify_input,args.module)
    if args.verify_dashboard is not None:
        if args.module=='ocr':raise ValueError('Dashboard QA needs shipping')
        from dashboard_probe import run as verify_dashboard
        return verify_dashboard(application,args.verify_dashboard,args.module)
    if args.verify_backup_flow is not None:
        if args.module=='ocr':raise ValueError('Backup QA needs the shipping module')
        from backup_flow_probe import run as verify_backup
        return verify_backup(application,args.verify_backup_flow,args.module)
    if args.verify_proof_flow is not None:
        from proof_flow_probe import run as verify_proof
        return verify_proof(application,args.verify_proof_flow)
    if args.verify_module is not None:
        from module_verification import run as verify
        return verify(application, args.verify_module, args.module)
    return run(application, mode=args.module, settings_store=HotkeySettings(args.settings),
        database=args.database, startup=args.startup, enable_tray=not args.no_tray, namespace=args.namespace,
        journal_path=args.journal_database,calendar_path=args.calendar_database,
        startup_manager=WindowsStartup(sys.executable if getattr(sys, 'frozen', False) else None,module=args.module))
