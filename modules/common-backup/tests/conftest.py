import pytest
from pathlib import Path


@pytest.fixture
def paths(tmp_path):
    from shipping_store import ShippingStore, Shipment
    from work_journal.store import JournalStore
    from work_calendar.store import CalendarStore
    from work_calendar.rules import Event
    from workspace_backup.format import targets
    value=targets(tmp_path/'shipping.db',tmp_path/'journal.db',tmp_path/'calendar.db',tmp_path/'settings.ini')
    s=ShippingStore(value['shipping']);s.save(Shipment(customer='합성 거래처',shipping_company='jiwoo'));s.close()
    j=JournalStore(value['journal']);j.add_todo('합성 할 일');j.add_entry('2026-11-13','합성 일지');j.close()
    c=CalendarStore(value['calendar']);c.add(Event('31일 확인','2026-01-31',kind='monthly'));c.close()
    value['settings'].write_bytes(b'[synthetic]\nvalue=before\n')
    return value
