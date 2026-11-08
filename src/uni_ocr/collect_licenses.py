"""Collect installed wheel license texts into the distributable."""
from importlib import metadata
from pathlib import Path
import shutil

root = Path(__file__).parent / 'THIRD_PARTY'
root.mkdir(exist_ok=True)
inventory = []
for distribution in metadata.distributions():
    name = distribution.metadata['Name']
    if name.lower() in {'pytest','iniconfig','pluggy','pygments','pip'}:
        continue
    inventory.append(f'{name} {distribution.version}')
    for file in distribution.files or []:
        if any(part.lower() in {'licenses', 'license', 'copying'} for part in file.parts) or file.name.lower().startswith(('license', 'copying', 'notice', 'authors')):
            source = Path(distribution.locate_file(file))
            if not source.is_file():
                continue
            dest = root / name / Path(*[p for p in file.parts if p not in {'.', '..'}])
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source, dest)
(root / 'INVENTORY.txt').write_text('\n'.join(sorted(inventory)), encoding='utf-8')
(root / 'MODEL-NOTICE.txt').write_text('Bundled PP-OCRv5 models: PaddleOCR / PaddlePaddle authors, Apache-2.0.\nConverted ONNX distribution: RapidAI/RapidOCR.\nSource URLs and SHA256 checksums: models/manifest.json\nhttps://github.com/PaddlePaddle/PaddleOCR\nhttps://github.com/RapidAI/RapidOCR\n', encoding='utf-8')
