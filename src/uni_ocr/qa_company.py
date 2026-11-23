"""Explicit synthetic user selections for legacy QA scenarios, never runtime defaults."""
from dataclasses import asdict
import json


def synthetic_company(record):
    if record.version==0 and not record.shipping_company:record.shipping_company='jiwoo'
    return record


def synthetic_companies(pairs):
    return tuple((synthetic_company(record),evidence) for record,evidence in pairs)


def selected_review(dialog):
    if not dialog.record.version:
        synthetic_company(dialog.record)
        dialog.shipping_company.setCurrentIndex(dialog.shipping_company.findData(dialog.record.shipping_company))
        dialog.initial=asdict(dialog.value())
    return dialog


def selected_window(window):
    window.choose_companies=lambda records:tuple('jiwoo' for _ in records)
    return window


def remove_reference_profile_for_legacy(connection):
    """Remove the DB8-only extension from explicitly synthetic older fixtures."""
    from uni_data.catalog_data import TABLE_ORDER
    remove_calculation_profile_for_legacy(connection)
    for table in reversed(TABLE_ORDER):
        connection.execute('DROP TABLE IF EXISTS '+table)
    for table in ('shipment_reference_events','shipment_references','reference_events','delivery_places','customers','own_companies','reference_meta'):
        connection.execute('DROP TABLE IF EXISTS '+table)
    for row in connection.execute('SELECT id,before_json,after_json FROM history').fetchall():
        values=[]
        for key in ('before_json','after_json'):
            value=json.loads(row[key]) if row[key] else None
            if value is not None:value.pop('reference',None)
            values.append(json.dumps(value,ensure_ascii=False) if value is not None else '')
        connection.execute('UPDATE history SET before_json=?,after_json=? WHERE id=?',(*values,row['id']))


def remove_calculation_profile_for_legacy(connection):
    """Remove DB10 data only from synthetic fixtures explicitly downgraded by QA."""
    remove_pallet_profile_for_legacy(connection)
    for table in ('shipment_calculations','shipment_calculation_meta'):
        connection.execute('DROP TABLE IF EXISTS '+table)
    for row in connection.execute('SELECT id,before_json,after_json FROM history').fetchall():
        values=[]
        for key in ('before_json','after_json'):
            value=json.loads(row[key]) if row[key] else None
            if value is not None:value.pop('calculation',None)
            values.append(json.dumps(value,ensure_ascii=False) if value is not None else '')
        connection.execute('UPDATE history SET before_json=?,after_json=? WHERE id=?',(*values,row['id']))


def remove_dispatch_profile_for_legacy(connection,before):
    """Build a genuine pre-v4 synthetic schema; leave all former columns intact."""
    remove_reference_profile_for_legacy(connection)
    for table in ('proof_tasks','proof_events','proof_files','proof_pallets','proof_meta'):connection.execute('DROP TABLE IF EXISTS '+table)
    for table in ('jl_events','jl_confirmations','jl_drafts','jl_meta'):connection.execute('DROP TABLE '+table)
    for column in ('shipping_company','dispatch_method'):connection.execute('ALTER TABLE shipments DROP COLUMN '+column)
    before['shipping_company']='';before['dispatch_method']='unknown'
    from uni_data.reference_data import empty_snapshot
    before['reference']=empty_snapshot()
    for row in connection.execute('SELECT * FROM history').fetchall():
        values=[]
        for key in ('before_json','after_json'):
            value=json.loads(row[key]) if row[key] else None
            if value is not None:value.pop('shipping_company',None);value.pop('dispatch_method',None)
            values.append(json.dumps(value,ensure_ascii=False) if value is not None else '')
        connection.execute('UPDATE history SET before_json=?,after_json=? WHERE id=?',(*values,row['id']))


def synthetic_proofs(store,record,*,receipt=False,pallet='no'):
    """Explicit synthetic evidence/selection for existing QA workflows. Never called by product code."""
    import proof_storage
    data=proof_storage.context(store,record)
    if data['pallet']!=pallet:proof_storage.set_pallet(store,record,pallet,data['revision'])
    if receipt and not data['receipt']:
        from proof_files import ProofFile
        from PIL import Image
        from io import BytesIO
        import hashlib
        output=BytesIO();Image.new('RGB',(60,40),'white').save(output,format='PNG');raw=output.getvalue()
        proof_storage.add(store,record,'receipt',[ProofFile('합성 영수증.png','image/png',raw,hashlib.sha256(raw).hexdigest())])
    return record


def save_with_synthetic_proofs(store,record):
    """Prepare a saved new fixture before completing protected tasks, just like the GUI flow."""
    from copy import deepcopy
    if record.version==0:
        desired=deepcopy(record.tasks);pending=deepcopy(record)
        for task in pending.tasks:
            if task.title.strip() in ('영수증 처리','전표 마감'):task.state='pending'
        record=store.save(synthetic_company(pending));record.tasks=desired
    synthetic_proofs(store,record,receipt=True)
    return store.save(synthetic_company(record))


def remove_pallet_profile_for_legacy(connection):
    remove_sales_profile_for_legacy(connection)
    from uni_data.pallets.schema import TABLE_ORDER
    for table in reversed(TABLE_ORDER):connection.execute('DROP TABLE IF EXISTS '+table)


def remove_sales_profile_for_legacy(connection):
    remove_movement_profile_for_legacy(connection)
    from uni_data.sales.schema import TABLE_ORDER
    for table in reversed(TABLE_ORDER):connection.execute('DROP TABLE IF EXISTS '+table)


def remove_movement_profile_for_legacy(connection):
    from uni_data.kpp_movement.schema import TABLE_ORDER
    for table in reversed(TABLE_ORDER):connection.execute('DROP TABLE IF EXISTS '+table)
