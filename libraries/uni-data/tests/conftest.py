"""The library suite must never import the desktop application or OCR engines."""
import importlib.abc
import sys


class NoDesktopOrEngine(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {
            'PySide6', 'shiboken6', 'app', 'shipping_app', 'shipping_ui',
            'request_document', 'request_classification', 'core',
            'rapidocr', 'onnxruntime', '_uni_data_library', '_uniocr_library',
        }:
            raise AssertionError('Forbidden library dependency: ' + fullname)


def pytest_configure(config):
    sys.meta_path.insert(0, NoDesktopOrEngine())


def remove_reference_extension(connection):
    """Construct an authentic pre-DB8 synthetic fixture, without app imports."""
    import json
    for table in ('shipment_reference_events', 'shipment_references', 'reference_events',
                  'delivery_places', 'customers', 'own_companies', 'reference_meta'):
        connection.execute('DROP TABLE IF EXISTS ' + table)
    for identifier, before, after in connection.execute('SELECT id,before_json,after_json FROM history').fetchall():
        values = []
        for raw in (before, after):
            value = json.loads(raw) if raw else None
            if value is not None:
                value.pop('reference', None)
            values.append(json.dumps(value, ensure_ascii=False) if value is not None else '')
        connection.execute('UPDATE history SET before_json=?,after_json=? WHERE id=?', (*values, identifier))
