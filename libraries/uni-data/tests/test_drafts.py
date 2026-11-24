from contextlib import closing
from pathlib import Path
import pytest,sqlite3
from uni_data.drafts import DraftStore,DraftError,draft_path,validate_file


def test_owner_overview_includes_all_sources_and_kinds_without_page_limit_or_writes(tmp_path):
    owner=tmp_path/'shipping.sqlite3'
    with closing(DraftStore(owner,'shipping')) as s:
        for i in range(125):s.save('shipment' if i%2 else 'kpp',{'text':str(i)},basis={'record':None},source_ref='original-'+str(i%3),title='합성 '+str(i))
        pending=s.transition(s.all_entries()[0]['id'],1,'pending')
        applied=s.transition(pending['id'],pending['revision'],'applied',result_ref='known-result')
        before=s.connection.serialize()
        rows=s.all_entries();assert len(rows)==124 and all(r['state']!='applied' for r in rows)
        assert {r['kind'] for r in rows}=={'shipment','kpp'} and len({r['source_ref'] for r in rows})==3
        assert len(s.all_entries(include_applied=True))==125 and s.connection.serialize()==before
        assert s.get(applied['id'])['state']=='applied' and not owner.exists()

def test_partial_roundtrip_revisions_and_owner_isolation(tmp_path):
    owner=tmp_path/'shipping.sqlite3'
    with closing(DraftStore(owner,'shipping')) as s:
        r=s.save('shipment',{'customer':'','quantity':'1O','date':''},basis={'version':0},title='합성 작성 중')
        r=s.save('shipment',{'customer':'합성','quantity':'1O','date':''},basis={'version':0},identifier=r['id'],revision=1)
        assert r['revision']==2 and s.connection.execute('SELECT count(*) FROM draft_history').fetchone()[0]==2
        old=r
    with closing(DraftStore(owner,'shipping',create=False)) as s:assert s.get(r['id'])==old
    before=draft_path(owner,'shipping').read_bytes()
    with pytest.raises(DraftError):DraftStore(tmp_path/'other.sqlite3','shipping',path=draft_path(owner,'shipping'))
    assert draft_path(owner,'shipping').read_bytes()==before
    assert not owner.exists()

def test_conflict_failure_and_pending_never_blindly_reapply(tmp_path):
    owner=tmp_path/'calendar.sqlite3'
    with closing(DraftStore(owner,'calendar')) as s:
        r=s.save('event',{'title':'','day':'2026-11-24'},basis={'series':None})
        with pytest.raises(DraftError):s.save('event',{'title':'other'},basis={'series':None},identifier=r['id'],revision=99)
        assert s.get(r['id'])==r
        p=s.transition(r['id'],1,'pending')
        with pytest.raises(DraftError):s.save('event',{'title':'again'},basis={'series':None},identifier=p['id'],revision=p['revision'])
        a=s.transition(p['id'],p['revision'],'applied',result_ref='12');assert a['state']=='applied' and not s.listing('event')

def test_creation_failure_does_not_publish_half_a_database(tmp_path,monkeypatch):
    import uni_data.drafts.store as m
    owner=tmp_path/'journal.sqlite3'
    def fail(*_):raise OSError('synthetic publication failure')
    method='rename' if m.os.name=='nt' else 'link'
    real=getattr(m.os,method);monkeypatch.setattr(m.os,method,fail)
    with pytest.raises(DraftError):DraftStore(owner,'journal')
    assert not draft_path(owner,'journal').exists()
    monkeypatch.setattr(m.os,method,real)
    with closing(DraftStore(owner,'journal')) as s:
        s.connection.execute("CREATE TRIGGER fail_save BEFORE INSERT ON draft_history BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        with pytest.raises(DraftError):s.save('todo',{'text':'합성'},basis={'id':None})
        assert not s.listing('todo')

@pytest.mark.parametrize('payload',[{}, {'x':float('nan')},{'x':b'bytes'},{'x':(1,2)},{1:'key'}])
def test_invalid_payload_does_not_overwrite(tmp_path,payload):
    with closing(DraftStore(tmp_path/'data.sqlite3','journal')) as s:
        with pytest.raises(DraftError):s.save('todo',payload,basis={'id':None})
        assert not s.listing('todo')
