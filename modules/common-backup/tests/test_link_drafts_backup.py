"""Backup2 keeps its envelope and restores draft format1/2 without guessing merges."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json,subprocess,sys
import pytest
import _uni_data_library
from uni_data.drafts import DraftStore,draft_path,validate_file
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore
from workspace_backup.format import expanded
from daily_backup import DailyBackups,restore_pair
from test_draft_backups import legacy_copy


def new_rows(owner):
    from uni_data.reference_data import MASTER_FIELDS
    from uni_data.catalog_data import PRICE_FIELDS
    place=dict.fromkeys(MASTER_FIELDS['places'],'')|{'address':'  합성 주소  '}
    price=dict.fromkeys(PRICE_FIELDS,'')|{'amount':'0','note':'  원문 근거  ','tax':'unknown'}
    with closing(DraftStore(owner,'shipping')) as d:
        a=d.save('place_form',{'form_version':1,'values':{'fields':place,'active':True,'selections':{}}},basis={'record':None},title='합성 장소')
        a=d.save('place_form',a['payload'],basis=a['basis'],identifier=a['id'],revision=a['revision'],title='합성 장소 보완')
        b=d.save('price_form',{'form_version':1,'values':{'fields':price,'active':True,'selections':{'customer_id':0,'product_id':0}}},basis={'record':None},title='합성 단가')
        return [a,b]


def assert_rows(owner,rows):
    with closing(DraftStore(owner,'shipping',create=False)) as d:
        assert validate_file(d.path)['version']==2
        for row in rows:assert d.get(row['id'])==row


def test_integrated_format2_roundtrip_reopens_in_another_process(paths,tmp_path):
    rows=new_rows(paths['shipping']);service=WorkspaceBackups(paths,tmp_path/'backups')
    point=service.create(paths['settings'].read_bytes(),purpose='manual')['path'];assert service.verify(point)['version']==2
    with closing(DraftStore(paths['shipping'],'shipping')) as d:
        row=rows[0];d.save('place_form',{'text':'synthetic after'},basis=row['basis'],identifier=row['id'],revision=row['revision'])
    restore(paths,point);assert_rows(paths['shipping'],rows)
    import uni_data.drafts.store as module
    code="""
import sys,json
sys.path.insert(0,sys.argv[1])
from uni_data.drafts import DraftStore,validate_file
s=DraftStore(sys.argv[2],'shipping',create=False)
print(json.dumps({'version':validate_file(s.path)['version'],'rows':s.all_entries()},ensure_ascii=True))
s.close()
"""
    p=subprocess.run([sys.executable,'-c',code,str(Path(module.__file__).parents[2]),str(paths['shipping'])],capture_output=True,text=True,timeout=20)
    assert p.returncode==0,p.stderr
    result=json.loads(p.stdout);assert result['version']==2 and {r['id']:r for r in result['rows']}=={r['id']:r for r in rows}


def test_old_backup2_restores_format1_and_undo_keeps_new_format2_rows(paths,tmp_path):
    service=WorkspaceBackups(paths,tmp_path/'backups')
    with closing(DraftStore(paths['shipping'],'shipping')) as d:old=d.save('shipment',{'text':'old'},basis={'record':None})
    point=service.create(paths['settings'].read_bytes(),purpose='manual')['path'];rows=new_rows(paths['shipping'])
    recovery=restore(paths,point)
    with closing(DraftStore(paths['shipping'],'shipping')) as d:
        assert validate_file(d.path)['version']==1 and d.get(old['id'])==old and not d.listing('place_form')
    restore(paths,recovery);assert_rows(paths['shipping'],rows)


@pytest.mark.parametrize('standalone',[False,True])
def test_old_backup1_preserves_current_format2_and_marks_recheck(paths,tmp_path,standalone):
    rows=new_rows(paths['shipping']);settings=paths['settings']
    if standalone:
        point=DailyBackups(paths['shipping'],tmp_path/'backups').manual(settings.read_bytes())['path']
    else:point=WorkspaceBackups(paths,tmp_path/'backups').create(settings.read_bytes(),purpose='manual')['path']
    old=legacy_copy(point,tmp_path/'old.zip',workspace=not standalone)
    if standalone:restore_pair(paths['shipping'],settings,old)
    else:restore(paths,old)
    with closing(DraftStore(paths['shipping'],'shipping')) as d:
        assert validate_file(d.path)['version']==2
        for row in rows:
            expected=deepcopy(row);expected['needs_recheck']=1;assert d.get(row['id'])==expected


def test_standalone_format2_real_restore_preserves_values_and_history(paths,tmp_path):
    rows=new_rows(paths['shipping']);settings=paths['settings'];point=DailyBackups(paths['shipping'],tmp_path/'backups').manual(settings.read_bytes())['path']
    with closing(DraftStore(paths['shipping'],'shipping')) as d:
        history=[tuple(r) for r in d.connection.execute('SELECT * FROM draft_history ORDER BY draft_id,revision')]
        row=rows[1];d.save('price_form',{'text':'changed'},basis=row['basis'],identifier=row['id'],revision=row['revision'])
    restore_pair(paths['shipping'],settings,point);assert_rows(paths['shipping'],rows)
    with closing(DraftStore(paths['shipping'],'shipping')) as d:assert [tuple(r) for r in d.connection.execute('SELECT * FROM draft_history ORDER BY draft_id,revision')]==history


@pytest.mark.parametrize('step',['shipping_drafts','validated'])
def test_restore_failure_returns_all_format2_files_to_before_state(paths,tmp_path,step):
    from test_draft_backups import hashes
    rows=new_rows(paths['shipping']);point=WorkspaceBackups(paths,tmp_path/'backups').create(paths['settings'].read_bytes(),purpose='manual')['path']
    with closing(DraftStore(paths['shipping'],'shipping')) as d:
        r=rows[0];d.save('place_form',{'text':'current'},basis=r['basis'],identifier=r['id'],revision=r['revision'])
    before=hashes(paths)
    def fail(name):
        if name==step:raise RuntimeError('synthetic restore interruption')
    with pytest.raises(RuntimeError):restore(paths,point,checkpoint=fail)
    assert hashes(paths)==before
