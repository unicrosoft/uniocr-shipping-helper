"""Monthly reporting remains read-only across old/full backups and recovery."""
from contextlib import closing
import pytest
from shipping_store import ShippingStore
from monthly_closing_data import Spec,read
from test_sales_backup import sale,point
from test_pallet_backup import seed
from workspace_backup.restore import restore
from daily_backup import digest


SPEC=Spec('2026-11-01','2026-11-30')


@pytest.mark.parametrize('legacy',[False,True])
def test_report_actual_backup_restore_and_return(paths,tmp_path,legacy):
    with closing(ShippingStore(paths['shipping'])) as s:
        a,doc,r,proof,raw=seed(s);saved=sale(s,r)
    before=read(paths['shipping'],SPEC);archive=point(paths,tmp_path/'backup',legacy);checksum=digest(archive)
    with closing(ShippingStore(paths['shipping'])) as s:
        s.sales.cancel(saved['id'],saved['revision'],'합성 취소')
        s.pallets.cancel_document(doc['id'],doc['revision'],why='합성 취소')
    changed=read(paths['shipping'],SPEC);assert changed['token']!=before['token']
    undo=restore(paths,archive,legacy=legacy)
    restored=read(paths['shipping'],SPEC);assert restored['token']==before['token']
    with closing(ShippingStore(paths['shipping'])) as s:
        assert s.pallets.original(doc['id'],s.pallets.files(doc['id'])[0]['id']).data==raw
        assert s.connection.execute('PRAGMA user_version').fetchone()[0]==13
    assert digest(archive)==checksum
    restore(paths,undo);assert read(paths['shipping'],SPEC)['token']==changed['token']


@pytest.mark.parametrize('version',[10,11])
@pytest.mark.parametrize('legacy',[False,True])
def test_old_backup_keeps_current_sales_and_marks_links(paths,tmp_path,version,legacy):
    from qa_company import remove_sales_profile_for_legacy,remove_pallet_profile_for_legacy
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        (remove_sales_profile_for_legacy if version==11 else remove_pallet_profile_for_legacy)(s.connection)
        s.connection.execute('PRAGMA user_version='+str(version));s.connection.commit()
    archive=point(paths,tmp_path/'old',legacy)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        a,doc,r,proof,raw=seed(s);saved=sale(s,r)
    restore(paths,archive,legacy=legacy);report=read(paths['shipping'],SPEC)
    assert any(r['id']==saved['id'] and r['warning'] for r in report['sales'])
    assert any(g['amount']=='900000' for g in report['totals']['sales'])
    if version==10:
        assert any(r['id']==doc['id'] and not r['actual_valid'] for r in report['aj'])
        assert not report['totals']['aj']
