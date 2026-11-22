"""Opt-in source/frozen catalog workflow in an explicitly isolated workspace."""
from contextlib import closing
from pathlib import Path
from uuid import uuid4
import json
import os
import sys
from PySide6.QtCore import QTimer, Qt, QPoint
from PySide6.QtWidgets import QApplication, QDialog


def run(app,output,phase='create'):
    from module_launcher import run as launch
    from module_verification import install_test_guard, MemoryRun
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from catalog_ui import CatalogEditor
    from catalog_import_ui import ImportDialog
    from shipping_store import ShippingStore, Shipment, Item
    from uni_data.catalog_data import PRODUCT_FIELDS, PRICE_FIELDS
    from uni_data.reference_data import MASTER_FIELDS
    from uni_ui.design import Prompt
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'expected.json').is_file():raise ValueError('Missing owned trial marker')
    install_test_guard(root);checks=[];errors=[];dialogs=[]
    def check(value,name):
        checks.append(dict(name=name,passed=bool(value)))
        if not value:raise AssertionError(name)
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    def observe(c,guard):
        def drive():
            try:
                wait_startup_backup(app,c);check(c.host.menu.select('reference'),'existing reference module opens')
                c.reference_hub.tabs.setCurrentIndex(1);page=c.catalog;s=c.store
                if phase=='create':
                    record=s.save(Shipment(customer='합성 보존 출고',shipping_company='jiwoo',items=[Item('원문 품목','1O','박스')],memo='원문 그대로'))
                    original=s.get(record.id);history=s.history(record.id)
                    editor=CatalogEditor(s,'products',parent=page);dialogs.append(editor);editor.show();app.processEvents()
                    editor.inputs['name'].setText('합성 제품 A');editor.inputs['spec'].setText('6.5온스');editor.inputs['box_units'].setText('1,000')
                    editor.inputs['loading'].setText('72');editor.inputs['loading_note'].setText('합성 원래 적재 메모')
                    editor.state.setCurrentIndex(editor.state.findData('ready'))
                    app.processEvents();check(editor.save_button.mapTo(editor,QPoint(0,0)).y()+editor.save_button.height()<=editor.height(),'editor save remains inside visible client')
                    editor.grab().save(str(root/'product-editor.png'));editor.save_button.click()
                    p=editor.saved;check(p is not None and p['loading']=='72','product editor persists confirmed loading')
                    customer=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 단가 거래처',business_number='0000000000'),state='ready')
                    editor=CatalogEditor(s,'prices',parent=page);dialogs.append(editor);editor.show()
                    for key,value in (('customer_id',customer['id']),('product_id',p['id'])):editor.inputs[key].setCurrentIndex(editor.inputs[key].findData(value))
                    editor.inputs['amount'].setText('12,345.125');editor.state.setCurrentIndex(editor.state.findData('ready'))
                    editor.grab().save(str(root/'price-editor.png'));editor.save_button.click();price=editor.saved
                    check(price is not None and price['amount_decimal']=='12345.125','exact current price and unknown tax persist')
                    from openpyxl import Workbook
                    wb=Workbook();ws=wb.active;ws.title='합성 제품';ws.append(['제품명','규격']);ws.append(['합성 Excel 제품 B','190g 무지']);ws.append(['수식 후보','=1+1']);wb.save(root/'synthetic.xlsx')
                    d=ImportDialog(s,page);dialogs.append(d);d.show();d.start_read(root/'synthetic.xlsx')
                    import time
                    deadline=time.monotonic()+30
                    while d.job is not None and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
                    check(d.document is not None,'XLSX worker read offline')
                    for field,col in (('name',0),('spec',1)):d.mappings[field].setCurrentIndex(d.mappings[field].findData(col))
                    if d.screen().availableGeometry().height()<700:
                        d.mapping_toggle.click();app.processEvents()
                        check(d.mapping_scroll.isHidden() and d.mapping()['name']==0,'user folds mappings without losing selected columns')
                    check(d.table.viewport().height()>=d.table.rowHeight(0),'at least one complete original row remains visible')
                    check(d.apply_button.mapTo(d,QPoint(0,0)).y()+d.apply_button.height()<=d.height(),'import commit remains inside visible client')
                    check(d.height()<=d.screen().availableGeometry().height()-24,'import dialog fits available screen height')
                    d.table.setCurrentCell(0,1)
                    def choose_target():
                        modal=QApplication.activeModalWidget()
                        if modal is None:errors.append('Target dialog missing');return
                        modal.accept();QTimer.singleShot(0,review_row)
                    def review_row():
                        modal=QApplication.activeModalWidget()
                        if isinstance(modal,CatalogEditor):modal.state.setCurrentIndex(modal.state.findData('ready'));modal.save_button.click()
                        else:errors.append('Row editor missing')
                    QTimer.singleShot(0,choose_target);d.review()
                    check(2 in d.decisions and len(s.catalog.list('products'))==1,'row review alone does not save')
                    d.checks[2].setCheckState(Qt.CheckState.Checked);d.grab().save(str(root/'xlsx-reviewed.png'))
                    def accept_prompt():
                        modal=QApplication.activeModalWidget()
                        if isinstance(modal,Prompt):modal.buttons['confirm'].click()
                        else:errors.append('Commit prompt missing')
                    QTimer.singleShot(0,accept_prompt);d.apply_button.click()
                    check(len(s.catalog.list('products'))==2 and s.connection.execute('SELECT count(*) FROM catalog_import_rows').fetchone()[0]==1,'only explicitly checked row commits')
                    check(s.get(record.id)==original and s.history(record.id)==history,'catalog changes preserve old shipment and original history')
                    d.reject();page.reload();app.processEvents();area=c.host.screen().availableGeometry()
                    c.host.resize(min(1920,area.width()),min(1009,area.height()));app.processEvents();c.host.grab().save(str(root/'catalog-products.png'))
                    page.kind.setCurrentIndex(page.kind.findData('prices'));app.processEvents();c.host.grab().save(str(root/'catalog-prices.png'))
                    (root/'expected.json').write_text(json.dumps(dict(product=p,price=price,shipment=record.id),ensure_ascii=False),encoding='utf-8')
                else:
                    e=json.loads((root/'expected.json').read_text(encoding='utf-8'))
                    check(s.catalog.get('products',e['product']['id'])==e['product'],'product and loading identical after restore/restart')
                    check(s.catalog.get('prices',e['price']['id'])==e['price'],'current price and source snapshots identical after restart')
                    check(len(s.catalog.list('products'))==2,'Excel product survives restart')
                    check(s.connection.execute('SELECT count(*) FROM catalog_import_rows').fetchone()[0]==1,'import provenance survives restart')
                    check(s.get(e['shipment']).memo=='원문 그대로','original shipment preserved after restart')
                check(s.connection.execute('PRAGMA user_version').fetchone()[0]==10,'DB10')
                check(s.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite integrity')
                check(not s.connection.execute('PRAGMA foreign_key_check').fetchall(),'foreign key integrity')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
            finally:
                for d in dialogs:d.done(QDialog.DialogCode.Rejected);d.deleteLater()
                app.processEvents();c.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',
                namespace='CatalogQA-'+uuid4().hex,startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if code==0 and not errors and phase=='create':
        try:
            from workspace_backup.format import targets
            from workspace_backup.service import WorkspaceBackups
            from workspace_backup.restore import restore
            paths=targets(root/'shipping.sqlite3',root/'journal.sqlite3',root/'calendar.sqlite3',root/'settings.ini')
            point=WorkspaceBackups(paths,root/'backups').create(paths['settings'].read_bytes() if paths['settings'].exists() else b'',settings_present=paths['settings'].exists(),purpose='manual')['path']
            e=json.loads((root/'expected.json').read_text(encoding='utf-8'))
            with closing(ShippingStore(paths['shipping'])) as s:s.catalog.set_active('products',e['product']['id'],1,False)
            undo=restore(paths,point);check(Path(undo).is_file(),'full restore retains recovery point')
            with closing(ShippingStore(paths['shipping'])) as s:
                check(s.catalog.get('products',e['product']['id'])==e['product'],'full restore returns exact catalog')
                check(s.catalog.get('prices',e['price']['id'])==e['price'],'full restore returns exact current price')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors and len(checks)>7,phase=phase,frozen=bool(getattr(sys,'frozen',False)),qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,synthetic_only=True,business_database_used=False,offline=True)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
