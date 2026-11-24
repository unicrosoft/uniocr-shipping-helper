"""Basic notebook UI. Explicit saves, stable lists and drafts retained across tabs."""
from PySide6.QtCore import Qt, QDate, QSignalBlocker
from PySide6.QtGui import QColor, QShortcut, QKeySequence, QPalette
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton,
    QListWidgetItem, QDateEdit, QTabWidget, QSplitter, QMessageBox)
from uni_ui.widgets import plain_label
from .store import JournalError
from .views import TodoList, TodoDelegate, EntryDelegate, EntryList, JournalTextEdit
from uni_ui.design import field_label


def control(text, callback):
    widget = QPushButton(text)
    widget.clicked.connect(callback)
    return widget


def question(parent, title, detail):
    box = QMessageBox(QMessageBox.Icon.Question, title, detail, parent=parent)
    box.setOption(QMessageBox.Option.DontUseNativeDialog, True)
    box.setTextFormat(Qt.TextFormat.PlainText)
    owner = parent
    while owner is not None and not hasattr(owner, '_journal_palette'):
        owner = owner.parentWidget()
    palette = owner._journal_palette if owner is not None else parent.palette()
    def color(role):return palette.color(role).name()
    background = color(QPalette.ColorRole.Window)
    text = color(QPalette.ColorRole.WindowText)
    button = color(QPalette.ColorRole.Button)
    button_text = color(QPalette.ColorRole.ButtonText)
    border = color(QPalette.ColorRole.Mid)
    accent = color(QPalette.ColorRole.Highlight)
    box.setPalette(palette)
    # Windows paints a light message-box surface even when its labels inherit
    # a dark workspace's light text. Scope both colors to these two dialogs.
    box.setStyleSheet(f'QMessageBox {{background-color:{background};color:{text};}} '
        f'QLabel {{color:{text};background:transparent;}} '
        f'QPushButton {{background-color:{button};color:{button_text};border:1px solid {border};padding:6px 12px;border-radius:6px;}} '
        f'QPushButton:default {{border:2px solid {accent};}}')
    return box


def discard_input(parent, detail):
    from work_input_guard import leave_once
    with leave_once(parent) as allowed:
        return allowed and _discard_input(parent,detail)


