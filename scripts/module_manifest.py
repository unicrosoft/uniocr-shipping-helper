"""Hash only reviewed source/configuration paths; never databases or user documents."""
import hashlib
import json
from pathlib import Path
import sys


def manifest(root):
    folders = [root/'src/uni_ocr', root/'libraries', root/'modules', root/'scripts']
    allowed = {'.py', '.spec', '.version', '.toml', '.ps1', '.ini'}
    files = {}
    for folder in folders:
        for path in folder.rglob('*'):
            if any(part in {'__pycache__', 'build', 'dist', '.pytest_cache'} or part.endswith('.egg-info') for part in path.parts):
                continue
            asset=path.parent==root/'src/uni_ocr/assets' and path.suffix in {'.svg','.png','.ico'}
            if path.is_file() and (path.suffix in allowed or asset):
                with path.open('rb') as stream:
                    files[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return files


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    Path(sys.argv[1]).write_text(json.dumps({'files': manifest(root)}, indent=2), encoding='utf-8')
