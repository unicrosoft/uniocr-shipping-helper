from io import BytesIO
from copy import deepcopy
import hashlib
import pytest
from PIL import Image
from PySide6.QtCore import Qt,QRect,QDate
from PySide6.QtGui import QPainter,QPixmap,QPalette,QColor
from PySide6.QtWidgets import QStyleOptionViewItem,QStyle
from shipping_store import Shipment,Task
from uni_data import proof_storage as files,proof_review as review,delivery_storage
from proof_files import ProofFile
from shipping_completion import summaries


def attachment(color='white'):
    stream=BytesIO();Image.new('RGB',(50,50),color).save(stream,format='PNG');data=stream.getvalue()
    return ProofFile('synthetic.png','image/png',data,hashlib.sha256(data).hexdigest())


def complete(store,*,visit=False,pallet='no'):
    record=store.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',request_date='2026-11-09',loading_date='2026-11-09',
        shipment_type='visit' if visit else 'general'))
    files.set_pallet(store,record,pallet,0)
    identifiers=files.add(store,record,'statement',[attachment()])
    if pallet=='yes':identifiers+=files.add(store,record,'pallet_slip',[attachment('gray')])
    for identifier in identifiers:
        run=review.start(store,record,identifier)
        review.finish(store,record.id,identifier,run,raw={'engine':'synthetic','offline':True,'pages':[{'index':0,'width':100,'height':100,'words':[]}]})
        data=review.read(store,record.id,identifier)
        review.confirm(store,record,identifier,expected=data['expected_key'],run=data['run_id'],revision=data['file_revision'])
    current=store.get(record.id)
    for task in current.tasks:
        if task.state!='na' and not (pallet=='no' and task.title=='전표 마감'):task.state='done'
    current=store.save(current);delivery_storage.set_completed(store,current,True,0)
    return current,identifiers[0]


def status(store,identifier):
    return summaries(store,[{'id':identifier}],review.summaries(store))[identifier]['complete']


def replace(store,record,identifier):
    files.add(store,record,'statement',[attachment('black')])
    files.trash(store,record,identifier,1)


@pytest.mark.parametrize('visit,pallet',[(False,'no'),(True,'no'),(False,'yes')])
def test_required_work_only_complete_and_reversal(store,visit,pallet):
    record,identifier=complete(store,visit=visit,pallet=pallet);assert status(store,record.id)
    assert store.get(record.id).status=='active'  # No automatic status or history rewrite.
    if visit:assert next(t for t in store.get(record.id).tasks if t.title=='배차 접수').state=='na'
    delivery_storage.set_completed(store,record,False,1);assert not status(store,record.id)
    delivery_storage.set_completed(store,record,True,2);assert status(store,record.id)
    replace(store,record,identifier);assert not status(store,record.id)


def test_dispatch_done_is_not_full_completion_and_unknown_pallet_is_not_complete(store):
    record=store.save(Shipment(customer='합성',shipping_company='jiwoo'))
    record.tasks[2].state='done';record=store.save(record);assert not status(store,record.id)
    current,identifier=complete(store)
    files.set_pallet(store,current,'unknown',1);assert not status(store,current.id)


def test_user_tasks_and_na_exclusions_still_apply(store):
    record,identifier=complete(store)
    record.tasks.append(Task('합성 추가 업무'));record=store.save(record);assert not status(store,record.id)
    record.tasks[-1].state='na';record=store.save(record);assert status(store,record.id)
    record.tasks[-1].state='pending';record.tasks[-1].excluded=True;record=store.save(record);assert status(store,record.id)


def test_replaced_proof_removes_completion_after_reopen(store):
    record,identifier=complete(store);assert status(store,record.id)
    replace(store,record,identifier)
    path=store.path;store.close();store.__init__(path)
    assert not status(store,record.id) and review.summaries(store)[record.id]['warning']


@pytest.mark.parametrize('dark',[False,True])
@pytest.mark.parametrize('selected',[False,True])
def test_daily_paint_gray_yellow_priority_and_warning_reasons(qapp,store,tmp_path,dark,selected):
    from shipping_ui import ShippingWorkspace
    from shipping_sort_settings import SortSettings
    record,identifier=complete(store)
    workspace=ShippingWorkspace(store,sort_settings=SortSettings(tmp_path/'settings.ini'))
    workspace.day.setDate(QDate(2026,11,9));workspace.refresh();listing=workspace.list_widget
    index=listing.model().index(0,0);assert index.data(Qt.ItemDataRole.UserRole+1)['work_complete']
    def paint():
        pixmap=QPixmap(460,90);pixmap.fill(QColor('white'));painter=QPainter(pixmap)
        option=QStyleOptionViewItem();option.rect=QRect(0,0,460,88);option.font=workspace.font()
        option.palette.setColor(QPalette.ColorRole.Window,QColor('#202020' if dark else 'white'))
        option.palette.setColor(QPalette.ColorRole.Text,QColor('#edf0f4' if dark else '#27292d'))
        if selected:option.state|=QStyle.StateFlag.State_Selected
        listing.itemDelegate().paint(painter,option,index);painter.end();return pixmap.toImage().pixelColor(8,12).name()
    assert paint()==('#383c42' if dark else '#eef0f2')
    replace(store,record,identifier);workspace.refresh();index=listing.model().index(0,0)
    assert not index.data(Qt.ItemDataRole.UserRole+1)['work_complete']
    assert paint()==('#5c4b22' if dark else '#fff3c4')
    assert '증빙 확인 필요' in listing.item(0).toolTip()
    workspace.close();workspace.deleteLater();qapp.processEvents()


def test_overdue_and_evidence_reasons_coexist_and_closed_sort_stays_last(qapp,store,tmp_path):
    from datetime import datetime
    from shipping_ui import ShippingWorkspace
    from shipping_sort_settings import SortSettings
    from uni_data.dispatch_plan import save
    pending=store.save(Shipment(customer='합성 긴급',shipping_company='jiwoo',urgent=True,request_date='2026-11-09',loading_date='2026-11-09'))
    files.add(store,pending,'statement',[attachment()])
    save(store,pending.id,'2026-11-08','09:00',revision=0,shipment_version=pending.version)
    closed=store.save(Shipment(customer='합성 완료',shipping_company='jiwoo',status='completed',request_date='2026-11-09',loading_date='2026-11-09'))
    workspace=ShippingWorkspace(store,sort_settings=SortSettings(tmp_path/'test.ini'),clock=lambda:datetime(2026,11,9,10))
    workspace.day.setDate(QDate(2026,11,9));workspace.refresh()
    tooltip=workspace.list_widget.item(0).toolTip()
    assert '배차 시각 경과' in tooltip and '증빙 확인 필요' in tooltip and '★ 긴급' in tooltip
    assert workspace.rows[0]['id']==pending.id and workspace.rows[-1]['id']==closed.id
    assert not workspace.rows[0]['work_complete']
    workspace.close();workspace.deleteLater();qapp.processEvents()
