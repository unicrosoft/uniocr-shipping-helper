"""Compare relocated source against the immutable 1.18 release manifest."""
import hashlib
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[1]
baseline=json.loads((root/'docs/source-baseline.json').read_text(encoding='utf-8'))
source=root/'src/uni_ocr'
changed=[]
for name,record in baseline['files'].items():
    path=source/name
    if not path.is_file():changed.append(name);continue
    with path.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=record['sha256']:changed.append(name)
print(json.dumps({'baseline':baseline['version'],'files':len(baseline['files']),'changed':changed},ensure_ascii=False))
raise SystemExit(1 if '--strict' in sys.argv and changed else 0)
