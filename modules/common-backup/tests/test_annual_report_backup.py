"""Annual reporting uses existing restore semantics, never its own ledger."""
from contextlib import closing
import pytest
from shipping_store import ShippingStore
from annual_closing_data import Spec,read
from test_sales_backup import sale,point
from test_pallet_backup import seed
from workspace_backup.restore import restore
from daily_backup import digest


@pytest.mark.parametrize('legacy',[False,True])
def test_annual_full_restore_and_undo(paths,tmp_path,legacy):
    with closing(ShippingStore(paths['shipping'])) as s:
        a,doc,r,proof,raw=seed(s);saved=sale(s,r)
    before=read(paths['shipping'],Spec(2026));archive=point(paths,tmp_path/'backup',legacy);sha=digest(archive)
    with closing(ShippingStore(paths['shipping'])) as s:s.sales.cancel(saved['id'],saved['revision'],'합성 취소')
    changed=read(paths['shipping'],Spec(2026));assert changed['token']!=before['token']
    undo=restore(paths,archive,legacy=legacy);assert read(paths['shipping'],Spec(2026))['token']==before['token']
    with closing(ShippingStore(paths['shipping'])) as s:assert s.pallets.original(doc['id'],s.pallets.files(doc['id'])[0]['id']).data==raw
    assert digest(archive)==sha;restore(paths,undo);assert read(paths['shipping'],Spec(2026))['token']==changed['token']


@pytest.mark.parametrize('version',[10,11])
@pytest.mark.parametrize('legacy',[False,True])
def test_annual_old_archive_preserves_current_and_rechecks(paths,tmp_path,version,legacy):
    from qa_company import remove_sales_profile_for_legacy,remove_pallet_profile_for_legacy
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        (remove_sales_profile_for_legacy if version==11 else remove_pallet_profile_for_legacy)(s.connection)
        s.connection.execute('PRAGMA user_version='+str(version));s.connection.commit()
    archive=point(paths,tmp_path/'old',legacy)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:a,doc,r,proof,raw=seed(s);saved=sale(s,r)
    restore(paths,archive,legacy=legacy);report=read(paths['shipping'],Spec(2026))
    assert any(r['id']==saved['id'] and r['warning'] for r in report['rows'])
    assert any(g['amount']=='900000' for g in report['groups'])
    if version==10:
        pallets=read(paths['shipping'],Spec(2026,kind='aj',basis='sent'))
        assert any(r['id']==doc['id'] and not r['actual_valid'] for r in pallets['rows'])
        assert all(g['amount'] is None for g in pallets['groups'])
