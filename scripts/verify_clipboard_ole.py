"""Windows Qt/OLE comparison with synthetic text only; never opens a database.

Each condition uses a fresh process. Run the same command under the two execution
profiles being compared; this script never changes privileges or security policy.
Nonzero exit and failed copies remain failures, including expected environment denials.
"""
import argparse
import ctypes
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CASES = ('hidden', 'pumped-hidden', 'native-hidden', 'visible', 'visible-pumped', 'show-hide')
# Distinct per fresh process: another test writer must not create a false success.
TEXT = 'Workdori synthetic OCR 12O34\n한글 Hello 123 · ' + str(os.getpid())
FLAGS = ('CanUploadToCloudClipboard', 'CanIncludeInClipboardHistory',
         'ExcludeClipboardContentFromMonitorProcessing')


def token_context():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    adv = ctypes.WinDLL('advapi32', use_last_error=True)
    kernel.GetCurrentProcess.restype = W.HANDLE
    adv.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, ctypes.POINTER(W.HANDLE)]
    adv.GetTokenInformation.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                      W.DWORD, ctypes.POINTER(W.DWORD)]
    token = W.HANDLE()
    if not adv.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
        return {'query_error': ctypes.get_last_error()}

    def info(kind):
        size = W.DWORD()
        adv.GetTokenInformation(token, kind, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not adv.GetTokenInformation(token, kind, buf, size, ctypes.byref(size)):
            raise OSError(ctypes.get_last_error(), 'Cannot read diagnostic token flags')
        return buf

    try:
        result = {name: int.from_bytes(info(kind).raw, 'little')
                  for name, kind in (('app_container', 29), ('elevated', 20))}
        # Keep the SID buffer alive while reading its integrity label.
        label = info(25)
        sid = ctypes.c_void_p.from_buffer(label).value
        adv.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
        adv.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
        adv.GetSidSubAuthority.argtypes = [ctypes.c_void_p, W.DWORD]
        adv.GetSidSubAuthority.restype = ctypes.POINTER(W.DWORD)
        count = adv.GetSidSubAuthorityCount(sid).contents.value
        result['integrity_rid'] = adv.GetSidSubAuthority(sid, count - 1).contents.value
        return result
    finally:
        kernel.CloseHandle.argtypes = [W.HANDLE]
        kernel.CloseHandle(token)


def run_case(name):
    from PySide6.QtCore import qInstallMessageHandler, qVersion
    from PySide6.QtWidgets import QApplication, QWidget, QPlainTextEdit
    sys.path.insert(0, str(ROOT / 'libraries/uni-ui/src'))
    from uni_ui.clipboard import protected_mime
    warnings = []
    qInstallMessageHandler(lambda kind, context, text: warnings.append(text))
    app = QApplication([])
    window = QWidget()
    if name == 'native-hidden':
        window.winId()
    if name in ('visible', 'visible-pumped', 'show-hide'):
        window.show()
    if name in ('pumped-hidden', 'visible-pumped', 'show-hide'):
        app.processEvents()
    if name == 'show-hide':
        window.hide()
        app.processEvents()
    user = ctypes.WinDLL('user32')
    user.GetForegroundWindow.restype = W.HWND
    user.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
    pid = W.DWORD()
    user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(pid))
    result = {'case': name, 'security': token_context(), 'qt': qVersion(),
              'foreground_owned': pid.value == os.getpid(), 'active': window.isActiveWindow(),
              'business_data_used': False, 'copies': []}
    try:
        for protected in (False, True):
            warnings.clear()
            if protected:
                data = protected_mime()
                data.setText(TEXT)
                app.clipboard().setMimeData(data)
            else:
                app.clipboard().setText(TEXT)
            app.processEvents()
            target = QPlainTextEdit()
            target.paste()
            data = app.clipboard().mimeData()
            flags = {}
            if protected:
                for flag in FLAGS:
                    fmt = 'application/x-qt-windows-mime;value="' + flag + '"'
                    expected = b'\x01' if flag.startswith('Exclude') else b'\x00' * 4
                    flags[flag] = bool(data and data.hasFormat(fmt) and bytes(data.data(fmt)) == expected)
            matched = target.toPlainText() == TEXT and app.clipboard().text() == TEXT
            result['copies'].append({'protected': protected, 'text_and_paste_match': matched,
                'privacy_flags': flags, 'passed': matched and (all(flags.values()) if protected else True),
                'warning_codes': sorted(set(re.findall(r'0x[0-9a-fA-F]+', '\n'.join(warnings))))})
        result['passed'] = all(row['passed'] for row in result['copies'])
        return result
    finally:
        if app.clipboard().ownsClipboard():
            app.clipboard().clear()  # Never clear somebody else's newer clipboard item.
        window.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--case', choices=CASES)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('This comparison requires Windows')
    def audit(event, values):
        if event in ('sqlite3.connect', 'socket.connect'):
            raise PermissionError('No database or network in clipboard comparison')
    sys.addaudithook(audit)
    if args.case:
        result = run_case(args.case)
        print(json.dumps(result))
        return 0 if result['passed'] else 1
    if args.output is None:
        parser.error('--output is required for a fresh comparison folder')
    folder = args.output.resolve()
    if not any(folder != root and folder.is_relative_to(root) for root in (ROOT/'.local', ROOT/'verification')):
        parser.error('Use a new folder under .local or verification')
    folder.mkdir(parents=True, exist_ok=False)
    rows = []
    for name in CASES:
        try:
            process = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case', name],
                capture_output=True, text=True, encoding='utf8', errors='replace', timeout=20)
            row = json.loads(process.stdout)
            row['exit_code'] = process.returncode
        except (subprocess.TimeoutExpired, json.JSONDecodeError):
            row = {'case': name, 'passed': False, 'exit_code': None, 'error': 'Timed out or diagnostic report missing'}
        rows.append(row)
        print(json.dumps(row), flush=True)
    result = {'passed': all(row['passed'] and row['exit_code'] == 0 for row in rows),
              'synthetic_only': True, 'results': rows}
    (folder/'summary.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
