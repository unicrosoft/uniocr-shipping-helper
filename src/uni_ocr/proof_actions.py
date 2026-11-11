"""Explicit UI actions shared by single-proof and queue review screens."""
from shipping_store import ShippingError
import proof_storage as storage


def connected_tasks(store,record,category):
    return [task for task in record.tasks if not task.excluded and storage.family(store,record,task)==category]


def complete_task(store,record,task_id,category):
    current=store.get(record.id)
    if current.version!=record.version:
        raise ShippingError('출고가 변경되었습니다. 입력은 유지합니다. 최신 내용을 다시 확인해 주세요.')
    task=next((task for task in current.tasks if task.id==task_id and not task.excluded),None)
    if task is None or storage.family(store,current,task)!=category:
        raise ShippingError('완료할 업무의 증빙 연결을 확인하지 못했습니다. 기존 체크리스트에서 처리해 주세요.')
    if task.state=='done':return current
    task.state='done'
    return store.save(current,'증빙 확인 후 업무 완료')
