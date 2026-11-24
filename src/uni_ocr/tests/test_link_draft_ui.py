"""Unlinked input is a separate copy; original tables and validation stay intact."""
from contextlib import closing
from copy import deepcopy
import pytest
from PySide6.QtCore import Qt,QPoint,QRect
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtTest import QTest
from shipping_store import ShippingStore
from reference_ui import ReferenceEditor
from catalog_ui import CatalogEditor
from uni_data.drafts import DraftStore,draft_path,validate_file,DraftError
from work_draft_manager import DraftManager
from test_draft_manager import drive_dialog


@pytest.fixture(scope='module')
def app():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def editor(s,kind,record=None):return ReferenceEditor(s,'places',record) if kind=='place_form' else CatalogEditor(s,'prices',record)
def dispose(app,*widgets):
    for w in widgets:w.hide();w.deleteLater()
    app.processEvents()
def type_partial(d,kind):
    if kind=='place_form':
        for k,v in dict(address='  합성 긴 주소\n원문  ',contact='합성 담당',phone='000-0000',memo='  연결 전 메모  ').items():d.inputs[k].setText(v)
    else:d.inputs['amount'].setText('0');d.inputs['note'].setText('  합성 근거 <원문>  ')
def parents(s):
    from test_required_entry_forms import customer
    from uni_data.catalog_data import PRODUCT_FIELDS
    c=customer(s);p=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|{'name':'합성 제품'},state='ready');return c,p
def select_parents(d,kind,c,p):
    d.inputs['customer_id'].setCurrentIndex(d.inputs['customer_id'].findData(c['id']))
    if kind=='price_form':d.inputs['product_id'].setCurrentIndex(d.inputs['product_id'].findData(p['id']))


@pytest.mark.parametrize('kind',['place_form','price_form'])
def test_unlinked_save_reopens_then_posts_with_existing_validation(app,tmp_path,kind):
    path=tmp_path/'synthetic.db'
    with closing(ShippingStore(path)) as s:
        d=editor(s,kind);assert not d.save_button.isEnabled() and not draft_path(s.path,'shipping').exists()
        before=s.connection.serialize();type_partial(d,kind);expected=d.draft_session.capture();d.show();app.processEvents()
        assert d.save_button.text()=='임시 저장';QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
        row=deepcopy(d.draft_session.current);assert row and d.saved is None and d.isVisible() and s.connection.serialize()==before
        assert validate_file(draft_path(s.path,'shipping'))['version']==2
        dispose(app,d)
    with closing(ShippingStore(path)) as s:
        c,p=parents(s);d=editor(s,kind);assert d.draft_session.apply(row) and d.draft_session.capture()==expected
        assert not d.inputs['customer_id'].currentData()
        select_parents(d,kind,c,p);assert d.save_button.text()=='저장'
        d.save();r=d.saved;assert r and not d.isVisible()
        with closing(DraftStore(s.path,'shipping')) as ds:assert ds.get(row['id'])['state']=='applied' and ds.get(row['id'])['result_ref']==r['id']
        dispose(app,d)
    with closing(ShippingStore(path)) as s:
        r=s.references.get('places',r['id']) if kind=='place_form' else s.catalog.get('prices',r['id'])
        assert r['state']=='ready'
        if kind=='place_form':assert r['name']=='' and r['memo']=='  연결 전 메모  '
        else:assert r['amount']=='0' and r['note']=='  합성 근거 <원문>  '
        assert not s.list() and not s.movements.list()


@pytest.mark.parametrize('kind',['place_form','price_form'])
def test_global_list_resumes_current_copy_without_creating_a_master_record(app,tmp_path,kind):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=editor(s,kind);type_partial(d,kind);d.save();row=d.draft_session.current;dispose(app,d)
        host=QWidget();manager=DraftManager(host,s);items,errors=manager.index.collect()
        assert not errors;item=next(i for i in items if i.kind==kind);assert item.record==row
        before=s.connection.serialize()
        def inspect(d):
            assert d.draft_session.current==row and not d.inputs['customer_id'].currentData();d.reject()
        drive_dialog(app,manager,inspect,lambda:manager.resume(item,host))
        assert s.connection.serialize()==before;dispose(app,host)


def test_price_selection_revision_is_not_silently_renewed_on_restore(app,tmp_path):
    from uni_data.reference_data import MASTER_FIELDS
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c,p=parents(s);d=editor(s,'price_form');d.inputs['customer_id'].setCurrentIndex(d.inputs['customer_id'].findData(c['id']));type_partial(d,'price_form');d.save();row=d.draft_session.current;dispose(app,d)
        c=s.references.save('customers',{k:c[k] for k in MASTER_FIELDS['customers']}|{'memo':'합성 변경'},identifier=c['id'],revision=c['revision'],state='ready')
        d=editor(s,'price_form');d.draft_session.apply(row);d.inputs['product_id'].setCurrentIndex(d.inputs['product_id'].findData(p['id']))
        before=s.connection.serialize();d.save();assert d.saved is None and s.connection.serialize()==before and '변경' in d.notice.text()
        with closing(DraftStore(s.path,'shipping')) as ds:assert ds.get(row['id'])['state']=='draft'
        # Qt emits activated only for an explicit user choice; programmatic
        # restore/currentIndexChanged above must not count as re-confirmation.
        d.inputs['customer_id'].activated.emit(d.inputs['customer_id'].currentIndex())
        d.save();assert d.saved and d.saved['amount']=='0';dispose(app,d)


