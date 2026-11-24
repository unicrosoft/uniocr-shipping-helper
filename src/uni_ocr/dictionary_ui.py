"""GUI approval and maintenance for local classification expressions."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,
    QTreeWidget,QTreeWidgetItem,QStackedWidget,QMessageBox,QGridLayout)
from shipping_ui import FIELD_LABELS,button,combo,plain_label
from shipping_store import ShippingError
from request_classification import LABELS
from request_dictionary import KINDS
from uni_ui.design import mark_form_required


TARGET_LABELS = {key:FIELD_LABELS.get(key,{'item_name':'품목명','item_quantity':'수량','item_unit':'단위'}.get(key,key)) for key in LABELS}


def target_caption(entry):
    return TARGET_LABELS[entry.target] if entry.kind=='label' else entry.target


class DictionaryEditor(QDialog):
    def __init__(self,store,parent=None,*,entry=None,kind='label',expression='',target='customer'):
        super().__init__(parent)
        self.store,self.entry,self.saved = store,entry,None
        self.setWindowTitle('로컬 분류 사전 · 수정 승인' if entry else '로컬 분류 사전 · 등록 승인')
        self.setMinimumWidth(380)
        self.resize(min(600,self.screen().availableGeometry().width()-24),350)
        layout = QVBoxLayout(self)
        layout.addWidget(plain_label('직접 확인한 표현만 승인해 주세요. 다음 요청서의 분류 초안부터 사용하며 원문은 바꾸지 않습니다.'))
        form = QFormLayout()
        self.kind = combo(KINDS,entry.kind if entry else kind)
        self.expression = QLineEdit(entry.expression if entry else expression)
        self.expression.setAccessibleName('반복되는 표현')
        self.field = combo(TARGET_LABELS,entry.target if entry and entry.kind=='label' else target)
        self.customer = QLineEdit(entry.target if entry and entry.kind=='customer' else target if kind=='customer' else '')
        self.customer.setAccessibleName('표준 거래처명')
        self.destination=QLineEdit(entry.target if entry and entry.kind=='destination' else target if kind=='destination' else '')
        self.destination.setAccessibleName('확인한 하차지')
        self.targets = QStackedWidget()
        self.targets.addWidget(self.field);self.targets.addWidget(self.customer)
        self.targets.addWidget(self.destination)
        form.addRow('종류',self.kind);form.addRow('반복되는 표현',self.expression);form.addRow('연결할 값',self.targets)
        self.required_labels=mark_form_required(form,[self.kind,self.expression,self.targets])
        layout.addLayout(form)
        self.help = plain_label()
        layout.addWidget(self.help)
        self.error = plain_label();self.error.setStyleSheet('color:#b42318;')
        layout.addWidget(self.error)
        actions=QHBoxLayout();actions.addStretch()
        self.approve_button=button('수정 승인' if entry else '승인하여 등록',self.approve)
        actions.addWidget(self.approve_button);actions.addWidget(button('취소',self.reject))
        layout.addLayout(actions)
        self.kind.currentIndexChanged.connect(self.update_kind)
        self.update_kind()
        self.initial=self.values()

    def update_kind(self):
        kind=self.kind.currentData()
        self.targets.setCurrentIndex({'label':0,'customer':1,'destination':2}[kind])
        self.help.setText({'label':'예: 고객사 → 거래처. 항목명만 입력하고 콜론(:)은 제외하세요. 기본 항목명을 덮어쓰지 않습니다. 앞뒤·연속 공백은 정리합니다.',
            'customer':'예: 가상상사(주) → 주식회사 가상상사. 추출된 거래처 값 전체가 일치할 때만 적용합니다. 대소문자·기호는 구분하고 앞뒤·연속 공백은 정리합니다.',
            'destination':'예: 합성 납품센터 → 확인한 하차지. 표현 전체와 일치하는 OCR 줄 또는 가까운 연속 두 줄만 후보로 제안합니다. 앞의 글머리표와 연속 공백은 정리하며, 부분 일치·연쇄 치환·자동 확정은 하지 않습니다. 거래처·상차지는 채우지 않습니다.'}[kind])

    def values(self):
        return (self.kind.currentData(),self.expression.text(),
                self.field.currentData() if self.kind.currentData()=='label' else self.customer.text() if self.kind.currentData()=='customer' else self.destination.text())

    def approve(self):
        if self.saved is not None:return
        try:
            self.saved=self.store.approve_dictionary(*self.values(),
                identifier=self.entry.id if self.entry else None,revision=self.entry.revision if self.entry else 0)
        except ShippingError as exc:self.error.setText(str(exc));return
        self.accept()

    def reject(self):
        if self.values()!=self.initial:
            answer=QMessageBox.question(self,'사전 편집 취소','승인하지 않은 사전 편집 내용을 버릴까요?',
                QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)
            if answer!=QMessageBox.StandardButton.Discard:return
        super().reject()


class DictionaryManager(QDialog):
    def __init__(self,store,parent=None):
        super().__init__(parent)
        self.store,self.editor=store,None
        self.setWindowTitle('로컬 분류 사전')
        self.setMinimumSize(480,360)
        area=self.screen().availableGeometry()
        self.resize(min(820,area.width()-24),min(560,area.height()-48))
        layout=QVBoxLayout(self)
        layout.addWidget(plain_label('승인한 표현만 다음 요청서에 사용합니다. 수정·삭제해도 현재 검수 내용, 기존 출고와 보관된 원문은 바뀌지 않습니다.'))
        self.search=QLineEdit();self.search.setPlaceholderText('표현·연결할 값 검색');self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.table=QTreeWidget();self.table.setHeaderLabels(['종류','반복되는 표현','연결할 값'])
        self.table.setRootIsDecorated(False);self.table.setUniformRowHeights(True)
        self.table.itemDoubleClicked.connect(lambda *_:self.edit_selected())
        layout.addWidget(self.table,1)
        self.notice=plain_label();layout.addWidget(self.notice)
        actions=QGridLayout()
        self.label_button=button('항목명 추가',lambda:self.edit_new('label'))
        self.customer_button=button('거래처 표현 추가',lambda:self.edit_new('customer'))
        self.destination_button=button('하차지 표현 추가',lambda:self.edit_new('destination'))
        self.edit_button=button('수정',self.edit_selected);self.delete_button=button('삭제',self.delete_selected)
        for n,control in enumerate((self.label_button,self.customer_button,self.destination_button,self.edit_button,self.delete_button,button('닫기',self.reject))):actions.addWidget(control,n//3,n%3)
        layout.addLayout(actions)
        self.search.textChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self.update_actions)
        self.refresh()

    def selected(self):
        item=self.table.currentItem()
        return item.data(0,Qt.ItemDataRole.UserRole) if item else None

    def update_actions(self):
        selected=self.selected() is not None
        self.edit_button.setEnabled(selected);self.delete_button.setEnabled(selected)

    def refresh(self):
        previous=self.selected()
        try:entries=self.store.dictionary_entries()
        except ShippingError as exc:
            self.notice.setText(str(exc));self.table.clear();self.update_actions();return
        self.table.clear()
        query=self.search.text().casefold().strip()
        for entry in entries:
            if query and query not in (entry.expression+' '+target_caption(entry)+' '+KINDS[entry.kind]).casefold():continue
            item=QTreeWidgetItem([KINDS[entry.kind],entry.expression,target_caption(entry)])
            item.setData(0,Qt.ItemDataRole.UserRole,entry)
            for column in range(3):item.setToolTip(column,item.text(column))
            self.table.addTopLevelItem(item)
            if previous and entry.id==previous.id:self.table.setCurrentItem(item)
        for column in (0,1):self.table.resizeColumnToContents(column)
        self.notice.setText(f'승인된 표현 {len(entries)}개 · 목록 {self.table.topLevelItemCount()}개. 사전은 출고 DB 백업·복원에 포함됩니다.')
        self.update_actions()

    def open_editor(self,**kwargs):
        self.editor=DictionaryEditor(self.store,self,**kwargs)
        try:
            if self.editor.exec()==QDialog.DialogCode.Accepted:
                self.refresh();self.notice.setText('승인한 내용을 저장했습니다. 다음 요청서부터 반영합니다.')
        finally:
            self.editor.deleteLater();self.editor=None

    def edit_new(self,kind):self.open_editor(kind=kind,target='customer' if kind=='label' else '')

    def edit_selected(self):
        entry=self.selected()
        if entry:self.open_editor(entry=entry)

    def delete_selected(self):
        entry=self.selected()
        if entry is None:return
        answer=QMessageBox.question(self,'사전 표현 삭제',
            f'{KINDS[entry.kind]}: {entry.expression}\n연결: {target_caption(entry)}\n\n이 표현을 사전에서 삭제할까요? 기존 출고·OCR·등록 당시 분류 근거는 유지됩니다.',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
        try:self.store.delete_dictionary(entry.id,entry.revision)
        except ShippingError as exc:self.notice.setText(str(exc));return
        self.refresh();self.notice.setText('사전 표현을 삭제했습니다. 다음 요청서부터 사용하지 않습니다. 기존 자료는 유지됩니다.')

    def reject(self):
        if self.editor is not None:
            self.editor.reject()
            if self.editor.isVisible():return
        super().reject()
