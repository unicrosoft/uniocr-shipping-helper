"""Lazy format2 transition preserves exact old entries/history and blocks on failure."""
from contextlib import closing
from pathlib import Path
import json,sqlite3,subprocess,sys
import pytest
from uni_data.drafts import DraftStore,DraftError,validate_file,draft_path
from uni_data.drafts.migration import contents,file_hash


def old_data(s):
    row=s.save('shipment',{'raw':'  합성 원문  '},basis={'record':None},title='기존 사본')
    row=s.save('shipment',{'raw':'  합성 수정 원문  '},basis={'record':None},identifier=row['id'],revision=row['revision'])
    other=s.save('kpp',{'quantity':'12?'},basis={'record':None})
    pending=s.transition(other['id'],other['revision'],'pending')
    s.connection.execute('UPDATE draft_entries SET needs_recheck=1 WHERE id=?',(row['id'],));s.connection.commit()
    return row,pending


def test_new_types_migrate_only_on_save_and_keep_old_entries_history(tmp_path):
    owner=tmp_path/'s.db'
    with closing(DraftStore(owner,'shipping')) as s:
        old_data(s);old=s.all_entries(include_applied=True);fingerprint=contents(s.connection)
        assert not s.listing('place_form') and validate_file(s.path)['version']==1
        before=s.connection.serialize();s.all_entries();assert s.connection.serialize()==before and not (s.path.parent/'before-format2').exists()
        row=s.save('place_form',{'form_version':1,'values':{'address':'  합성 연결 전  '}},basis={'record':None})
        assert validate_file(s.path)['version']==2 and s.migration_backup
        copy=s.migration_backup/'drafts.sqlite3';manifest=json.loads((s.migration_backup/'manifest.json').read_text(encoding='utf8'))
        assert manifest['sha256']==file_hash(copy) and manifest['size']==copy.stat().st_size
        with closing(sqlite3.connect(copy)) as c:assert contents(c)==fingerprint
        assert validate_file(copy)['version']==1
        assert [r for r in s.all_entries(include_applied=True) if r['kind']!='place_form']==old
        n=len(list((s.path.parent/'before-format2').iterdir()))
        s.save('price_form',{'text':'0원'},basis={'record':None})
        assert len(list((s.path.parent/'before-format2').iterdir()))==n
    with closing(DraftStore(owner,'shipping',create=False)) as s:assert s.get(row['id'])==row


@pytest.mark.parametrize('fault',['backup','publication','entry'])
def test_failed_transition_or_entry_keeps_old_format_and_data(tmp_path,monkeypatch,fault):
    import uni_data.drafts.migration as migration
    with closing(DraftStore(tmp_path/'s.db','shipping')) as s:
        old_data(s)
        if fault=='entry':s.connection.execute("CREATE TRIGGER reject_new BEFORE INSERT ON draft_history BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
        before=s.connection.serialize()
        def fail(*a,**kw):raise OSError('synthetic backup failure')
        if fault=='publication':monkeypatch.setattr(migration.os,'rename',fail)
        elif fault=='backup':monkeypatch.setattr(migration,'file_hash',fail)
        with pytest.raises(DraftError):s.save('place_form',{'address':'합성'},basis={'record':None})
        assert s.connection.serialize()==before and validate_file(s.path)['version']==1
        assert not s.listing('place_form')


def test_other_roles_and_unknown_formats_remain_strict(tmp_path):
    for role,kind in [('journal','todo'),('calendar','event')]:
        with closing(DraftStore(tmp_path/(role+'.db'),role)) as s:
            s.save(kind,{'text':'합성'},basis={'record':None});before=s.connection.serialize()
            with pytest.raises(DraftError):s.save('place_form',{'text':'합성'},basis={'record':None})
            assert s.connection.serialize()==before and validate_file(s.path)['version']==1
    with closing(DraftStore(tmp_path/'shipping.db','shipping')) as s:
        s.save('price_form',{'text':'합성'},basis={'record':None})
        with pytest.raises(DraftError):s.save('unknown',{'text':'합성'},basis={'record':None})
        s.connection.execute('PRAGMA user_version=99')
        with pytest.raises(DraftError):validate_file(s.path)


def test_external_writer_prevents_transition(tmp_path):
    with closing(DraftStore(tmp_path/'s.db','shipping')) as s:
        old_data(s);before=s.connection.serialize()
        with closing(sqlite3.connect(s.path)) as writer:
            writer.execute('BEGIN IMMEDIATE')
            with pytest.raises(DraftError):s.save('price_form',{'text':'합성'},basis={'record':None})
            writer.rollback()
        assert s.connection.serialize()==before and validate_file(s.path)['version']==1


def test_process_exit_before_commit_rolls_back_transition_and_keeps_verified_backup(tmp_path):
    import uni_data.drafts.store as module
    owner=tmp_path/'s.db'
    with closing(DraftStore(owner,'shipping')) as s:old_data(s);before=contents(s.connection);path=s.path
    code="""
import sys,os
sys.path.insert(0,sys.argv[1])
from uni_data.drafts import DraftStore
import uni_data.drafts.migration as migration
real=migration.upgrade_reserved
def stop(store):
    real(store)
    os._exit(77)
migration.upgrade_reserved=stop
s=DraftStore(sys.argv[2],'shipping',create=False)
s.save('place_form',{'text':'synthetic'},basis={'record':None})
"""
    p=subprocess.run([sys.executable,'-c',code,str(Path(module.__file__).parents[2]),str(owner)],timeout=20,capture_output=True)
    assert p.returncode==77,p.stderr.decode(errors='replace')
    with closing(DraftStore(owner,'shipping',create=False)) as s:assert contents(s.connection)==before and validate_file(path)['version']==1
    copies=list((path.parent/'before-format2').glob('*/drafts.sqlite3'));assert copies and all(validate_file(p)['version']==1 for p in copies)
