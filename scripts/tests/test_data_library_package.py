"""Packaging safety, separately counted from product features."""
import importlib.util
import json
from pathlib import Path
import sys
import pytest

spec = importlib.util.spec_from_file_location('data_packager', Path(__file__).parents[1] / 'package_data_library.py')
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


@pytest.mark.parametrize('existing', [False, True])
def test_rejects_outside_or_existing_output_before_reading_input(tmp_path, monkeypatch, existing):
    monkeypatch.setattr(package, 'ROOT', tmp_path)
    output = tmp_path / ('releases/keep' if existing else 'outside')
    if existing:
        output.mkdir(parents=True)
        (output / 'keep.txt').write_text('keep')
    monkeypatch.setattr(sys, 'argv', ['package_data_library.py', '--destination', str(output), '--ocr-bundle', str(tmp_path)])
    with pytest.raises(ValueError, match='new release directory'):
        package.main()
    if existing:
        assert (output / 'keep.txt').read_text() == 'keep'


def test_data_package_metadata_has_no_gui_or_mandatory_ocr():
    import tomllib
    project = tomllib.loads((Path(__file__).parents[2] / 'libraries/uni-data/pyproject.toml').read_text())['project']
    assert project['dependencies'] == []
    assert project['optional-dependencies']['shipping'] == ['uniocr-local==0.1.0']
