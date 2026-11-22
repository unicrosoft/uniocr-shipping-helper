"""Synthetic XLSX and GUI lifecycle; explicit test-only DB paths."""
from contextlib import closing
from io import BytesIO
from threading import Event
from zipfile import ZipFile

import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from shipping_store import ShippingStore, ShippingError
from uni_data.catalog_data import PRODUCT_FIELDS
from catalog_xlsx import read, decode, candidate, commit
from catalog_ui import CatalogEditor, CatalogPage, ReferenceHub
from reference_ui import ReferencePage


@pytest.fixture(scope='module')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def workbook(tmp_path):
    from openpyxl import Workbook
    book=Workbook();sheet=book.active;sheet.title='합성 제품'
    sheet.append(['제품명','규격','박스당 수량','적재']);sheet.append(['합성 A','긴 규격',500,72])
    sheet.append(['합성 B',None,'=1+1',None]);sheet.append(['합계',None,500,None])
    sheet.merge_cells('B4:C4');book.create_sheet('빈 시트')
    path=tmp_path/'synthetic.xlsx';book.save(path);return path


def decision(doc,row=2):
    mapping={'name':0,'spec':1,'box_units':2,'loading':3}
    return dict(kind='products',sheet=0,row=row,mapping=mapping,identifier=None,revision=0,state='ready',active=True,
                values=dict.fromkeys(PRODUCT_FIELDS,'')|candidate(doc,0,row,mapping,'products'),expected=None)


def test_xlsx_preserves_formula_blank_merged_coordinates_and_source(tmp_path):
    path=workbook(tmp_path);before=path.read_bytes();doc=read(path)
    assert doc.source==before and path.read_bytes()==before and len(doc.sheets)==2
    sheet=doc.sheets[0];assert sheet.merged==('B4:C4',)
    assert sheet.rows[2][2].text=='=1+1' and sheet.rows[2][2].kind=='f'
    assert sheet.rows[2][1].text=='' and sheet.rows[2][1].coordinate=='B3'
    assert candidate(doc,0,4,{'name':0},'products')['name']=='합계'
    with pytest.raises(ShippingError,match='수식'):decision(doc,3)


def test_commit_atomic_duplicate_partial_cancel_and_reopen(tmp_path):
    doc=read(workbook(tmp_path));path=tmp_path/'s.db'
    with closing(ShippingStore(path)) as s:
        assert s.catalog.list('products')==[] # Reading/reviewing never saves.
        d=decision(doc);bad=decision(doc,4);bad['values']['loading']='미정'
        with pytest.raises(ShippingError):commit(s,doc,[d,bad])
        assert s.catalog.list('products')==[] and s.connection.execute('SELECT count(*) FROM catalog_imports').fetchone()[0]==0
        p=commit(s,doc,[d])[0]
        assert p['box_units']=='500' and p['loading']=='72'
        with pytest.raises(ShippingError,match='이미 반영'):commit(s,doc,[d])
        assert len(s.catalog.list('products'))==1
        assert s.connection.execute('SELECT source FROM catalog_imports').fetchone()[0]==doc.source
    with closing(ShippingStore(path)) as s:
        assert s.catalog.get('products',p['id'])==p


def test_update_is_explicit_and_stale_target_rolls_back(tmp_path):
    doc=read(workbook(tmp_path))
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        p=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(name='원래',memo='보존'))
        d=decision(doc);d.update(identifier=p['id'],revision=1)
        d['values']['memo']='보존'
        s.catalog.save('products',{f:p[f] for f in PRODUCT_FIELDS}|dict(memo='다른 창 수정'),identifier=p['id'],revision=1)
        with pytest.raises(ShippingError,match='다른 창'):commit(s,doc,[d])
        assert s.catalog.get('products',p['id'])['memo']=='다른 창 수정'


def test_unsupported_cancel_limits_and_malformed_xml(tmp_path,monkeypatch):
    path=workbook(tmp_path);stop=Event();stop.set()
    with pytest.raises(ShippingError,match='취소'):read(path,stop)
    with pytest.raises(ShippingError):read(path.with_suffix('.xls'))
    import catalog_xlsx
    monkeypatch.setattr(catalog_xlsx,'MAX_ROWS',2)
    with pytest.raises(ShippingError,match='한계'):read(path)
    out=BytesIO()
    with ZipFile(out,'w') as z:z.writestr('xl/test.xml','<!DOCTYPE foo [<!ENTITY a "a">]><foo>&a;</foo>')
    with pytest.raises(ShippingError):decode(out.getvalue(),'bad.xlsx')


