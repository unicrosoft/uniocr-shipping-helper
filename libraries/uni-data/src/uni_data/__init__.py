"""Independent data access. Common SQLite utilities have no GUI/OCR dependencies.

Shipping services use the optional shipping extra for existing document validation
and word contracts, without loading OCR models or running recognition.
"""
__version__ = '0.7.0'
__all__ = ['Database', 'Shipment', 'Item', 'Task', 'ShippingError', 'MigrationRequired']


def __getattr__(name):
    if name in ('Database', 'MigrationRequired'):
        from . import api
        return getattr(api, name)
    if name in ('Shipment', 'Item', 'Task', 'ShippingError'):
        from . import shipping_store
        return getattr(shipping_store, name)
    raise AttributeError(name)
