"""Explicit, local input choices and keyboard actions. No automatic field filling."""
from PySide6.QtCore import Qt, QObject
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QToolButton, QMenu, QAbstractItemView,QApplication
from uni_data.shipping_store import database_read
from shipping_store import ShippingError

CHOICE_FIELDS = ('customer', 'loading_place', 'unloading_place', 'arrival_request', 'vehicle', 'dispatch_note')


@database_read
def choices(store):
    from uni_data.shipping_trash import visible_clause
    from request_dictionary import validated_rules
    visible = visible_clause(store.connection)
    # Only fixed application field names enter SQL. Source documents/BLOBs are not loaded.
    result = {}
    for key in CHOICE_FIELDS:
        rows = store.connection.execute('SELECT s.' + key + ' value,COUNT(*) n,MAX(s.updated_at) latest '
            'FROM shipments s WHERE s.status<>? AND ' + visible + ' AND trim(s.' + key + ")<>'' "
            'GROUP BY s.' + key + ' ORDER BY n DESC,latest DESC,value LIMIT 20', ('cancelled',))
        result[key] = [(r['value'], f"기존 출고 {r['n']}건") for r in rows]
    for entry in validated_rules(store.dictionary_entries()):
        key = {'customer': 'customer', 'destination': 'unloading_place'}.get(entry.kind)
        if key and entry.target not in {value for value, _ in result[key]}:
            result[key].append((entry.target, '사용자 승인 사전'))
    return result


class EditorAssistance(QObject):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.buttons = {}
        self.shortcuts = []
        self.removed = []
        try:
            values = choices(dialog.store)
        except ShippingError as exc:
            values = {}
            dialog.error.setText(str(exc))
        for key in CHOICE_FIELDS:
            control = dialog.inputs[key]
            parent = control.parentWidget()
            # Grouped forms own an optional wide-edit row. Add to its enclosing field.
            while parent is not None and parent.layout() is None:
                parent = parent.parentWidget()
            button = QToolButton(parent)
            button.setText('기존·승인 값 선택')
            button.setAccessibleName(control.accessibleName() + ' 기존·승인 값 선택')
            button.setToolTip('선택한 이 항목만 입력합니다. 다른 출고 정보는 복사하거나 저장하지 않습니다.')
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = QMenu(button)
            menu.setToolTipsVisible(True)
            button.setMenu(menu)
            parent.layout().addWidget(button)
            self.buttons[key] = button
            self.populate(key,values.get(key,()))
        self.bind('Ctrl+S', self.save)
        self.bind('Alt+1', lambda: self.tab(0, dialog.inputs['customer']))
        self.bind('Alt+2', lambda: self.tab(1, dialog.items))
        self.bind('Alt+Insert', self.add_item, dialog.items)
        self.bind('Alt+Delete', self.remove_item, dialog.items)
        self.bind('Alt+Shift+Delete', self.restore_item, dialog.items)
        dialog.add_item_button.clicked.disconnect(dialog.add_item)
        dialog.add_item_button.clicked.connect(self.add_item)
        dialog.items.setTabKeyNavigation(True)
        dialog.items.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked |
            QAbstractItemView.EditTrigger.EditKeyPressed | QAbstractItemView.EditTrigger.AnyKeyPressed)
        dialog.add_item_button.setToolTip('품목 추가 · 품목 표에서 Alt+Insert')
        dialog.remove_item_button.setToolTip('선택 품목 제거 · 품목 표에서 Alt+Delete · 저장 전 제거 취소 가능')
        dialog.undo_item_button.setToolTip('이 창에서 마지막으로 제거한 품목 복구 · 품목 표에서 Alt+Shift+Delete')
        dialog.save_button.setToolTip('저장 · Ctrl+S. 미정 일정은 그대로 저장합니다. 기존 필수 항목은 유지합니다.')
        for optional in (dialog.request_date, dialog.loading, dialog.unloading, dialog.visit_date):
            optional.day.setKeyboardTracking(False)
            if optional.time_known is not None:
                optional.time.setKeyboardTracking(False)
        for optional in (dialog.visit_start, dialog.visit_end):
            optional.time.setKeyboardTracking(False)

    def populate(self,key,options):
        control=self.dialog.inputs[key];button=self.buttons[key];menu=button.menu()
        menu.clear()
        for value,origin in options:
            action=menu.addAction(value.replace('&','&&'));action.setToolTip(value+'\n'+origin+' · 직접 검토 후 선택')
            action.triggered.connect(lambda checked=False,c=control,v=value:self.insert_choice(c,v))
        button.setVisible(bool(options))

    def refresh_choices(self):
        try:values=choices(self.dialog.store)
        except ShippingError as exc:
            self.dialog.error.setText(str(exc))
            for key in self.buttons:self.populate(key,())
            return
        for key in self.buttons:self.populate(key,values.get(key,()))

    def bind(self, sequence, callback, parent=None):
        shortcut = QShortcut(QKeySequence(sequence), parent or self.dialog)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(lambda:callback() if QApplication.activeModalWidget() in (None,self.dialog) else None)
        self.shortcuts.append(shortcut)

    def save(self):
        # Commit the active table/date editor before reading the existing form value.
        self.dialog.save_button.setFocus()
        self.dialog.save()

    @staticmethod
    def insert_choice(control, value):
        # insert(), unlike setText(), keeps native Undo for an explicit replacement.
        control.selectAll()
        control.insert(value)
        control.setFocus()

    def tab(self, index, control):
        if hasattr(self.dialog,'review_workspace'):self.dialog.review_workspace.show_input()
        self.dialog.tabs.setCurrentIndex(index)
        control.setFocus()

    def add_item(self):
        d = self.dialog
        self.tab(1, d.items)
        d.add_item()
        d.items.setCurrentCell(d.items.rowCount() - 1, 0)
        d.items.editItem(d.items.currentItem())

    def remove_item(self):
        d = self.dialog
        row = d.items.currentRow()
        if row < 0:
            return
        self.removed.append((row, tuple(d.items.item(row, c).clone() for c in range(5))))
        d.items.removeRow(row)
        d.undo_item_button.setEnabled(True)

    def restore_item(self):
        if not self.removed:
            return
        row, cells = self.removed.pop()
        d = self.dialog
        row = min(row, d.items.rowCount())
        d.items.insertRow(row)
        for column, cell in enumerate(cells):
            d.items.setItem(row, column, cell)
        d.items.setCurrentCell(row, 0)
        self.tab(1, d.items)
        d.undo_item_button.setEnabled(bool(self.removed))