def test_product_editor_save_dirty_cancel_failure_and_reopen(qapp,tmp_path,monkeypatch):
    import catalog_ui
    path=tmp_path/'s.db'
    with closing(ShippingStore(path)) as s:
        editor=CatalogEditor(s,'products');editor.show();editor.inputs['name'].setText('합성 제품')
        editor.inputs['loading'].setText('12x6');editor.save()
        assert editor.saved is None and editor.inputs['loading'].text()=='12x6'
        monkeypatch.setattr(catalog_ui,'confirm',lambda *a:False);editor.reject();assert editor.isVisible()
        editor.inputs['loading'].setText('72');editor.inputs['memo'].setText('원문 메모');editor.save()
        assert editor.saved['loading']=='72' and not editor.isVisible()
        p=editor.saved
        editor=CatalogEditor(s,'products',p);editor.inputs['spec'].setText('변경');editor.show()
        original=s.catalog.__class__.save
        monkeypatch.setattr(s.catalog.__class__,'save',lambda *a,**k:(_ for _ in ()).throw(ShippingError('합성 쓰기 실패')))
        editor.save();assert editor.isVisible() and editor.inputs['spec'].text()=='변경'
        assert s.catalog.get('products',p['id'])['spec']==''
        monkeypatch.setattr(s.catalog.__class__,'save',original);editor.save();p=editor.saved
    with closing(ShippingStore(path)) as s:assert s.catalog.get('products',p['id'])['spec']=='변경'


def test_hub_input_veto_and_page_search(qapp,tmp_path,monkeypatch):
    import catalog_ui
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        for name in ('합성 A','합성 B'):
            s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(name=name))
        page=CatalogPage(s);hub=ReferenceHub(ReferencePage(s),page);hub.resize(1280,800);hub.show();hub.tabs.setCurrentIndex(1)
        page.query.setText('합성 B');assert len(page.rows)==1 and page.rows[0]['name']=='합성 B'
        page.editor=CatalogEditor(s,'products',parent=page);page.editor.inputs['name'].setText('미저장');page.editor.show()
        monkeypatch.setattr(catalog_ui,'confirm',lambda *a:False);hub.tabs.setCurrentIndex(0)
        assert hub.stack.currentIndex()==1 and not hub.may_leave()
        monkeypatch.setattr(catalog_ui,'confirm',lambda *a:True);assert hub.may_leave()
        page.editor=None;hub.close()


def test_import_review_buttons_do_not_save(qapp,tmp_path):
    from catalog_import_ui import ImportDialog
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ImportDialog(s);d.loaded(read(workbook(tmp_path)),'');d.show();qapp.processEvents()
        d.table.setCurrentCell(0,1);assert not d.review_button.isEnabled() and not d.apply_button.isEnabled()
        d.mappings['name'].setCurrentIndex(d.mappings['name'].findData(0))
        d.table.setCurrentCell(0,1);assert d.review_button.isEnabled() and not d.apply_button.isEnabled()
        assert s.catalog.list('products')==[];d.reject()


def test_checkbox_click_keyboard_and_dirty_mapping_veto(qapp,tmp_path,monkeypatch):
    import catalog_import_ui
    from catalog_import_ui import ImportDialog
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ImportDialog(s);d.loaded(read(workbook(tmp_path)),'');d.resize(1400,850);d.show();qapp.processEvents()
        assert d.property('uniDesignDialogRoot') is True
        mapping=d.mappings['name'];mapping.setCurrentIndex(mapping.findData(0))
        doc=d.document;decision_row=decision(doc);d.decisions[2]=decision_row
        item=d.checks[2];item.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsSelectable|Qt.ItemFlag.ItemIsUserCheckable)
        # Clicking another column only selects; first-column checkbox is separate.
        QTest.mouseClick(d.table.viewport(),Qt.MouseButton.LeftButton,pos=d.table.visualItemRect(d.table.item(0,1)).center())
        assert item.checkState()==Qt.CheckState.Unchecked
        QTest.mouseClick(d.table.viewport(),Qt.MouseButton.LeftButton,pos=d.table.visualItemRect(item).center())
        assert item.checkState()==Qt.CheckState.Checked and d.apply_button.isEnabled()
        assert d.table.currentColumn()==0
        d.activateWindow();d.table.setFocus();qapp.processEvents();assert d.table.hasFocus()
        QTest.keyClick(d.table,Qt.Key.Key_Space);assert item.checkState()==Qt.CheckState.Unchecked
        monkeypatch.setattr(catalog_import_ui,'confirm',lambda *a:False)
        mapping.setCurrentIndex(mapping.findData(1));assert mapping.currentData()==0 and d.decisions[2]==decision_row
        d.reject();assert d.isVisible()
        monkeypatch.setattr(catalog_import_ui,'confirm',lambda *a:True);d.reject()
        assert s.catalog.list('products')==[]


def test_numeric_xml_precision_is_preserved_before_decimal_storage(tmp_path):
    path=workbook(tmp_path);source=BytesIO()
    with ZipFile(path) as z, ZipFile(source,'w') as output:
        for name in z.namelist():
            data=z.read(name)
            if name=='xl/worksheets/sheet1.xml':data=data.replace(b'<v>500</v>',b'<v>123456789012345.125</v>')
            output.writestr(name,data)
    doc=decode(source.getvalue(),'numeric.xlsx')
    assert candidate(doc,0,2,{'amount':2},'prices')['amount']=='123456789012345.125'


def test_long_imported_value_is_not_silently_cut_by_line_edit(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        long='긴 원문 '*9000
        d=CatalogEditor(s,'products',seed={'name':'합성','memo':long},review=True)
        assert d.inputs['memo'].text()==long and d.value()==d.initial
        d.save();assert d.saved['values']['memo']==long
