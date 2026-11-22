"""QA metadata only. No elevation, registry changes or product behavior changes."""
from pathlib import Path
import re
import sys


def execution_context(token_reader=None):
    result = {'platform': sys.platform, 'role': 'launcher; children inherit its token'}
    if sys.platform != 'win32':
        result['security'] = {'status': 'not Windows'}
        return result
    try:
        if token_reader is None:
            from verify_clipboard_ole import token_context
            token_reader = token_context
        values = token_reader()
        allowed = ('app_container', 'elevated', 'integrity_rid', 'query_error')
        result['security'] = {key: values[key] for key in allowed if key in values}
    except Exception as exc:
        result['security'] = {'status': 'unavailable', 'error_type': type(exc).__name__}
    return result


def diagnostic_logs(folder, *, fixture_dirs=()):
    """Keep locations/codes, never copy OCR text or infer clean first-chance coverage."""
    folder = Path(folder).resolve()
    observations = []
    fixture_observations = []
    for path in sorted(folder.rglob('*.log')):
        if not path.resolve().is_relative_to(folder):
            continue
        with path.open(encoding='utf-8', errors='replace') as stream:
            for number, line in enumerate(stream, 1):
                if not any(label in line for label in (
                    'Windows fatal exception', 'Windows fatal error', 'Fatal Python error')):
                    continue
                codes = sorted(set(code.lower() for code in re.findall(r'0x[0-9a-fA-F]{8}', line)))
                relative=path.relative_to(folder)
                target=fixture_observations if relative.parts[0] in fixture_dirs else observations
                target.append({'file': relative.as_posix(),
                    'line': number, 'codes': codes,
                    'access_violation': 'access violation' in line.lower()})
    return {'observations': observations,
        'exception_codes': sorted({code for row in observations for code in row['codes']}),
        'test_fixture_observations': fixture_observations,
        'fixture_scope': list(fixture_dirs),
        'coverage': 'available logs only; no claim of complete first-chance exception coverage',
        'functional_pass_is_separate': True}
