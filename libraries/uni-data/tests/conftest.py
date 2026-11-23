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
    remove_calculation_extension(connection)
    from uni_data.catalog_data import TABLE_ORDER
    for table in reversed(TABLE_ORDER):
        connection.execute('DROP TABLE IF EXISTS '+table)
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


def remove_calculation_extension(connection):
    """Build a genuine pre-DB10 synthetic database, never a user file."""
    import json
    remove_pallet_extension(connection)
    for table in ('shipment_calculations','shipment_calculation_meta'):
        connection.execute('DROP TABLE IF EXISTS '+table)
    for identifier,before,after in connection.execute('SELECT id,before_json,after_json FROM history').fetchall():
        values=[]
        for raw in (before,after):
            value=json.loads(raw) if raw else None
            if value is not None:value.pop('calculation',None)
            values.append(json.dumps(value,ensure_ascii=False) if value is not None else '')
        connection.execute('UPDATE history SET before_json=?,after_json=? WHERE id=?',(*values,identifier))


def remove_pallet_extension(connection):
    """Drop only the new extension when constructing authentic legacy fixtures."""
    remove_sales_extension(connection)
    from uni_data.pallets.schema import TABLE_ORDER
    for table in reversed(TABLE_ORDER):connection.execute('DROP TABLE IF EXISTS '+table)


def remove_sales_extension(connection):
    from uni_data.kpp_movement.schema import TABLE_ORDER as MOVEMENTS
    for table in reversed(MOVEMENTS):connection.execute('DROP TABLE IF EXISTS '+table)
    from uni_data.sales.schema import TABLE_ORDER
    for table in reversed(TABLE_ORDER):connection.execute('DROP TABLE IF EXISTS '+table)
