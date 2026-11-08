import importlib.util
from pathlib import Path
import sys

import pytest

spec=importlib.util.spec_from_file_location('library_packager',Path(__file__).parents[1]/'package_library.py')
package=importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


def test_source_copy_excludes_generated_builds_private_documents_and_caches(tmp_path):
    origin=tmp_path/'input';origin.mkdir()
    for name in ('README.md','LICENSE','pyproject.toml','requirements-runtime-lock.txt','requirements-test-lock.txt'):
        (origin/name).write_text('synthetic')
    for name in ('src/uniocr/_core.py','tests/test_contract.py','src/uniocr/__pycache__/generated.py',
                 'src/uniocr_local.egg-info/PKG-INFO','build/lib/uniocr/_core.py','private/request.jpg','private/work.db'):
        path=origin/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('synthetic')
    target=tmp_path/'copied'
    package.copy_source(origin,target)
    names={p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()}
    assert names=={'README.md','LICENSE','pyproject.toml','requirements-runtime-lock.txt',
                  'requirements-test-lock.txt','src/uniocr/_core.py','tests/test_contract.py'}


@pytest.mark.parametrize('existing',[False,True])
def test_package_destination_rejects_outside_workspace_or_existing_output(tmp_path,monkeypatch,existing):
    monkeypatch.setattr(package,'ROOT',tmp_path)
    target=tmp_path/'releases/keep' if existing else tmp_path/'outside'
    if existing:
        target.mkdir(parents=True);(target/'keep.txt').write_text('preserve')
    monkeypatch.setattr(sys,'argv',['package_library.py','--destination',str(target)])
    with pytest.raises(ValueError,match='existing outputs are preserved'):
        package.main()
    assert target.exists()==existing
    if existing:assert (target/'keep.txt').read_text()=='preserve'
