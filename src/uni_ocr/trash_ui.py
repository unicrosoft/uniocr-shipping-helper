"""A small reversible archive list, without permanent deletion controls."""
from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import QDialog,QVBoxLayout,QListWidget,QListWidgetItem,QPushButton,QDialogButtonBox
from shipping_store import ShippingError,STATUSES
from shipping_widgets import label

class TrashDialog(QDialog):
    restored=Signal(str)
    def __init__(self,store,parent=None):
        super().__init__(parent);self.store=store
        self.setWindowTitle('출고 휴지통');self.resize(650,470)
        outer=QVBoxLayout(self);outer.addWidget(label('출고 전체를 보관합니다. 원본 요청서·체크리스트·배차·변경 이력을 유지하며 복원할 수 있습니다.'))
        self.list=QListWidget();self.list.setWordWrap(True);self.list.setAccessibleName('휴지통 출고 목록');outer.addWidget(self.list,1)
        self.message=label();outer.addWidget(self.message)
        self.restore_button=QPushButton('선택 출고 복원');self.restore_button.clicked.connect(self.restore);outer.addWidget(self.restore_button)
        actions=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);actions.button(QDialogButtonBox.StandardButton.Close).setText('닫기');actions.rejected.connect(self.accept);outer.addWidget(actions)
        self.list.currentRowChanged.connect(lambda:self.restore_button.setEnabled(self.list.currentItem() is not None))
        self.refresh()
    def refresh(self):
        try:rows=self.store.trash_entries()
        except ShippingError as exc:self.message.setText(str(exc));self.restore_button.setEnabled(False);return
        self.list.clear()
        for row in rows:
            item=QListWidgetItem((row['customer'] or '거래처 미확인')+' · '+STATUSES[row['status']]+'\n도착 '+(row['unloading_date'] or '날짜 미확인')+' '+row['arrival_request']+'\n이동 '+row['moved_at'].replace('T',' ')[:19])
            item.setData(Qt.ItemDataRole.UserRole,row);self.list.addItem(item)
        self.restore_button.setEnabled(False);self.message.setText(f'휴지통 {len(rows)}건' if rows else '휴지통이 비어 있습니다.')
    def restore(self):
        item=self.list.currentItem()
        if item is None:return
        row=item.data(Qt.ItemDataRole.UserRole)
        try:record=self.store.set_trashed(row['id'],row['version'],False)
        except ShippingError as exc:self.message.setText(str(exc));return
        self.refresh();self.message.setText('출고와 연결 자료를 복원했습니다. 기존 날짜의 일력 또는 전체 검색에서 확인하세요.');self.restored.emit(record.id)
