"""DB11 AJ/KPP data survives legacy/full backups and interrupted restoration."""
from contextlib import closing
from copy import deepcopy
from io import BytesIO
import hashlib,sqlite3
import pytest
from PIL import Image
from shipping_store import ShippingStore,Shipment,Item,ShippingError
from uni_data.reference_data import MASTER_FIELDS
from uni_data.proof_files import ProofFile
from uni_data import proof_storage,proof_review
from daily_backup import DailyBackups,digest,validate_database
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore
from test_workspace import dumps


def seed(s):
    c=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 파레트 고객',business_number='0000000000'),state='ready')
    pl=s.references.save('places',dict.fromkeys(MASTER_FIELDS['places'],'')|dict(customer_id=c['id'],address='합성 시험로 1',contact='합성 담당',phone='000-0000'),state='ready')
    r=Shipment(customer=c['name'],shipping_company='jiwoo',items=[Item('합성 품목','864','박스')])
    r.reference=s.references.select(r,customer_id=c['id'],place_id=pl['id']);r=s.save(r)
    out=BytesIO();Image.new('RGB',(50,50),'white').save(out,format='PNG');raw=out.getvalue();f=ProofFile('합성 AJ.png','image/png',raw,hashlib.sha256(raw).hexdigest())
    proof=proof_storage.add(s,r,'pallet_slip',[f])[0];snapshot=s.pallets.capture_source(r.id,proof)
    a=s.pallets.create_account('jiwoo',c['id'],pl['id'],'KPP','1100')
    opening=s.pallets.save_entry(a['id'],'opening','2026-11-01','10',source=snapshot)
    d=s.pallets.save_document(dict(number='AJ 1',pallet_type='아주',sent_day='2026-11-22',quantity='12',direction='출고',sender='합성 발송',destination='합성 수신'),company_id='jiwoo',state='ready',source=snapshot)
    d=s.pallets.confirm_document(d['id'],1,'12');d=s.pallets.confirm_document(d['id'],2,'12',actual=True,effective_day='2026-11-22',note='실물 확인')
    return a,d,r,proof,raw


@pytest.mark.parametrize('legacy',[False,True])
def test_pallet_full_legacy_backup_restore_and_undo(paths,tmp_path,legacy):
    with closing(ShippingStore(paths['shipping'])) as s:a,d,r,proof,raw=seed(s)
    before=dumps(paths)
    service=DailyBackups(paths['shipping'],tmp_path/'backups') if legacy else WorkspaceBackups(paths,tmp_path/'backups')
    point=(service.manual(paths['settings'].read_bytes()) if legacy else service.create(paths['settings'].read_bytes(),purpose='manual'))['path'];checksum=digest(point)
    with closing(ShippingStore(paths['shipping'])) as s:s.pallets.save_entry(a['id'],'return','2026-11-23','3');proof_storage.trash(s,s.get(r.id),proof,1)
    changed=dumps(paths);undo=restore(paths,point,legacy=legacy)
    assert dumps(paths)['shipping']==before['shipping']
    with closing(ShippingStore(paths['shipping'])) as s:
        assert s.pallets.document(d['id'])==d and s.pallets.project(a['id'])['balance']==10
        for f in s.pallets.files(d['id']):assert s.pallets.original(d['id'],f['id']).data==raw
    assert digest(point)==checksum
    restore(paths,undo);assert dumps(paths)['shipping']==changed['shipping']


@pytest.mark.parametrize('legacy',[False,True])
def test_old10_retains_current_pallets_and_marks_missing_links(paths,tmp_path,legacy):
    from qa_company import remove_pallet_profile_for_legacy
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        remove_pallet_profile_for_legacy(s.connection);s.connection.execute('PRAGMA user_version=10');s.connection.commit()
        old_shipments=[r['id'] for r in s.list()];old_customers=s.references.list('customers')
    service=DailyBackups(paths['shipping'],tmp_path/'old') if legacy else WorkspaceBackups(paths,tmp_path/'old')
    point=(service.manual(paths['settings'].read_bytes()) if legacy else service.create(paths['settings'].read_bytes(),purpose='manual'))['path'];checksum=digest(point)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        a,d,r,proof,raw=seed(s);history=s.pallets.history(d['id']);file=s.pallets.files(d['id'])[0]
    restore(paths,point,legacy=legacy)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        assert s.pallets.document(d['id'])==d and s.pallets.history(d['id'])==history
        assert s.pallets.original(d['id'],file['id']).data==raw
        assert s.pallets.source_health(s.pallets.source(d['id'])) and s.pallets.account_health(a)
        assert s.pallets.project(a['id'])['balance']==10
        assert [r['id'] for r in s.list()]==old_shipments and s.references.list('customers')==old_customers
    assert digest(point)==checksum


