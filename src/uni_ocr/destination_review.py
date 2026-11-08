"""Explicit, unsaved application of a destination suggestion in request review."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QComboBox
from shipping_ui import plain_label,button
from request_destination import SUGGESTIONS,CAPTION,archived_suggestions


def prepare(dialog):
    # Older archives remain immutable. Derive a temporary display from saved OCR.
    if not dialog.classification.candidates.get('unloading_place'):
        values=dialog.classification.candidates.get(SUGGESTIONS)
        if values is None:
            values=archived_suggestions(dialog.packet,dialog.classification.dictionary,dialog.classification.row_scope)
            if values:dialog.classification.candidates[SUGGESTIONS]=values
    dialog.destination_items=[]


def install(dialog,layout):
    if not dialog.destination_items:return
    box=QWidget();content=QVBoxLayout(box);content.setContentsMargins(7,5,7,5);content.setSpacing(3)
    box.setStyleSheet('background:#fff8ec;border-radius:5px;')
    box.setToolTip('납품처인지 원문과 대조한 뒤 직접 적용하세요. 자동 저장하지 않으며 거래처·상차지는 바꾸지 않습니다.')
    content.addWidget(plain_label(CAPTION))
    choices=QComboBox();choices.setMinimumWidth(0)
    choices.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    choices.setMinimumContentsLength(12)
    for item in dialog.destination_items:
        c=item.data(0,Qt.ItemDataRole.UserRole)
        source=next(s for s in dialog.packet.sources if s.id==c.source_id)
        choices.addItem(c.value+f' · {source.name} {c.page+1}쪽')
        choices.setItemData(choices.count()-1,choices.itemText(choices.count()-1),Qt.ItemDataRole.ToolTipRole)
    def current():return dialog.destination_items[choices.currentIndex()]
    def show():
        dialog.show_candidate(current().data(0,Qt.ItemDataRole.UserRole))
    def apply():
        dialog.use_candidate(current(),0)
        dialog.evidence.notice.setText('하차지 입력란에 넣었습니다. 필요하면 수정한 뒤 검토 완료로 저장하세요. 거래처·상차지는 바꾸지 않았습니다.')
    content.addWidget(choices)
    actions=QHBoxLayout();preview=button('원문 보기',show);accept=button('하차지에 넣기',apply)
    actions.addWidget(preview);actions.addWidget(accept);actions.addStretch();content.addLayout(actions)
    accept.setToolTip('현재 하차지 입력란에 넣습니다. 필요하면 수정한 뒤 검토 완료로 저장하세요.')
    layout.insertWidget(1,box)
    dialog.destination_box=box;dialog.destination_choices=choices;dialog.destination_preview=preview;dialog.destination_apply=accept
