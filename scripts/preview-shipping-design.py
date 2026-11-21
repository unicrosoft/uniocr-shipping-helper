"""Stage 4 real shipping UI with freshly-created synthetic data only."""
from pathlib import Path
from datetime import datetime
import sys,tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/uni_ocr'))

def audit(event,args):
    if event=='socket.connect':raise RuntimeError('Shipping preview is offline')

sys.addaudithook(audit)
from PySide6.QtCore import QDate,QObject,QEvent,QTimer
from PySide6.QtWidgets import QApplication,QMainWindow
from hotkey_settings import HotkeySettings
from shipping_sort_settings import SortSettings
from shipping_store import ShippingStore,Shipment,Item
from shipping_ui import ShippingWorkspace
from shipping_ports import WorkspacePorts


def seed(store):
    def record(name,**changes):
        values=dict(customer=name,shipping_company='jiwoo',request_date='2034-06-21',loading_date='2034-06-21',
            loading_time='11:00',unloading_date='2034-06-21',arrival_request='15:00까지',loading_place='충북 음성 · 합성 상차장',
            unloading_place='경기 가상시 · 합성 납품 장소',items=[Item('합성 종이컵 A','648','박스','6.5온스','바코드 혼입 방지'),Item('합성 상조용품 B','216','박스','190g','원문 비고')],
            special='도착 전 연락\n아주파레트 전표처리\n상하차 조건은 요청서 원문을 직접 확인합니다.',memo='합성 메모 — 실제 업무 문서가 아닙니다.')
        values.update(changes);return store.save(Shipment(**values))
    values=[record('합성 거래처 A · 긴 이름 표시 예시',urgent=True),
        record('합성 방문 거래처',shipment_type='visit',visit_date='2034-06-21',visit_start='09:00',visit_place='합성 방문 장소'),
        record('합성 증빙 미확인 거래처'),record('합성 전체 업무 완료 거래처')]
    from uni_data import delivery_storage,proof_storage,proof_review
    delivery_storage.set_completed(store,values[2],True,0)
    from PIL import Image
    from io import BytesIO
    import hashlib
    from proof_files import ProofFile
    record=values[3];proof_storage.set_pallet(store,record,'no',0)
    stream=BytesIO();Image.new('RGB',(60,40),'white').save(stream,format='PNG');raw=stream.getvalue()
    identifier=proof_storage.add(store,record,'statement',[ProofFile('합성 증빙.png','image/png',raw,hashlib.sha256(raw).hexdigest())])[0]
    run=proof_review.start(store,record,identifier)
    proof_review.finish(store,record.id,identifier,run,raw={'engine':'synthetic','offline':True,'pages':[{'index':0,'width':60,'height':40,'words':[]}]})
    state=proof_review.read(store,record.id,identifier)
    proof_review.confirm(store,record,identifier,expected=state['expected_key'],run=state['run_id'],revision=state['file_revision'])
    record=store.get(record.id)
    for task in record.tasks:
        if task.state!='na' and task.title!='전표 마감':task.state='done'
    record=store.save(record);delivery_storage.set_completed(store,record,True,0)
    return [record.id for record in values]


class PreviewWindow(QMainWindow):
    def __init__(self,root,*,design=True,capture=False):
        super().__init__();self.settings_store=HotkeySettings(root/'settings.ini')
        self.capture_root=root if capture else None
        self.store=ShippingStore(root/'synthetic-shipping.sqlite3');self.ids=seed(self.store)
        self.workspace=ShippingWorkspace(self.store,self,sort_settings=SortSettings(root/'settings.ini'),clock=lambda:datetime(2034,6,21,10),
            ports=WorkspacePorts(self,lambda:False,lambda:None),navigation_external=False)
        self.setCentralWidget(self.workspace);self.resize(1920,1009)
        self.setWindowTitle('업무돌이 · 4번 출고 디자인 시험 · 합성 DB')
        self.workspace.day.setDate(QDate(2034,6,21));self.workspace.refresh()
        if design:
            from shipping_design import apply_shipping_design
            apply_shipping_design(self.workspace)
        if capture:
            self.capture=PreviewCapture(self,root)
            QApplication.instance().installEventFilter(self.capture)
            QTimer.singleShot(400,self,lambda:self.grab().save(str(root/'initial-window.png')))

    def closeEvent(self,event):
        if self.workspace.browsing_blocked():event.ignore();return
        if self.capture_root is not None:self.grab().save(str(self.capture_root/'last-window.png'))
        self.workspace.dispatch_timer.stop();self.store.close();event.accept()


class PreviewCapture(QObject):
    def __init__(self,owner,root):super().__init__(owner);self.owner=owner;self.root=root
    def eventFilter(self,watched,event):
        if event.type()==QEvent.Type.Show and watched is self.owner.workspace.editor:
            QTimer.singleShot(300,watched,lambda:watched.grab().save(str(self.root/'editor-window.png')))
        return False


def main():
    area=ROOT/'output/qa/ui-design-step4-20261120';area.mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix='native-',dir=area))
    def database_guard(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:' and not Path(args[0]).resolve().is_relative_to(folder):
            raise PermissionError('Preview database outside its synthetic folder')
    sys.addaudithook(database_guard)
    app=QApplication([]);window=PreviewWindow(folder,capture='--capture' in sys.argv);window.showMaximized()
    return app.exec()


if __name__=='__main__':raise SystemExit(main())
