"""Check manual-kit preparation and launcher guards, with only Start-Process stubbed."""
from datetime import datetime
from pathlib import Path
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess

from prepare_manual_check_049 import ROWS, ROOT, digest


def main():
    meta = json.loads((ROOT / '.local/manual-kit-049-latest.json').read_text(encoding='utf-8'))
    kit, work = Path(meta['kit']), Path(meta['work'])
    tests = work / ('guard-tests-' + datetime.now().strftime('%H%M%S%f'))
    tests.mkdir()
    ps = (work / 'launcher.ps1').read_text(encoding='utf-8-sig')
    powershell = str(Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe')
    parser = "$e=$null;$t=$null;[System.Management.Automation.Language.Parser]::ParseInput([IO.File]::ReadAllText($env:SCRIPT),[ref]$t,[ref]$e)|Out-Null;if($e.Count){$e|ForEach-Object{$_.Message};exit 1};exit 0"
    parsed = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command', parser],
                            env=dict(os.environ, SCRIPT=str(work / 'launcher.ps1')), capture_output=True, timeout=20)
    assert parsed.returncode == 0, parsed.stderr
    fake = b'QA process boundary only - not executable'
    # Keep production EXE immutable. Hash algorithm uses tiny test bytes; packaging verifies real EXE hash separately.
    harness = ps.replace(meta['exe_sha256'].upper(), hashlib.sha256(fake).hexdigest().upper())
    stub = r"""function Start-Process {param($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle,[switch]$Wait,[switch]$PassThru)
if($FilePath -ne (Join-Path $env:WD_MANUAL_KIT '프로그램\업무돌이-0.2.49.exe')){throw 'unexpected exe'};
$capture=@{args=$ArgumentList;cwd=$WorkingDirectory;local=$env:LOCALAPPDATA;app=$env:APPDATA;temp=$env:TEMP;tmp=$env:TMP;path=$env:PATH;python=$env:PYTHONPATH;qt=$env:QT_PLUGIN_PATH;scale=$env:QT_SCALE_FACTOR;window=$WindowStyle};
[IO.File]::WriteAllText($env:CAPTURE,($capture|ConvertTo-Json -Depth 4));return [pscustomobject]@{ExitCode=[int]$env:CHILD_EXIT}
};
"""
    results, namespaces = [], []
    cases = ('fresh', 'repeat', 'special & apostrophe\' 한글', 'partial', 'missing-all', 'bad-seed',
             'bad-exe', 'wrong-marker', 'moved-folder', 'child-failure', 'linked-profile', 'linked-backup')
    for case in cases:
        dest = tests / case
        (dest / '프로그램').mkdir(parents=True)
        (dest / '프로그램/업무돌이-0.2.49.exe').write_bytes(fake)
        shutil.copytree(kit / '합성초기자료', dest / '합성초기자료')
        trial = dest / '시험저장소'
        initialized = case in ('repeat', 'partial', 'missing-all', 'wrong-marker', 'moved-folder', 'linked-profile', 'linked-backup')
        if initialized:
            trial.mkdir()
            identity = 'Workdori049ManualQA|' + str(dest)
            if case == 'wrong-marker': identity = 'wrong'
            if case == 'moved-folder': identity = 'Workdori049ManualQA|' + str(tests / 'original-location')
            (trial / '시험전용.txt').write_text(identity, encoding='utf-8')
            for name in ('shipping', 'journal', 'calendar'):
                if case == 'missing-all' or (case == 'partial' and name != 'shipping'): continue
                shutil.copyfile(kit / '합성초기자료' / (name + '.sqlite3'), trial / (name + '.sqlite3'))
            if case == 'repeat':
                with sqlite3.connect(trial / 'journal.sqlite3') as connection:
                    connection.execute('PRAGMA application_id=490049')
                (trial / 'settings.ini').write_text('[QA]\nchanged=preserve\n', encoding='utf-8')
                (trial / 'preserved-draft.sqlite3').write_bytes(b'Synthetic preservation sentinel')
                (trial / 'preserved-backup.zip').write_bytes(b'Synthetic preservation sentinel')
        if case == 'bad-seed': (dest / '합성초기자료/calendar.sqlite3').write_bytes(b'damaged')
        if case == 'bad-exe': (dest / '프로그램/업무돌이-0.2.49.exe').write_bytes(b'wrong executable')
        if case.startswith('linked-'):
            other = tests / (case + '-target'); other.mkdir()
            junction = trial / ('임시프로필' if case == 'linked-profile' else '일일 백업')
            linked = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command',
                "New-Item -ItemType Junction -Path $env:JUNCTION -Target $env:TARGET -ErrorAction Stop | Out-Null"],
                env=dict(os.environ, JUNCTION=str(junction), TARGET=str(other)), capture_output=True, timeout=20)
            if linked.returncode:
                results.append(dict(case=case, status='not-run', reason='junction creation denied; guards kept'))
                continue
        before = {p.name: digest(p) for p in trial.glob('*') if p.is_file()} if trial.exists() else {}
        capture = dest / 'capture.json'
        env = dict(os.environ, WD_MANUAL_KIT=str(dest), CAPTURE=str(capture), CHILD_EXIT='17' if case == 'child-failure' else '0',
                   PYTHONPATH='external-python-must-clear', QT_PLUGIN_PATH='external-qt-must-clear', QT_SCALE_FACTOR='2')
        result = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command', stub + harness],
                                env=env, capture_output=True, timeout=30)
        (dest / 'harness.log').write_bytes(result.stdout + result.stderr)
        allowed = case in ('fresh', 'repeat', 'special & apostrophe\' 한글')
        assert (result.returncode == 0) == allowed, (case, result.returncode, result.stdout, result.stderr)
        assert all(digest(trial / name) == sha for name, sha in before.items()), (case, 'existing file overwritten')
        if allowed:
            actual = json.loads(capture.read_text(encoding='utf-8-sig'))
            assert actual['cwd'] == str(dest) and actual['window'] == 'Normal'
            assert not any(actual[k] for k in ('python', 'qt', 'scale'))
            assert actual['path'] == os.environ['SystemRoot'] + '\\System32;' + os.environ['SystemRoot']
            assert all(Path(actual[k]).is_relative_to(trial) for k in ('local', 'app', 'temp', 'tmp'))
            args = actual['args']
            for flag, name in (('--database', 'shipping.sqlite3'), ('--journal-database', 'journal.sqlite3'),
                               ('--calendar-database', 'calendar.sqlite3'), ('--settings', 'settings.ini')):
                assert args[args.index(flag) + 1].strip('"') == str(trial / name)
            assert '--no-tray' in args
            namespaces.append(args[args.index('--namespace') + 1])
            if case != 'repeat':
                assert 'Ctrl+Alt+Shift+F10' in (trial / 'settings.ini').read_text()
                assert all(digest(trial / p.name) == digest(p) for p in (kit / '합성초기자료').glob('*.sqlite3'))
        elif case != 'child-failure': assert not capture.exists(), case
        results.append(dict(case=case, status='passed', existing_files_preserved=True, real_gui_started=False))
    assert len(set(namespaces)) == len(namespaces)
    # Exercise the actual UTF-8 CMD -> PowerShell5.1 boundary, still replacing only child execution.
    dest = tests / 'cmd wrapper 한글 & space'
    (dest / '프로그램').mkdir(parents=True)
    (dest / '프로그램/업무돌이-0.2.49.exe').write_bytes(fake)
    shutil.copytree(kit / '합성초기자료', dest / '합성초기자료')
    original_cmd = (kit / '시험용으로 실행.cmd').read_text(encoding='utf-8')
    production_inline = ' '.join(line.strip() for line in ps.splitlines() if line.strip())
    test_inline = ' '.join(line.strip() for line in (stub + harness).splitlines() if line.strip())
    wrapper = original_cmd.replace(production_inline, test_inline)
    assert wrapper != original_cmd and max(map(len, wrapper.splitlines())) < 7800
    (dest / '시험용으로 실행.cmd').write_text(wrapper, encoding='utf-8', newline='\r\n')
    env = dict(os.environ, WRAPPER=str(dest / '시험용으로 실행.cmd'), CAPTURE=str(dest / 'capture.json'), CHILD_EXIT='0')
    wrapped = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command', '& $env:WRAPPER; exit $LASTEXITCODE'],
                             env=env, capture_output=True, timeout=30)
    (dest / 'wrapper.log').write_bytes(wrapped.stdout + wrapped.stderr)
    assert wrapped.returncode == 0, (wrapped.returncode, wrapped.stdout, wrapped.stderr)
    actual = json.loads((dest / 'capture.json').read_text(encoding='utf-8-sig'))
    assert actual['cwd'] == str(dest)
    assert Path(actual['local']).is_relative_to(dest / '시험저장소')
    # Seed read-only integrity, declared formats and expected base values, never user DBs.
    for name, version in (('shipping', 13), ('journal', 1), ('calendar', 2)):
        connection = sqlite3.connect((kit / '합성초기자료' / (name + '.sqlite3')).as_uri() + '?mode=ro', uri=True)
        assert connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert connection.execute('PRAGMA user_version').fetchone()[0] == version
        connection.close()
    source_package = json.loads((ROOT / '.local/release-step10/package/package-report.json').read_text(encoding='utf-8'))
    assert all(digest(ROOT / source_package['release'] / n) == sha for n, sha in meta['payload_baseline'].items())
    assert digest(Path(meta['source_zip'])) == meta['source_zip_sha256']
    assert digest(kit / '프로그램/업무돌이-0.2.49.exe') == meta['exe_sha256']
    assert len(ROWS) == meta['checklist_items'] == 41
    report = dict(syntax_passed=True, results=results, cmd_utf8_to_powershell_boundary_passed=True,
                  schemas=[13, 1, 2], seed_integrity_ok=True,
                  production_payload_preserved=True, original_zip_preserved=True,
                  boundary='Windows PowerShell5.1; only Start-Process replaced; tiny fake executable used for guard tests',
                  actual_gui_this_preparation=False, physical_other_pc_verified=False, python_free_clean_pc_verified=False)
    (work / 'launcher-test-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
