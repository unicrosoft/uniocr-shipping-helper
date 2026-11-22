"""Fresh, synthetic Qt controls. Never import Workdori, OCR, databases or user settings."""
import argparse
import faulthandler
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from native_qa_context import diagnostic_logs, execution_context

ROOT = Path(__file__).resolve().parents[1]
CASES = ('event-loop', 'pumped-edit', 'pumped-thread', 'capabilities')


def capabilities():
    import ctypes
    from ctypes import wintypes as W
    from PySide6.QtWidgets import QSystemTrayIcon
    user=ctypes.WinDLL('user32',use_last_error=True)
    user.RegisterHotKey.argtypes=[W.HWND,ctypes.c_int,W.UINT,W.UINT]
    user.RegisterHotKey.restype=W.BOOL
    user.UnregisterHotKey.argtypes=[W.HWND,ctypes.c_int]
    user.UnregisterHotKey.restype=W.BOOL
    rows=[]
    for identity,sequence,modifiers,key in ((0x7e31,'Ctrl+F2',2,0x71),(0x7e32,'Ctrl+Shift+F24',6,0x87)):
        ctypes.set_last_error(0)
        registered=bool(user.RegisterHotKey(None,identity,0x4000|modifiers,key))
        row=dict(sequence=sequence,registered=registered,error=ctypes.get_last_error())
        if registered:
            ctypes.set_last_error(0)
            row.update(released=bool(user.UnregisterHotKey(None,identity)),release_error=ctypes.get_last_error())
        rows.append(row)
    return dict(tray_available=QSystemTrayIcon.isSystemTrayAvailable(),hotkeys=rows)


def trial(folder, case):
    def guard(event, values):
        if event.startswith(('socket.', 'winreg.CreateKey', 'winreg.SetValue', 'winreg.Delete')) or event == 'sqlite3.connect':
            raise PermissionError('Qt control has no database, registry writes or network')
    sys.addaudithook(guard)
    stop = threading.Event()
    worker = None
    with (folder/'native.log').open('w', encoding='utf-8') as native:
        faulthandler.enable(file=native, all_threads=False)
        from PySide6.QtCore import QTimer, qVersion
        from PySide6.QtWidgets import QApplication, QPlainTextEdit
        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        window = QPlainTextEdit()
        window.setWindowTitle('업무돌이 Qt 진단 · 합성 자료')
        window.resize(640, 480)
        state = {'ticks': 0, 'worker_ticks': 0}
        native_capabilities=capabilities() if case=='capabilities' else None
        if case == 'pumped-thread':
            def work():
                while not stop.wait(.01):
                    state['worker_ticks'] += 1
            worker = threading.Thread(target=work)
            worker.start()
        def tick():
            state['ticks'] += 1
            if case in ('pumped-edit','pumped-thread'):
                window.setPlainText('합성 진단 12O34 / '+str(state['ticks']))
                window.selectAll()
                window.setFocus()
            if state['ticks'] >= 60:
                app.quit()
        timer = QTimer(window)
        timer.setInterval(16)
        timer.timeout.connect(tick)
        window.show()
        timer.start()
        faulthandler.dump_traceback(file=native, all_threads=True)
        passed=False
        try:
            if case == 'event-loop':
                app.exec()
            else:
                deadline = time.monotonic()+6
                while state['ticks'] < 60 and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(.005)
            passed = state['ticks'] == 60 and (worker is None or state['worker_ticks'] > 0)
        finally:
            timer.stop()
            stop.set()
            if worker is not None:
                worker.join(2)
                passed = passed and not worker.is_alive()
            window.close()
            app.processEvents()
            faulthandler.dump_traceback(file=native, all_threads=True)
            faulthandler.disable()
        result = dict(case=case, functional_passed=passed, qt=qVersion(), state=state,
            security=execution_context(), business_data_used=False,
            capabilities=native_capabilities,
            diagnostic_mode='current exception thread plus normal all-thread checkpoints; no code filtering')
        (folder/'case.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=CASES)
    args = parser.parse_args()
    if sys.platform!='win32':
        parser.error('Windows Qt is required for this control')
    folder = args.output.resolve()
    if not any(folder != root and folder.is_relative_to(root) for root in (ROOT/'.local', ROOT/'verification')):
        parser.error('Choose a new owned QA folder')
    folder.mkdir(parents=True, exist_ok=False)
    if args.case:
        return trial(folder, args.case)
    from qa_native_lock import exclusive_native_run
    rows = []
    with exclusive_native_run():
        for case in CASES:
            target = folder/case
            env = dict(os.environ, QT_QPA_PLATFORM='windows', QT_SCALE_FACTOR='1', PYTHONUTF8='1',
                LOCALAPPDATA=str(folder/'local'), APPDATA=str(folder/'roaming'),
                TEMP=str(folder/'temp'), TMP=str(folder/'temp'))
            (folder/'temp').mkdir(exist_ok=True)
            with (folder/(case+'-process.log')).open('w', encoding='utf-8') as stream:
                child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                    '--output', str(target), '--case', case], env=env, stdout=stream, stderr=subprocess.STDOUT)
                try:
                    code = child.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    child.terminate(); child.wait(timeout=5); code = 'timeout'
            path = target/'case.json'
            data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
            rows.append(dict(case=case, exit_code=code, functional_passed=code == 0 and data.get('functional_passed') is True, detail=data))
    result = dict(execution_context=execution_context(), cases=rows, diagnostics=diagnostic_logs(folder),
        business_data_used=False, offline=True, root_cause_resolved=False)
    (folder/'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))
    return 0 if all(row['functional_passed'] for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
