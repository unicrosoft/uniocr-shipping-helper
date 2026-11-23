"""Read-only ledger stays inside existing full and legacy backup boundaries."""
from contextlib import closing
import pytest
from shipping_store import ShippingStore
from customer_ledger_data import Spec,read
from test_sales_backup import sale,point
from test_pallet_backup import seed
from workspace_backup.restore import restore
from daily_backup import digest


@pytest.mark.parametrize('legacy',[False,True])
def test_customer_ledger_restore_and_undo(paths,tmp_path,legacy):
    with closing(ShippingStore(paths['shipping'])) as s:
        a,doc,r,proof,raw=seed(s);saved=sale(s,r)
    spec=Spec('2026-11-01','2026-11-30');before=read(paths['shipping'],spec)
    archive=point(paths,tmp_path/'backup',legacy);sha=digest(archive)
    with closing(ShippingStore(paths['shipping'])) as s:s.sales.cancel(saved['id'],saved['revision'],'합성 취소')
    changed=read(paths['shipping'],spec);assert changed['token']!=before['token']
    undo=restore(paths,archive,legacy=legacy);assert read(paths['shipping'],spec)['token']==before['token']
    with closing(ShippingStore(paths['shipping'])) as s:assert s.pallets.original(doc['id'],s.pallets.files(doc['id'])[0]['id']).data==raw
    assert digest(archive)==sha;restore(paths,undo);assert read(paths['shipping'],spec)['token']==changed['token']


@pytest.mark.parametrize('version',[10,11])
@pytest.mark.parametrize('legacy',[False,True])
def test_old_backup_keeps_current_sales_and_link_warning(paths,tmp_path,version,legacy):
    from qa_company import remove_sales_profile_for_legacy,remove_pallet_profile_for_legacy
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        (remove_sales_profile_for_legacy if version==11 else remove_pallet_profile_for_legacy)(s.connection)
        s.connection.execute('PRAGMA user_version='+str(version));s.connection.commit()
    archive=point(paths,tmp_path/'old',legacy)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:a,doc,r,proof,raw=seed(s);saved=sale(s,r)
    restore(paths,archive,legacy=legacy);report=read(paths['shipping'],Spec('2026-11-01','2026-11-30'))
    rows=[r for g in report['groups'] for r in g['rows']]
    assert any(r['id']==saved['id'] and r['warning'] and r['final']=='900000' for r in rows)
