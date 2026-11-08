"""Build the independent DB library from reviewed code and existing offline wheels."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / 'libraries/uni-data'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--ocr-bundle', required=True)
    args = parser.parse_args()
    target, ocr = Path(args.destination).resolve(), Path(args.ocr_bundle).resolve()
    if not target.is_relative_to(ROOT / 'releases') or target.exists():
        raise ValueError('Use a new release directory.')
    if not (ocr / 'uniocr_local-0.1.0-py3-none-any.whl').is_file():
        raise ValueError('Supply the existing reviewed UniOCR 0.1.0 offline bundle.')
    stage = ROOT / '.local/data-library-builds' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    source = stage / 'source'
    source.mkdir(parents=True)
    for name in ('README.md', 'LICENSE', 'pyproject.toml'):
        shutil.copy2(LIBRARY / name, source / name)
    for name in ('src', 'tests'):
        for path in (LIBRARY / name).rglob('*.py'):
            if '__pycache__' in path.parts:
                continue
            destination = source / path.relative_to(LIBRARY)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
    temporary = stage / 'tmp'
    temporary.mkdir()
    subprocess.run([sys.executable, '-m', 'pip', 'wheel', '--no-index', '--no-deps', '--no-build-isolation',
                    '--disable-pip-version-check', '--no-cache-dir', '--wheel-dir', str(stage / 'wheel'), str(source)],
                   env={**os.environ, 'TEMP': str(temporary), 'TMP': str(temporary)}, check=True)
    wheel, = (stage / 'wheel').glob('*.whl')
    with zipfile.ZipFile(wheel) as z:
        if any(not n.startswith(('uni_data/', 'uni_data_local-')) for n in z.namelist()):
            raise ValueError('Unexpected package content.')
    target.mkdir()
    shutil.copytree(source, target / 'source', ignore=shutil.ignore_patterns('*.egg-info', 'build', '__pycache__'))
    shutil.copy2(wheel, target / wheel.name)
    (target / 'wheelhouse').mkdir()
    shutil.copy2(wheel, target / 'wheelhouse' / wheel.name)
    for path in (ocr / 'wheelhouse').glob('*.whl'):
        shutil.copy2(path, target / 'wheelhouse' / path.name)
    for name in ('README.md', 'LICENSE'):
        shutil.copy2(LIBRARY / name, target / name)
    for name in ('requirements-runtime-lock.txt', 'requirements-test-lock.txt'):
        shutil.copy2(ocr / name, target / name)
    shutil.copytree(ocr / 'licenses', target / 'licenses')
    # The data library needs the decoder contracts; no OCR model files are copied.
    (target / 'installed-tests.ini').write_text('[pytest]\naddopts = -p no:cacheprovider\n', encoding='utf-8')
    manifest = {'version': '0.1.0', 'database_format_changed': False, 'models_included': False,
                'private_data_included': False, 'files': {
                    p.relative_to(target).as_posix(): sha(p) for p in target.rglob('*') if p.is_file()}}
    (target / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'bundle': str(target), 'wheel': wheel.name, 'models': 0, 'databases': 0}, ensure_ascii=True))


if __name__ == '__main__':
    main()
