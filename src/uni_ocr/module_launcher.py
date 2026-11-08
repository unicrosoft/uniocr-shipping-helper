"""Executable composition root, shared by three thin launch entry points.

No application owns the common libraries. This root owns an explicitly selected
repository and native instance guard until all borrowed pages/workers stop.
"""
import argparse
from pathlib import Path
import sys

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from core import install_offline_guard
from hotkey_settings import HotkeySettings, SettingsError
from windows_startup import STARTUP_FLAG, WindowsStartup
from single_instance import SingleInstance, InstanceError
from desktop_composition import DesktopComposition

MODULE_VERSION = '0.1.0'


def run(application, *, mode, settings_store, database=None, startup=False,
        enable_tray=True, namespace='Main', startup_manager=None, observer=None,
        select_database=None, guard_factory=SingleInstance, show_errors=True):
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
            safe_errors += (ShippingError,)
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
                    store = open_repository(choice)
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
            startup_manager=startup_manager, enable_tray=enable_tray)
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
            composition.host.hide()
            composition.host.deleteLater()
        if connected:
            application.aboutToQuit.disconnect(guard.stop_accepting)
        if guard is not None:
            guard.close()
        if store is not None:
            store.close()
        application.setQuitOnLastWindowClosed(previous_quit_mode)


def main(default_mode='menu', argv=None):
    install_offline_guard()
    parser = argparse.ArgumentParser(description='업무돌이 모듈 실행')
    parser.add_argument('--module', choices=('menu', 'ocr', 'shipping'), default=default_mode)
    parser.add_argument('--settings', type=Path)
    parser.add_argument('--database', type=Path)
    parser.add_argument('--namespace', default='Main')
    parser.add_argument('--no-tray', action='store_true')
    parser.add_argument(STARTUP_FLAG, action='store_true', dest='startup')
    parser.add_argument('--verify-module', type=Path)
    args = parser.parse_args(argv)
    application = QApplication.instance() or QApplication(sys.argv[:1])
    application.setApplicationName('업무돌이' if args.module == 'menu' else 'UniOCR' if args.module == 'ocr' else '출고도우미')
    application.setApplicationVersion(MODULE_VERSION)
    if args.verify_module is not None:
        from module_verification import run as verify
        return verify(application, args.verify_module, args.module)
    return run(application, mode=args.module, settings_store=HotkeySettings(args.settings),
        database=args.database, startup=args.startup, enable_tray=not args.no_tray, namespace=args.namespace,
        startup_manager=WindowsStartup(sys.executable if getattr(sys, 'frozen', False) else None))