def _discard_input(parent, detail):
    from .design import common_owner, confirm
    if common_owner(parent) is not None:
        return confirm(parent, '입력 내용 보관', detail, '입력 버리기', '계속 작성')
    box = question(parent, '입력 내용 보관', detail)
    discard = box.addButton('입력 버리기', QMessageBox.ButtonRole.DestructiveRole)
    cancel = box.addButton('계속 작성', QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    return box.clickedButton() is discard


def delete_confirm(parent, subject):
    from .design import common_owner, confirm
    if common_owner(parent) is not None:
        return confirm(parent, '삭제 확인', subject+'을(를) 삭제할까요? 이 항목만 삭제하며 되돌릴 수 없습니다.', '삭제', '취소')
    box = question(parent, '삭제 확인', subject+'을(를) 삭제할까요? 이 항목만 삭제하며 되돌릴 수 없습니다.')
    yes = box.addButton('삭제', QMessageBox.ButtonRole.DestructiveRole)
    cancel = box.addButton('취소', QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    return box.clickedButton() is yes


class TodoPane(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.rows = {r['id']:r for r in store.todos()}
        self.selected = None
        self.theme = None
        self.editing = False
        outer = QVBoxLayout(self); outer.setContentsMargins(0,12,0,0); outer.setSpacing(12)
        add_row = QHBoxLayout()
        self.new_text = QLineEdit(); self.new_text.setPlaceholderText('할 일을 입력하고 Enter 또는 추가')
        self.new_text.setAccessibleName('새 할 일')
        self.add_button = control('추가', self.add); self.add_button.setObjectName('journalPrimary')
        self.new_caption=field_label('할 일',self.new_text,required=True)
        add_row.addWidget(self.new_caption);add_row.addWidget(self.new_text,1); add_row.addWidget(self.add_button); outer.addLayout(add_row)
        outer.addWidget(plain_label('체크하면 바로 저장됩니다 · 항목 수정 F2 · 삭제 Delete', 'journalCaption'))
        self.list = TodoList(self); self.list.setAccessibleName('할 일 목록')
        self.delegate = TodoDelegate(self); self.list.setItemDelegate(self.delegate)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        outer.addWidget(self.list,1)
        self.empty = plain_label('등록된 할 일이 없습니다. 위에서 첫 업무를 추가해 보세요.'); outer.addWidget(self.empty)
        # Only the active row owns a visible editor; other rows are painted.
        self.inline = QWidget(self.list.viewport()); self.inline.setObjectName('journalInline')
        edit_row = QHBoxLayout(self.inline); edit_row.setContentsMargins(0,0,0,0); edit_row.setSpacing(6)
        self.edit_text = QLineEdit(); self.edit_text.setAccessibleName('할 일 수정')
        self.save_button = control('저장', self.save); self.save_button.setObjectName('journalPrimary')
        self.cancel_button = control('취소', self.cancel_edit)
        self.edit_caption=field_label('할 일',self.edit_text,required=True)
        edit_row.addWidget(self.edit_caption);edit_row.addWidget(self.edit_text,1); edit_row.addWidget(self.save_button); edit_row.addWidget(self.cancel_button)
        self.inline.hide()
        self.escape = QShortcut(QKeySequence('Escape'), self.inline)
        self.escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); self.escape.activated.connect(self.cancel_edit)
        self.status = plain_label(); outer.addWidget(self.status)
        with QSignalBlocker(self.list):
            for row in self.rows.values():self.append(row)
        self.list.currentItemChanged.connect(self.select)
        self.list.itemChanged.connect(self.toggle)
        self.new_text.textChanged.connect(self.buttons); self.edit_text.textChanged.connect(self.buttons)
        self.new_text.returnPressed.connect(self.add); self.edit_text.returnPressed.connect(self.save)
        self.buttons()
        from work_drafts import attach_journal
        attach_journal(self,'todo',add_row)

    def append(self, row):
        item = QListWidgetItem(row['text'])
        item.setData(Qt.ItemDataRole.UserRole,row['id']); item.setToolTip(row['text']+'\n수정: F2 · 삭제: Delete')
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if row['done'] else Qt.CheckState.Unchecked)
        self.list.addItem(item); self.paint(item,row)
        return item

    def paint(self, item, row):
        font=item.font(); font.setStrikeOut(bool(row['done'])); item.setFont(font)
        if self.theme:item.setForeground(QColor(self.theme.muted if row['done'] else self.theme.text))

    def dirty(self):
        return self.selected is not None and self.edit_text.text()!=self.rows[self.selected]['text']

    def has_input(self):
        return bool(self.new_text.text()) or self.dirty()

    def buttons(self):
        self.add_button.setEnabled(bool(self.new_text.text().strip()))
        self.edit_text.setEnabled(self.selected is not None)
        self.save_button.setEnabled(self.dirty() and bool(self.edit_text.text().strip()))
        self.empty.setVisible(not self.rows)
        self.position_editor()
        if hasattr(self,'draft_session'):self.draft_session.save_action.refresh()

    def select(self, item, old):
        if self.dirty() and not discard_input(self,'수정 중인 할 일 내용이 저장되지 않았습니다. 저장하려면 계속 작성을 눌러 주세요.'):
            with QSignalBlocker(self.list):self.list.setCurrentItem(old)
            return
        self.editing=False; self.inline.hide()
        self.selected=item.data(Qt.ItemDataRole.UserRole) if item else None
        self.edit_text.setText(self.rows[self.selected]['text'] if self.selected is not None else '')
        self.buttons()

    def row_action(self, row, action):
        item=self.list.item(row)
        self.list.setCurrentItem(item)
        if self.selected != item.data(Qt.ItemDataRole.UserRole):return
        if action=='delete':self.delete();return
        self.editing=True;self.position_editor();self.edit_text.setFocus();self.edit_text.selectAll()
        self.missing_notice.refresh()

    def cancel_edit(self):
        if self.dirty() and not discard_input(self,'수정 중인 할 일 내용을 버릴까요? 계속 작성하면 입력을 유지합니다.'):return
        self.edit_text.setText(self.rows[self.selected]['text'] if self.selected is not None else '')
        self.editing=False;self.inline.hide();self.list.viewport().update();self.list.setFocus()
        self.missing_notice.refresh()

    def position_editor(self):
        if not hasattr(self,'inline'):return
        if not self.editing or self.selected is None or self.list.currentItem() is None:
            self.inline.hide();return
        rect=self.list.visualItemRect(self.list.currentItem()).adjusted(38,8,-8,-8)
        self.inline.setGeometry(rect)
        self.inline.setVisible(rect.intersects(self.list.viewport().rect()))
        self.inline.raise_();self.list.viewport().update()

    def add(self):
        text=self.new_text.text()
        if not text.strip():return
        if not self.draft_session.begin(source_ref=''):return
        try:key=self.store.add_todo(text)
        except JournalError as exc:self.status.setText(str(exc)); return
        row={'id':key,'text':text,'done':0}; self.rows[key]=row
        with QSignalBlocker(self.list):self.append(row)
        self.new_text.clear(); self.status.setText('할 일을 추가했습니다.'); self.buttons(); self.new_text.setFocus();self.draft_session.finished(key)

    def save(self):
        if self.selected is None:return
        if self.draft_session.defer_incomplete():return
        if not self.draft_session.begin():return
        try:self.store.edit_todo(self.selected,self.edit_text.text())
        except JournalError as exc:self.status.setText(str(exc)); return
        row=self.rows[self.selected]; row['text']=self.edit_text.text()
        with QSignalBlocker(self.list):
            item=self.list.currentItem(); item.setText(row['text']); item.setToolTip(row['text'])
        self.editing=False; self.inline.hide(); self.list.viewport().update()
        self.status.setText('할 일 수정을 저장했습니다.'); self.buttons(); self.list.setFocus();self.draft_session.finished(self.selected)

    def toggle(self, item):
        key=item.data(Qt.ItemDataRole.UserRole); row=self.rows[key]
        done=item.checkState()==Qt.CheckState.Checked
        if done==bool(row['done']):return
        try:self.store.set_done(key,done)
        except JournalError as exc:
            with QSignalBlocker(self.list):item.setCheckState(Qt.CheckState.Checked if row['done'] else Qt.CheckState.Unchecked)
            self.status.setText(str(exc)); return
        row['done']=int(done)
        with QSignalBlocker(self.list):self.paint(item,row)
        self.status.setText('완료 상태를 저장했습니다.' if done else '미완료 상태를 저장했습니다.')

    def delete(self):
        if self.selected is None or not delete_confirm(self,'선택한 할 일'):return
        key=self.selected
        try:self.store.delete_todo(key)
        except JournalError as exc:self.status.setText(str(exc)); return
        with QSignalBlocker(self.list):
            self.list.takeItem(self.list.currentRow())
            self.list.setCurrentRow(-1)
        del self.rows[key]; self.selected=None; self.editing=False; self.inline.hide(); self.edit_text.clear()
        self.status.setText('선택한 할 일을 삭제했습니다.'); self.buttons()


class EntriesPane(QWidget):
    def __init__(self, store):
        super().__init__(); self.store=store; self.selected=None; self.original=''; self.save_failed=False; self.failure_label=''
        self.current_day=QDate.currentDate().toString('yyyy-MM-dd')
        self.rows={r['id']:r for r in store.entries(self.current_day)}
        outer=QVBoxLayout(self); outer.setContentsMargins(0,12,0,0)
        # JournalPage hosts these existing controls beside the pane tabs.
        self.date_controls=QWidget(); dates=QHBoxLayout(self.date_controls)
        dates.setContentsMargins(0,0,0,0); dates.setSpacing(8)
        self.day=QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat('yyyy.MM.dd')
        # Shared control padding and the calendar arrow must not cover the last digit.
        self.day.setMinimumWidth(self.day.fontMetrics().horizontalAdvance('0000.00.00')+64)
        self.day.setAccessibleName('업무일지 날짜');self.day_caption=field_label('기록 날짜',self.day,required=True);dates.addWidget(self.day_caption);dates.addWidget(self.day)
        self.new_button=control('새 기록',self.new); dates.addWidget(self.new_button)
        self.split=QSplitter(Qt.Orientation.Horizontal); self.split.setHandleWidth(16)
        self.list_panel=QWidget()
        list_layout=QVBoxLayout(self.list_panel); list_layout.setContentsMargins(0,0,0,0); list_layout.setSpacing(8)
        self.list_heading=plain_label('기록 목록 · 0개','journalCaption'); list_layout.addWidget(self.list_heading)
        self.list=EntryList(); self.list.setAccessibleName('선택 날짜의 기록 목록')
        self.list.setMinimumWidth(0); self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.setUniformItemSizes(True); self.list.setItemDelegate(EntryDelegate(self.list))
        list_layout.addWidget(self.list,1)
        self.empty=plain_label('이 날짜의 기록이\n아직 없습니다.','journalCaption')
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter); list_layout.addWidget(self.empty,1)
        self.body=JournalTextEdit(); self.body.setPlaceholderText('처리한 업무를 자유롭게 적어 주세요. 같은 날짜에 여러 기록을 저장할 수 있습니다.')
        self.body.setAccessibleName('업무일지 내용'); self.body.setMinimumWidth(0)
        self.editor=QWidget()
        editor_layout=QVBoxLayout(self.editor); editor_layout.setContentsMargins(0,0,0,0); editor_layout.setSpacing(8)
        heading=QHBoxLayout()
        self.mode=plain_label('새 기록 작성 중','journalCaption'); self.changed=plain_label('변경 없음','journalChanged')
        # Respect the real pane width after the common sidebar is present.
        # Content-derived minimums keep both columns and the save/delete row
        # reachable; the heading may wrap while the saved-state label stays whole.
        self.mode.setWordWrap(True); self.changed.setWordWrap(False)
        heading.addWidget(self.mode,1); heading.addWidget(self.changed); editor_layout.addLayout(heading)
        self.body_caption=field_label('내용',self.body,required=True);heading.insertWidget(0,self.body_caption)
        editor_layout.addWidget(self.body,1)
        self.status=plain_label('','journalStatus'); self.status.setWordWrap(True); self.status.setMinimumWidth(0)
        self.status.setProperty('failed',False); editor_layout.addWidget(self.status)
        self.split.addWidget(self.list_panel); self.split.addWidget(self.editor); self.split.setSizes([270,730]); self.split.setChildrenCollapsible(False)
        self.split.setStretchFactor(0,27); self.split.setStretchFactor(1,73)
        outer.addWidget(self.split,1)
        actions=QHBoxLayout(); actions.addStretch()
        self.delete_button=control('기록 삭제',self.delete); self.save_button=control('새 기록 저장',self.save)
        self.save_button.setObjectName('journalPrimary')
        actions.addWidget(self.delete_button); actions.addWidget(self.save_button); editor_layout.addLayout(actions)
        self.fill()
        self.body.textChanged.connect(self.buttons); self.day.dateChanged.connect(self.change_day)
        self.list.currentItemChanged.connect(self.select); self.buttons()
        from work_drafts import attach_journal
        attach_journal(self,'entry',actions)

    def dirty(self):return self.body.toPlainText()!=self.original

    def allow_change(self):
        return not self.dirty() or discard_input(self,'작성 중인 업무일지가 저장되지 않았습니다. 저장하려면 계속 작성을 눌러 주세요.')

    def buttons(self):
        self.save_button.setText('새 기록 저장' if self.selected is None else '변경 저장')
        self.save_button.setEnabled(bool(self.body.toPlainText().strip()) and self.dirty())
        self.delete_button.setEnabled(self.selected is not None)
        self.changed.setText(self.failure_label if self.save_failed else '저장하지 않은 변경' if self.dirty() else '변경 없음')
        if not self.save_failed:
            self.status.setText('변경 내용은 아직 저장되지 않았습니다.' if self.dirty() else
                '본문을 작성한 뒤 저장해 주세요.' if self.selected is None else '선택한 기록을 읽거나 수정할 수 있습니다.')
        if hasattr(self,'draft_session'):self.draft_session.save_action.refresh()

    def show_status(self,text,*,failed=False,operation='저장'):
        self.save_failed=failed; self.failure_label=operation+' 실패 · 입력 유지'; self.status.setProperty('failed',failed)
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)
        self.buttons(); self.status.setText(text)

    def fill(self):
        with QSignalBlocker(self.list):
            self.list.clear()
            for row in self.rows.values():self.append(row)
        self.list_heading.setText(f'기록 목록 · {len(self.rows)}개')
        self.list.setVisible(bool(self.rows)); self.empty.setVisible(not self.rows)

    def append(self,row):
        item=QListWidgetItem(row['text']); item.setToolTip(row['text']); item.setData(Qt.ItemDataRole.UserRole,row['id'])
        self.list.addItem(item); return item

    def load(self,key):
        self.save_failed=False; self.status.setProperty('failed',False)
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)
        self.selected=key; self.original=self.rows[key]['text'] if key is not None else ''
        self.body.setPlainText(self.original)
        self.mode.setText('저장된 기록 수정 중' if key is not None else '새 기록 작성 중')
        self.buttons()

    def select(self,item,old):
        if not self.allow_change():
            with QSignalBlocker(self.list):self.list.setCurrentItem(old)
            return
        self.load(item.data(Qt.ItemDataRole.UserRole) if item else None)

    def change_day(self,value):
        day=value.toString('yyyy-MM-dd')
        if day==self.current_day:return
        if not self.allow_change():
            with QSignalBlocker(self.day):self.day.setDate(QDate.fromString(self.current_day,'yyyy-MM-dd'))
            return
        try:rows={r['id']:r for r in self.store.entries(day)}
        except JournalError as exc:
            with QSignalBlocker(self.day):self.day.setDate(QDate.fromString(self.current_day,'yyyy-MM-dd'))
            self.show_status(str(exc),failed=True,operation='조회'); return
        self.rows=rows; self.current_day=day; self.fill(); self.load(None)

    def new(self):
        if not self.allow_change():return
        with QSignalBlocker(self.list):self.list.setCurrentRow(-1)
        self.load(None); self.body.setFocus()

    def save(self):
        text=self.body.toPlainText()
        if self.draft_session.defer_incomplete():return
        if not self.draft_session.begin():return
        try:
            if self.selected is None:key=self.store.add_entry(self.current_day,text)
            else:key=self.selected; self.store.edit_entry(key,text)
        except JournalError as exc:self.show_status(str(exc),failed=True); return
        self.rows[key]={'id':key,'day':self.current_day,'text':text}
        self.fill()
        with QSignalBlocker(self.list):
            for i in range(self.list.count()):
                if self.list.item(i).data(Qt.ItemDataRole.UserRole)==key:self.list.setCurrentRow(i);break
        self.load(key); self.show_status('기록 내용을 저장했습니다.');self.draft_session.finished(key)

    def delete(self):
        if self.selected is None or not delete_confirm(self,'선택한 업무일지 기록'):return
        key=self.selected
        try:self.store.delete_entry(key)
        except JournalError as exc:self.show_status(str(exc),failed=True,operation='삭제'); return
        del self.rows[key]; self.fill(); self.load(None); self.show_status('선택한 기록을 삭제했습니다.')


