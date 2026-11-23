"""Product movement widgets using synthetic files, confirmations and input protection."""
from contextlib import closing
from PySide6.QtWidgets import QDialog
from PySide6.QtCore import QTimer
from shipping_store import ShippingStore,ShippingError
from test_pallet_ui import seed,qapp
import kpp_movement_ui as ui
import pallet_ui


def fill(d,c,p):
    d.company.setCurrentIndex(d.company.findData('jiwoo'));d.customer.setCurrentIndex(d.customer.findData(c['id']));d.place.setCurrentIndex(d.place.findData(p['id']))
    d.pallet_kind.setText('KPP');d.size.setText('1100');d.quantity.setText('4')


def test_new_edit_restart_and_no_legacy_records(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True)
    path=tmp_path/'test.db'
    with closing(ShippingStore(path)) as s:
        c,p=seed(s);page=pallet_ui.PalletPage(s);page.tabs.setCurrentIndex(1)
        assert page.tabs.tabText(1)=='KPP 출납' and page.movements.table.rowCount()==0
        d=ui.MovementEditor(s);fill(d,c,p);d.show();d.save();assert d.saved
        page.movements.reload();assert page.movements.table.rowCount()==1
        e=ui.MovementEditor(s,record=d.saved);e.memo.setPlainText('정정 메모');e.why.setText('확인');e.save();assert e.saved['revision']==2
        assert not s.pallets.accounts() and not s.pallets.entries()
        page.close()
    with closing(ShippingStore(path)) as s:assert s.movements.list()[0]['value']['memo']=='정정 메모'


def test_save_confirmation_unsaved_and_failure_keep_input(qapp,tmp_path,monkeypatch):
    with closing(ShippingStore(tmp_path/'test.db')) as s:
        c,p=seed(s);d=ui.MovementEditor(s);fill(d,c,p);d.show()
        monkeypatch.setattr(ui,'confirm',lambda *a:False);d.save();assert not d.saved and not s.movements.list()
        monkeypatch.setattr(pallet_ui,'confirm',lambda *a:False);d.reject();assert d.isVisible() and d.quantity.text()=='4'
        monkeypatch.setattr(ui,'confirm',lambda *a:True)
        s.connection.execute("CREATE TRIGGER reject_movement BEFORE INSERT ON kpp_movement_revisions BEGIN SELECT RAISE(ABORT,'synthetic write failure'); END");s.connection.commit()
        d.save();assert '저장하지 못했습니다' in d.notice.text() and d.quantity.text()=='4' and not s.movements.list()
        d.done(0)


def test_legacy_entrypoint_preserves_original_operations(qapp,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QPushButton
    with closing(ShippingStore(tmp_path/'test.db')) as s:
        c,p=seed(s);a=s.pallets.create_account('jiwoo',c['id'],p['id'],'KPP','1100');s.pallets.save_entry(a['id'],'opening','2026-11-01','3')
        page=pallet_ui.PalletPage(s);seen=[]
        def inspect():
            d=qapp.activeModalWidget();seen.append(d.windowTitle())
            assert all(b.isHidden() for b in page.legacy_kpp.findChildren(QPushButton) if b.text() in ('계정 등록','기초 잔량','출고·회수·조정'))
            assert any(b.text()=='기록 정정' and not b.isHidden() for b in page.legacy_kpp.findChildren(QPushButton));d.accept()
        QTimer.singleShot(0,inspect);page.show_legacy_kpp();assert seen and s.pallets.project(a['id'])['balance']==3
        page.close()