def test_partial_failure_rolls_back_all_pallet_records_and_originals(paths,tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s:a,d,_,_,_=seed(s)
    point=WorkspaceBackups(paths,tmp_path/'backups').create(paths['settings'].read_bytes(),purpose='manual')['path']
    with closing(ShippingStore(paths['shipping'])) as s:s.pallets.save_entry(a['id'],'out','2026-11-23','5')
    before={k:digest(p) for k,p in paths.items()}
    def fail(step):
        if step=='journal':raise RuntimeError('synthetic interrupted multi-module restore')
    with pytest.raises(RuntimeError):restore(paths,point,checkpoint=fail)
    assert {k:digest(p) for k,p in paths.items()}==before


def test_bad_original_or_revision_prevents_publishing_backup(paths,tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s:a,d,_,_,_=seed(s)
    # Simulate external corruption, without weakening the running product.
    with sqlite3.connect(paths['shipping']) as c:
        c.execute('DROP TRIGGER pallet_original_immutable');c.execute("UPDATE pallet_files SET original=x'010203'")
        c.execute("CREATE TRIGGER pallet_original_immutable BEFORE UPDATE OF original,sha256,name,media_type ON pallet_files BEGIN SELECT RAISE(ABORT,'Immutable pallet original'); END")
    with pytest.raises(ShippingError,match='무결성'):validate_database(paths['shipping'])
    folder=tmp_path/'failed';service=WorkspaceBackups(paths,folder)
    with pytest.raises(Exception):service.create(paths['settings'].read_bytes(),purpose='manual')
    assert not list(folder.glob('*.zip'))


def test_proof_source_candidate_never_completes_or_rewrites_original(paths):
    from dataclasses import asdict
    with closing(ShippingStore(paths['shipping'])) as s:
        a,d,r,proof,raw=seed(s);before=asdict(s.get(r.id));history=s.history(r.id)
        assert s.pallets.source_health(s.pallets.source(d['id']))==''
        latest=s.get(r.id);latest.memo='관계없는 메모 변경';s.save(latest)
        assert s.pallets.source_health(s.pallets.source(d['id']))==''
        latest=s.get(r.id);latest.items[0].quantity='900';s.save(latest)
        assert '재확인' in s.pallets.source_health(s.pallets.source(d['id']))
        assert s.pallets.document(d['id'])==d and all(t.state=='pending' for t in s.get(r.id).tasks)
        assert proof_storage.load(s,r.id,proof).data==raw


def test_source_metadata_refresh_does_not_decode_originals(paths,monkeypatch):
    with closing(ShippingStore(paths['shipping'])) as s:
        a,d,r,proof,raw=seed(s)
        monkeypatch.setattr(proof_storage,'load',lambda *a,**k:(_ for _ in ()).throw(AssertionError('List must not load original BLOB')))
        snapshot=s.pallets.capture_source(r.id,proof)
        assert not s.pallets.source_health(snapshot)


def test_manual_place_and_trash_require_rechecking_without_losing_pallet_original(paths):
    with closing(ShippingStore(paths['shipping'])) as s:
        a,d,r,proof,raw=seed(s);link=s.pallets.source(d['id']);owned=s.pallets.files(d['id'])[0]
        current=s.get(r.id);current.unloading_place='수기 하차지 변경';current=s.save(current)
        assert '재확인' in s.pallets.source_health(link)
        s.set_trashed(current.id,current.version,True)
        assert '연결 확인 필요' in s.pallets.source_health(link)
        assert s.pallets.original(d['id'],owned['id']).data==raw and s.pallets.project(a['id'])['balance']==10


def test_changed_master_business_identity_requires_rechecking(paths):
    with closing(ShippingStore(paths['shipping'])) as s:
        a,d,r,proof,raw=seed(s);link=s.pallets.source(d['id']);customer=s.references.get('customers',a['customer_id'])
        values={k:customer[k] for k in MASTER_FIELDS['customers']};values['business_number']='1111111111'
        s.references.save('customers',values,identifier=customer['id'],revision=customer['revision'])
        assert '재확인' in s.pallets.source_health(link) and '연결 확인' in s.pallets.account_health(a)
        assert s.pallets.document(d['id'])==d


def test_cancel_after_manual_account_relink_keeps_owned_historical_source(paths):
    with closing(ShippingStore(paths['shipping'])) as s:
        p=s.pallets;a,d,r,proof,raw=seed(s);entry=p.entries(a['id'])[0];link=p.source(entry['id']);file=p.files(entry['id'])[0]
        place=s.references.save('places',dict.fromkeys(MASTER_FIELDS['places'],'')|dict(customer_id=a['customer_id'],address='복원 후 확인한 다른 장소',contact='합성 담당',phone='000-0000'),state='ready')
        p.relink_account(a['id'],a['revision'],'jiwoo',a['customer_id'],place['id'],why='사용자 직접 연결 정정')
        cancelled=p.save_entry(a['id'],entry['kind'],entry['day'],entry['quantity'],identifier=entry['id'],revision=entry['revision'],cancel=True,why='잘못 등록한 기초 취소')
        assert cancelled['state']=='cancelled' and p.source(entry['id'])==link
        assert p.original(entry['id'],file['id']).data==raw and p.document(d['id'])==d
        assert not p.project(a['id'])['confirmed']