class JournalPage(QWidget):
    def __init__(self,store):
        super().__init__(); self.store=store; self.setObjectName('workJournal')
        outer=QVBoxLayout(self); outer.setContentsMargins(24,18,24,12); outer.setSpacing(12)
        outer.addWidget(plain_label('업무일지','journalHeading'))
        self.tabs=QTabWidget(); self.tabs.setAccessibleName('업무일지 화면')
        self.todo=TodoPane(store); self.entries=EntriesPane(store)
        self.tabs.addTab(self.todo,'할 일'); self.tabs.addTab(self.entries,'업무일지')
        self.tabs.setCornerWidget(self.entries.date_controls,Qt.Corner.TopRightCorner)
        self.tabs.currentChanged.connect(lambda index:self.entries.date_controls.setVisible(index==1))
        self.tabs.currentChanged.connect(self.fit_common_design)
        self.entries.date_controls.hide(); outer.addWidget(self.tabs,1)
        notice=plain_label('이 기기에 저장 · 출고 백업과 별도 보관','workspaceMuted')
        notice.setToolTip('업무일지와 할 일은 출고 자료의 백업·복원에 포함되지 않습니다.')
        outer.addWidget(notice)
        for first,second in zip((self.entries.day,self.entries.new_button,self.entries.list,self.entries.body,self.entries.delete_button),
                                (self.entries.new_button,self.entries.list,self.entries.body,self.entries.delete_button,self.entries.save_button)):
            QWidget.setTabOrder(first,second)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.property('commonJournalDesign'):
            from .design import fit_spacing
            fit_spacing(self)
            return
        compact=self.width()<800 or self.height()<560
        self.layout().setContentsMargins(24,10 if compact else 18,24,8 if compact else 12)
        self.layout().setSpacing(8 if compact else 12)

    def apply_workspace_theme(self,theme):
        if self.property('commonJournalDesign'):
            self.apply_common_design()
            return
        self._journal_palette = theme.palette()
        self.setPalette(self._journal_palette)
        selected=theme.selection
        accent_text=theme.accent_text
        error_surface='#3D2930' if theme.name=='dark' else '#FFF0F1'
        error_text='#FFBCC5' if theme.name=='dark' else '#A4273A'
        self.setStyleSheet(theme.content_style()+f"""
            QWidget#workJournal {{background:{theme.background};color:{theme.text};}}
            QWidget {{font-size:14px;}}
            QLabel#workspaceMuted {{font-size:12px;color:{theme.muted};}}
            QLabel#journalHeading {{font-size:25px;font-weight:700;}}
            QLabel#journalCaption, QLabel#journalChanged {{font-size:13px;color:{theme.muted};}}
            QLabel#journalChanged {{color:{accent_text};font-size:12px;padding:5px 8px;background:{selected};border-radius:5px;}}
            QLabel#journalStatus {{font-size:12px;color:{theme.muted};padding:4px 2px;}}
            QLabel#journalStatus[failed="true"] {{color:{error_text};background:{error_surface};padding:8px;border-radius:6px;}}
            QTabWidget::pane {{border:0;background:{theme.background};}}
            QTabWidget::tab-bar {{alignment:left;}}
            QTabBar::tab {{font-size:13px;padding:9px 18px;border:0;border-radius:6px;background:{theme.bar};color:{theme.muted};}}
            QTabBar::tab:selected {{background:{selected};color:{accent_text};font-weight:600;}}
            QListWidget {{background:{theme.background};color:{theme.text};border:0;outline:0;}}
            QListWidget::item {{padding:0;border-bottom:1px solid {theme.border};}}
            QListWidget::item:selected {{background:{selected};color:{theme.text};border-left:3px solid {theme.accent};}}
            QPlainTextEdit {{font-size:15px;background:{theme.surface};color:{theme.text};padding:18px;border:1px solid {theme.border};border-radius:8px;}}
            QLineEdit, QDateEdit {{min-height:20px;padding:6px 10px;border-radius:6px;}}
            QPushButton {{font-size:13px;padding:7px 12px;border-radius:6px;}}
            QPushButton#journalPrimary {{background:{theme.accent};color:#10244B;border:1px solid {theme.accent};font-weight:600;}}
            QPushButton#journalPrimary:disabled {{background:{theme.bar};color:{theme.muted};border-color:{theme.border};}}
            QWidget#journalInline {{background:{selected};}}
            QSplitter::handle {{background:{theme.background};}}
        """)
        # QDateEdit computes its minimum before the scoped font and padding exist.
        self.entries.day.ensurePolished()
        self.entries.day.setMinimumWidth(self.entries.day.fontMetrics().horizontalAdvance('0000.00.00')+70)
        self.entries.list.itemDelegate().theme=theme
        self.entries.list.viewport().update()
        self.todo.theme=theme
        with QSignalBlocker(self.todo.list):
            for i in range(self.todo.list.count()):
                item=self.todo.list.item(i); self.todo.paint(item,self.todo.rows[item.data(Qt.ItemDataRole.UserRole)])

    def apply_common_design(self):
        from .design import apply_journal_design
        apply_journal_design(self)

    def fit_common_design(self, *_):
        if self.property('commonJournalDesign'):
            from .design import fit_spacing
            fit_spacing(self)

    def prepare_close(self):
        if not (self.todo.has_input() or self.entries.dirty()):return True
        return discard_input(self,'업무일지에 저장하지 않은 입력이 있습니다. 계속 작성을 누르면 입력을 유지합니다. 입력을 버리고 종료할까요?')
