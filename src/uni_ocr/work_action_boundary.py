"""Descriptions of existing actions only; no inferred completion state or writes."""
from uni_ui.design import ActionBoundaryNotice

SCOPES={
    'reference':('기준정보 보관·반영','출고·배차·마감과 별개'),
    'catalog_review':('가져올 행의 검수 결과','실제 반영·완료와 별개'),
    'shipment':('출고 내용·선택 상태 반영','기존 확인·판정 유지'),
    'kpp':('출납 기록 보관·반영','배송·증빙 마감과 별개'),
    'event':('일정 내용 보관·반영','달력의 회차별 체크'),
    'todo':('할 일 내용 보관·반영','목록의 완료 체크'),
    'entry':('업무일지 보관','다른 업무와 별개'),
}


def install(widget,layout,scope,*,index=None):
    if hasattr(widget,'action_boundary_notice'):raise ValueError('Action boundary already installed')
    storage,completion=SCOPES[scope]
    notice=widget.action_boundary_notice=ActionBoundaryNotice(widget,storage=storage,completion=completion,vertical=scope=='entry')
    layout.insertWidget(layout.count()-1 if index is None else index,notice)
    return notice