def test_existing_place_copy_keeps_original_and_history_then_updates_same_id(app,tmp_path):
    from uni_data.reference_data import MASTER_FIELDS
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c,_=parents(s);r=s.references.save('places',dict.fromkeys(MASTER_FIELDS['places'],'')|dict(customer_id=c['id'],address='합성 원주소',contact='담당',phone='000'),state='ready')
        history=s.references.history('places',r['id']);d=editor(s,'place_form',r);d.inputs['phone'].clear();d.inputs['memo'].setText('합성 보완 중');d.draft_session.save();row=d.draft_session.current
        assert s.references.get('places',r['id'])==r and s.references.history('places',r['id'])==history;dispose(app,d)
        d=editor(s,'place_form',s.references.get('places',r['id']));d.draft_session.apply(row);d.inputs['phone'].setText('111');d.save()
        assert d.saved['id']==r['id'] and d.saved['revision']==r['revision']+1 and s.references.history('places',r['id'])[:len(history)]==history
        dispose(app,d)


@pytest.mark.parametrize('kind',['place_form','price_form'])
def test_migration_backup_failure_never_claims_saved_or_changes_input(app,tmp_path,monkeypatch,kind):
    import uni_data.drafts.migration as migration
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=editor(s,kind);type_partial(d,kind);expected=d.value();before=s.connection.serialize()
        with monkeypatch.context() as m:
            def fail(*a):raise OSError('synthetic backup failure')
            m.setattr(migration,'file_hash',fail);d.save()
        assert d.draft_session.current is None and d.saved is None and d.value()==expected and s.connection.serialize()==before
        assert '못' in d.notice.text() and validate_file(draft_path(s.path,'shipping'))['version']==1
        d.save();assert d.draft_session.current;dispose(app,d)


def test_xlsx_review_does_not_become_a_posted_record_or_working_copy(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=CatalogEditor(s,'prices',review=True);d.inputs['note'].setText('합성 미연결 행');d.save()
        assert not hasattr(d,'draft_session') and d.saved is None and not draft_path(s.path,'shipping').exists();dispose(app,d)


def test_invalid_price_remains_copy_until_existing_format_validation_passes(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c,p=parents(s);d=editor(s,'price_form');d.inputs['amount'].setText('1O');d.save();row=d.draft_session.current
        assert row and d.saved is None;select_parents(d,'price_form',c,p);d.save()
        assert d.saved is None and not s.catalog.list('prices')
        with closing(DraftStore(s.path,'shipping')) as ds:assert ds.get(row['id'])['state']=='draft'
        d.inputs['amount'].setText('10');d.save();assert d.saved['amount']=='10';dispose(app,d)


def test_selected_customer_keeps_existing_partial_master_save_without_conversion(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c,_=parents(s);d=ReferenceEditor(s,'places',customer_id=c['id']);d.inputs['memo'].setText('합성 기존 임시 자료');d.save()
        assert d.saved and d.saved['state']=='draft' and d.saved['customer_id']==c['id']
        assert not draft_path(s.path,'shipping').exists();dispose(app,d)


@pytest.mark.parametrize('kind',['place_form','price_form'])
def test_corrupt_copy_does_not_replace_current_input(app,tmp_path,kind):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=editor(s,kind);type_partial(d,kind);d.save();row=deepcopy(d.draft_session.current)
        row['payload']['values']['active']='invalid'
        with closing(DraftStore(s.path,'shipping')) as ds:
            row=ds.save(kind,row['payload'],basis=row['basis'],identifier=row['id'],revision=row['revision'])
        control=d.inputs['memo' if kind=='place_form' else 'note'];control.setText('현재 입력 유지');before=d.value()
        with pytest.raises(DraftError):d.draft_session.apply(row)
        assert d.value()==before;dispose(app,d)


@pytest.mark.parametrize('kind',['place_form','price_form'])
def test_native_small_window_fixed_actions_and_copy_hint(app,tmp_path,monkeypatch,kind):
    import traceback,json
    import uni_data.drafts.migration as migration
    errors=[];real=migration.upgrade_reserved
    def observed(store):
        try:return real(store)
        except Exception:
            errors.append(traceback.format_exc());raise
    monkeypatch.setattr(migration,'upgrade_reserved',observed)
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=editor(s,kind);type_partial(d,kind);area=d.screen().availableGeometry()
        d.resize(min(760,area.width()-48),min(680,area.height()-48));d.move(area.topLeft()+QPoint(16,16));d.show();app.processEvents()
        try:
            for w in (d.save_button,d.draft_session.button,d.link_drafts.hint):
                assert w.isVisible() and d.rect().contains(QRect(w.mapTo(d,QPoint()),w.size()))
            if app.platformName()=='windows':assert area.contains(d.frameGeometry())
            assert d.grab().save(str(tmp_path/(kind+'-before-link.png')))
            QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
            (tmp_path/'save-diagnostics.json').write_text(json.dumps(dict(message=d.notice.text(),errors=errors,enabled=d.save_button.isEnabled()),ensure_ascii=False,indent=2),encoding='utf8')
            assert d.draft_session.current and d.isVisible() and not d.saved,(d.notice.text(),errors)
        finally:dispose(app,d)
