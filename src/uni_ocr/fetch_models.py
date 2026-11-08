"""Build-time only. Downloads published models and verifies upstream SHA256."""
import hashlib
import json
from pathlib import Path
import urllib.request
import rapidocr
import yaml

root = Path(__file__).parent / 'models'
root.mkdir(exist_ok=True)
catalog = yaml.safe_load((Path(rapidocr.__file__).parent / 'default_models.yaml').read_text(encoding='utf-8'))['onnxruntime']
choices = [('PP-OCRv5', 'det', 'ch_PP-OCRv5_det_mobile'),
           ('PP-OCRv5', 'rec', 'korean_PP-OCRv5_rec_mobile')]
manifest = {}
for version, kind, name in choices:
    info = catalog[version][kind][name]
    dest = root / (name + '.onnx')
    if not dest.exists():
        print('Downloading', name, flush=True)
        urllib.request.urlretrieve(info['model_dir'], dest)
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    if digest != info['SHA256']:
        raise RuntimeError('Model checksum mismatch: ' + name)
    manifest[dest.name] = {'sha256': digest, 'source': info['model_dir']}
    print('Verified', name, flush=True)
(root / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
