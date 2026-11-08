"""Check the committed dependency versions and bundled local model hashes."""
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[1]
app=root/'src/uni_ocr'
versions={}
for line in (app/'requirements-lock.txt').read_text(encoding='utf-8').splitlines():
    if not line.strip() or line.startswith('#'):continue
    name,expected=line.split('==')
    actual=metadata.version(name)
    assert actual==expected,(name,expected,actual)
    versions[name]=actual
models={}
for name,record in json.loads((app/'models/manifest.json').read_text(encoding='utf-8')).items():
    path=app/'models'/name
    assert path.resolve().is_relative_to((app/'models').resolve())
    with path.open('rb') as stream:
        actual=hashlib.file_digest(stream,'sha256').hexdigest()
    assert actual==record['sha256'],name
    models[name]=actual
result={'python':sys.version,'executable':sys.executable,'base_prefix':sys.base_prefix,
        'source_root':str(app),'dependencies':versions,'model_hashes':models,'passed':True}
Path(sys.argv[1]).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'{len(versions)} locked dependencies and {len(models)} local models verified.')
