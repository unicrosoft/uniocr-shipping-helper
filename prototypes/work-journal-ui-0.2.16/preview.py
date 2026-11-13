"""UI-only notebook proposal. Synthetic RAM data; no product imports or database."""
import argparse
import sys

from PySide6.QtCore import Qt, QDate, QSize, QSignalBlocker, QRect, QPoint
from PySide6.QtGui import QColor, QFont, QPalette, QShortcut, QKeySequence, QPen
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPlainTextEdit, QListWidget, QListWidgetItem, QSplitter,
    QStackedWidget, QDateEdit, QMessageBox, QStyledItemDelegate, QStyle,
)


def isolated(event, args):
    if event in {'sqlite3.connect', 'socket.connect', 'socket.bind'}:
        raise PermissionError('This UI prototype cannot access databases or network services.')


sys.addaudithook(isolated)

COLORS = {
    'dark': dict(bg='#171B23', bar='#222733', surface='#303846', text='#F1F3F8',
                 muted='#A9B3C5', border='#3D4759', selected='#253750', blue='#699BF7',
                 error_bg='#3D2930', error='#FFBCC5'),
    'light': dict(bg='#F3F5F9', bar='#E8ECF3', surface='#FFFFFF', text='#202735',
                  muted='#5C687C', border='#D6DDE8', selected='#E7EFFF', blue='#366AC5',
                  error_bg='#FFF0F1', error='#A4273A'),
}

DAY = '2026-11-13'
SAMPLE = [
    '오전 업무 정리\n공유받은 자료를 정리하고 확인이 필요한 내용을 메모했다.\n\n처리한 내용\n• 요청 자료 확인\n• 일정 변경 내용 확인\n• 다음 작업에 필요한 메모 정리\n\n추가로 확인할 내용은 다음 기록에 이어 작성한다.',
    '회의 내용 정리\n논의한 내용을 문서로 정리했다.\n확인된 내용과 추가 확인 사항을 나누어 적었다.',
    '거래처 문의 내용 기록\n전화로 전달받은 요청 내용을 기록했다.\n회신 전 다시 확인할 내용을 메모했다.',
    '오후 업무 정리\n오늘 처리한 업무를 확인했다.\n내일 이어서 볼 자료를 정리했다.',
    '마감 전 확인 내용\n빠뜨린 기록이 없는지 확인했다.\n정리한 자료의 저장 여부를 확인했다.',
    '내일 이어서 확인할 내용\n아직 답변을 받지 못한 문의 내용을 남겼다.',
]
SCENES = ('normal', 'many', 'empty', 'long', 'dirty', 'failure', 'todos', 'todo-edit')


def label(text='', name='', wrap=False):
    value = QLabel(text); value.setObjectName(name); value.setWordWrap(wrap)
    value.setMinimumWidth(0)
    value.setTextFormat(Qt.TextFormat.PlainText)
    return value


def button(text, callback, name=''):
    value = QPushButton(text); value.setObjectName(name); value.clicked.connect(callback)
    value.setMinimumHeight(34)
    return value


class RecordDelegate(QStyledItemDelegate):
    def __init__(self, owner):
        super().__init__(owner.records); self.owner = owner

    def sizeHint(self, option, index):
        return QSize(160, 76)

    def paint(self, painter, option, index):
        c = COLORS[self.owner.theme]
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save()
        r = option.rect.adjusted(0, 2, -2, -2)
        if selected:
            painter.fillRect(r, QColor(c['selected']))
            painter.fillRect(QRect(r.x(), r.y(), 3, r.height()), QColor(c['blue']))
        lines = [line.strip() for line in index.data().splitlines() if line.strip()]
        rect = r.adjusted(14, 12, -12, -8); painter.setClipRect(rect)
        font = QFont('Malgun Gothic'); font.setPixelSize(14); font.setBold(True)
        painter.setFont(font); painter.setPen(QColor(c['text']))
        title = painter.fontMetrics().elidedText(lines[0] if lines else '', Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect.x(), rect.y()+17, title)
        font.setPixelSize(12); font.setBold(False); painter.setFont(font); painter.setPen(QColor(c['muted']))
        preview = painter.fontMetrics().elidedText(lines[1] if len(lines)>1 else '', Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect.x(), rect.y()+41, preview)
        painter.restore()


class TodoList(QListWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.action=None

    def resizeEvent(self,event):
        super().resizeEvent(event);self.owner.position_todo()

    def action_at(self,point):
        item=self.itemAt(point)
        if item is None:return None
        for name,rect in zip(('edit','delete'),TodoDelegate.actions(self.visualItemRect(item))):
            if rect.contains(point):return self.row(item),name

    def mousePressEvent(self,event):
        self.action=self.action_at(event.position().toPoint()) if event.button()==Qt.MouseButton.LeftButton else None
        if self.action is not None:event.accept();return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        action=self.action;self.action=None
        if action is not None:
            if event.button()==Qt.MouseButton.LeftButton and self.action_at(event.position().toPoint())==action:
                row,name=action;self.setCurrentRow(row)
                if self.currentRow()==row:
                    self.owner.edit_todo() if name=='edit' else self.owner.delete_todo()
            event.accept();return
        super().mouseReleaseEvent(event)


class TodoDelegate(QStyledItemDelegate):
    def __init__(self,owner):super().__init__(owner.todos);self.owner=owner

    @staticmethod
    def actions(rect):
        return (QRect(rect.right()-110,rect.center().y()-15,48,30),QRect(rect.right()-56,rect.center().y()-15,48,30))

    def sizeHint(self,option,index):return QSize(200,52)

    def paint(self,painter,option,index):
        from PySide6.QtWidgets import QStyleOptionViewItem
        opt=QStyleOptionViewItem(option);self.initStyleOption(opt,index);text=opt.text;opt.text=''
        option.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem,opt,painter,option.widget)
        if index.data(Qt.ItemDataRole.CheckStateRole)==Qt.CheckState.Checked.value:
            indicator=option.widget.style().subElementRect(QStyle.SubElement.SE_ItemViewItemCheckIndicator,opt,option.widget)
            painter.save();painter.setPen(QPen(QColor('#10244B'),2))
            painter.drawLine(QPoint(indicator.left()+3,indicator.center().y()),QPoint(indicator.left()+6,indicator.bottom()-3))
            painter.drawLine(QPoint(indicator.left()+6,indicator.bottom()-3),QPoint(indicator.right()-2,indicator.top()+3));painter.restore()
        if self.owner.editing_todo==index.row():return
        c=COLORS[self.owner.theme];edit,delete=self.actions(option.rect)
        rect=option.rect.adjusted(36,0,-122,0)
        painter.save();painter.setFont(opt.font);painter.setPen(QColor(c['text']))
        text=painter.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,rect.width())
        painter.drawText(rect,Qt.AlignmentFlag.AlignVCenter,text)
        font=QFont(opt.font);font.setStrikeOut(False);font.setPixelSize(12);painter.setFont(font)
        painter.setPen(QColor(c['muted']))
        for word,area in (('수정',edit),('삭제',delete)):
            painter.drawText(area,Qt.AlignmentFlag.AlignCenter,word)
        painter.restore()


class Preview(QWidget):
    def __init__(self, theme='dark', scene='normal'):
        super().__init__(); self.theme = theme; self.scene = scene
        self.data = {}; self.todo_data = []; self.selected = None; self.original = ''
        self.failed = False; self.active = 'journal'; self.narrow = False; self.editing_todo = None
        self.setWindowTitle('업무돌이 0.2.16 · 업무일지 UI 시안 · 합성 자료 전용')
        self.setMinimumSize(640, 480); self.resize(1220, 800)
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        shell = QFrame(); shell.setObjectName('shell'); shell_row = QHBoxLayout(shell)
        shell_row.setContentsMargins(18, 0, 18, 0); shell_row.setSpacing(20)
        shell_row.addWidget(label('업무돌이', 'brand'))
        self.modules = label('홈     출고도우미     UniOCR', 'muted'); shell_row.addWidget(self.modules)
        shell_row.addWidget(label('업무일지', 'activeModule')); shell_row.addStretch()
        self.theme_button = button('라이트 보기', self.flip_theme, 'quiet'); shell_row.addWidget(self.theme_button)
        root.addWidget(shell)
        main = QWidget(); main.setObjectName('main'); layout = QVBoxLayout(main); self.content_layout=layout
        layout.setContentsMargins(24, 18, 24, 12); layout.setSpacing(14)
        heading = QHBoxLayout(); heading.addWidget(label('업무일지', 'title')); heading.addStretch()
        self.prototype = label('UI 시안 · 합성 자료', 'muted'); heading.addWidget(self.prototype); layout.addLayout(heading)
        toolbar = QHBoxLayout(); toolbar.setSpacing(8)
        self.todo_button = button('할 일', lambda: self.change_mode('todo'), 'segment')
        self.journal_button = button('업무일지', lambda: self.change_mode('journal'), 'segment')
        self.todo_button.setCheckable(True); self.journal_button.setCheckable(True)
        toolbar.addWidget(self.todo_button); toolbar.addWidget(self.journal_button); toolbar.addStretch()
        self.day = QDateEdit(QDate.fromString(DAY, 'yyyy-MM-dd')); self.day.setCalendarPopup(True)
        self.day.setDisplayFormat('yyyy.MM.dd'); self.day.setFixedWidth(154); self.day.setMinimumHeight(34)
        self.day.dateChanged.connect(self.change_day); toolbar.addWidget(self.day)
        self.new_button = button('+ 새 기록', self.new_record); toolbar.addWidget(self.new_button)
        layout.addLayout(toolbar)
        self.stack = QStackedWidget(); layout.addWidget(self.stack, 1)
        journal = QWidget(); journal_layout = QVBoxLayout(journal); journal_layout.setContentsMargins(0, 0, 0, 0)
        self.split = QSplitter(Qt.Orientation.Horizontal); self.split.setHandleWidth(16); self.split.setChildrenCollapsible(False)
        left = QFrame(); left.setObjectName('recordPanel'); left.setMinimumWidth(178)
        left_layout = QVBoxLayout(left); left_layout.setContentsMargins(0, 0, 0, 0); left_layout.setSpacing(8)
        self.list_heading = label('', 'panelHeading'); left_layout.addWidget(self.list_heading)
        self.records = QListWidget(); self.records.setObjectName('records'); self.records.setMinimumWidth(0)
        self.records.setUniformItemSizes(True); self.records.setItemDelegate(RecordDelegate(self))
        self.records.currentRowChanged.connect(self.select_record); left_layout.addWidget(self.records, 1)
        self.empty = label('이 날짜의 기록이\n아직 없습니다.', 'empty', True); self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left_layout.addWidget(self.empty, 1)
        right = QFrame(); right.setObjectName('editorPanel'); right.setMinimumWidth(330)
        right_layout = QVBoxLayout(right); right_layout.setContentsMargins(0, 0, 0, 0); right_layout.setSpacing(8)
        edit_heading = QHBoxLayout(); self.mode = label('저장된 기록 수정 중', 'panelHeading')
        self.state = label('저장됨', 'state'); edit_heading.addWidget(self.mode, 1); edit_heading.addWidget(self.state)
        right_layout.addLayout(edit_heading)
        self.body = QPlainTextEdit(); self.body.setMinimumWidth(0)
        self.body.setPlaceholderText('처리한 업무를 자유롭게 적어 주세요.\n같은 날짜에 여러 기록을 남길 수 있습니다.')
        self.body.textChanged.connect(self.update_state); right_layout.addWidget(self.body, 1)
        self.notice = label('', 'notice', True); self.notice.setMinimumHeight(38); right_layout.addWidget(self.notice)
        actions = QHBoxLayout(); actions.setContentsMargins(0, 0, 0, 0); actions.setSpacing(8)
        actions.addStretch(); self.delete_button = button('기록 삭제', self.delete_record, 'quiet')
        self.save_button = button('변경 저장', self.save_record, 'primary')
        actions.addWidget(self.delete_button); actions.addWidget(self.save_button); right_layout.addLayout(actions)
        self.split.addWidget(left); self.split.addWidget(right); self.split.setSizes([300, 830])
        self.split.setStretchFactor(0, 27); self.split.setStretchFactor(1, 73); journal_layout.addWidget(self.split)
        self.stack.addWidget(journal)
        todo = QWidget(); todo_layout = QVBoxLayout(todo); todo_layout.setContentsMargins(0, 0, 0, 0)
        todo_layout.setSpacing(12)
        add_row = QHBoxLayout(); self.todo_input = QLineEdit(); self.todo_input.setPlaceholderText('할 일을 입력하고 Enter')
        self.todo_add = button('추가', self.add_todo, 'primary'); add_row.addWidget(self.todo_input, 1); add_row.addWidget(self.todo_add)
        todo_layout.addLayout(add_row); todo_layout.addWidget(label('체크하면 바로 반영 · 수정 F2 · 삭제 Delete', 'muted'))
        self.todos = TodoList(self); self.todos.setItemDelegate(TodoDelegate(self)); self.todos.setObjectName('todos'); self.todos.itemChanged.connect(self.toggle_todo)
        self.todos.currentRowChanged.connect(self.pick_todo); todo_layout.addWidget(self.todos, 1)
        self.todo_edit = QWidget(self.todos.viewport()); self.todo_edit.setObjectName('inline'); er = QHBoxLayout(self.todo_edit); er.setContentsMargins(0, 0, 0, 0)
        self.todo_edit_text = QLineEdit(); er.addWidget(self.todo_edit_text, 1)
        self.todo_save = button('저장', self.save_todo, 'primary'); er.addWidget(self.todo_save)
        er.addWidget(button('취소', self.cancel_todo)); self.todo_edit.hide()
        self.todos.verticalScrollBar().valueChanged.connect(self.position_todo)
        self.todo_status = label('', 'muted');todo_layout.addWidget(self.todo_status)
        self.todo_input.returnPressed.connect(self.add_todo); self.todo_input.textChanged.connect(lambda: self.todo_add.setEnabled(bool(self.todo_input.text().strip())))
        self.todo_edit_text.returnPressed.connect(self.save_todo)
        self.todo_edit_text.textChanged.connect(lambda: self.todo_save.setEnabled(bool(self.todo_edit_text.text().strip()) and self.todo_changed()))
        self.stack.addWidget(todo)
        layout.addWidget(label('이 기기에 저장 · 출고 백업과 별도 보관', 'muted'))
        root.addWidget(main, 1)
        footer = QFrame(); footer.setObjectName('shell'); fr = QHBoxLayout(footer); fr.setContentsMargins(18, 6, 18, 6)
        fr.addWidget(label('시안에서 변경한 내용은 닫으면 사라집니다.', 'muted')); fr.addStretch()
        self.version = label('업무돌이 0.2.16 · UI 검토', 'muted'); fr.addWidget(self.version); root.addWidget(footer)
        self.edit_shortcut = QShortcut(QKeySequence('F2'), self.todos); self.edit_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); self.edit_shortcut.activated.connect(self.edit_todo)
        self.delete_shortcut = QShortcut(QKeySequence('Delete'), self.todos); self.delete_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); self.delete_shortcut.activated.connect(self.delete_todo)
        self.configure(scene); self.apply_theme()

    def apply_theme(self):
        c = COLORS[self.theme]; palette = QPalette()
        for role, value in ((QPalette.ColorRole.Window,c['bg']), (QPalette.ColorRole.WindowText,c['text']),
                            (QPalette.ColorRole.Base,c['surface']), (QPalette.ColorRole.Text,c['text']),
                            (QPalette.ColorRole.Button,c['bar']), (QPalette.ColorRole.ButtonText,c['text']),
                            (QPalette.ColorRole.Highlight,c['blue']), (QPalette.ColorRole.HighlightedText,'#10244B'),
                            (QPalette.ColorRole.ToolTipBase,c['surface']), (QPalette.ColorRole.ToolTipText,c['text'])):
            palette.setColor(role,QColor(value))
        self.setPalette(palette)
        self.setStyleSheet(f'''
            QWidget {{font-family:"Malgun Gothic";font-size:14px;color:{c['text']};}}
            Preview, QWidget#main {{background:{c['bg']};}}
            QFrame#shell {{background:{c['bar']};}}
            QWidget#inline {{background:{c['selected']};}}
            QLabel {{background:transparent;}}
            QLabel#brand {{font-size:16px;font-weight:700;}}
            QLabel#activeModule {{color:{c['blue']};font-weight:600;padding:14px 8px;border-top:2px solid {c['blue']};}}
            QLabel#title {{font-size:25px;font-weight:700;}}
            QLabel#muted {{font-size:12px;color:{c['muted']};}}
            QLabel#panelHeading {{font-size:13px;font-weight:600;padding:7px 0;color:{c['muted']};}}
            QLabel#state {{font-size:12px;color:{c['blue']};padding:5px 9px;background:{c['selected']};border-radius:5px;}}
            QLabel#empty {{color:{c['muted']};font-size:13px;}}
            QLabel#notice {{color:{c['muted']};font-size:12px;padding:0 2px;}}
            QLabel#notice[failed="true"] {{color:{c['error']};background:{c['error_bg']};border-radius:6px;padding:8px;}}
            QPushButton {{background:{c['bar']};border:1px solid {c['border']};padding:0 12px;border-radius:6px;font-size:13px;}}
            QPushButton:hover {{border-color:{c['blue']};}}
            QPushButton:focus {{border:2px solid {c['blue']};}}
            QPushButton#segment {{border:0;min-width:56px;background:{c['bar']};}}
            QPushButton#segment:checked {{background:{c['selected']};color:{c['blue']};font-weight:700;}}
            QPushButton#quiet {{background:transparent;}}
            QPushButton#primary {{background:{c['blue']};color:{'#10244B' if self.theme=='dark' else '#FFFFFF'};border-color:{c['blue']};font-weight:700;}}
            QPushButton:disabled, QPushButton#primary:disabled {{background:{c['bar']};color:{c['muted']};border-color:{c['border']};}}
            QLineEdit, QDateEdit {{background:{c['surface']};border:1px solid {c['border']};border-radius:6px;padding:8px;color:{c['text']};}}
            QDateEdit {{padding:4px 8px;}}
            QPlainTextEdit {{background:{c['surface']};color:{c['text']};border:1px solid {c['border']};border-radius:8px;padding:18px;font-size:15px;selection-background-color:{c['blue']};selection-color:#10244B;}}
            QPlainTextEdit:focus {{border-color:{c['blue']};}}
            QListWidget {{background:{c['bg']};border:0;outline:0;}}
            QListWidget#todos::item {{padding:14px 12px;border-bottom:1px solid {c['border']};}}
            QListWidget#todos::item:selected {{background:{c['selected']};border-left:3px solid {c['blue']};}}
            QListWidget::indicator {{width:15px;height:15px;border:1px solid {c['muted']};border-radius:3px;background:{c['surface']};}}
            QListWidget::indicator:checked {{background:{c['blue']};border-color:{c['blue']};}}
            QSplitter::handle {{background:{c['bg']};}}
            QScrollBar:vertical {{width:10px;background:{c['bg']};margin:2px;}}
            QScrollBar::handle:vertical {{background:{c['border']};min-height:24px;border-radius:4px;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
            QMessageBox {{background:{c['bg']};}}
            QCalendarWidget QWidget {{background:{c['surface']};color:{c['text']};}}
            QToolTip {{background:{c['surface']};color:{c['text']};border:1px solid {c['border']};}}
        ''')
        self.theme_button.setText('라이트 보기' if self.theme=='dark' else '다크 보기'); self.records.viewport().update()

    def flip_theme(self):
        self.theme = 'light' if self.theme=='dark' else 'dark'; self.apply_theme()

    def configure(self, scene):
        self.scene=scene; self.failed=False
        entries=list(SAMPLE)
        if scene=='many': entries=[f'업무 기록 {i+1:02d}\n확인한 내용과 처리 내용을 기록했다.\n\n추가 확인 사항을 정리했다.' for i in range(32)]
        if scene=='long': entries[0]='긴 업무 기록\n\n'+'\n\n'.join(f'{i+1}. 처리 내용\n자료를 확인하고 전달받은 내용을 기록했다. 긴 기록은 편집창 안에서 스크롤하며 저장·삭제 버튼은 아래에 유지된다.' for i in range(24))
        if scene=='empty': entries=[]
        self.data={DAY:entries}; self.current_day=DAY
        with QSignalBlocker(self.day): self.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'))
        self.fill_records(); self.load_record(0 if entries else -1)
        self.todo_data=[['오늘 확인할 자료 정리',False],['전달받은 요청 내용 확인',False],['회의 메모 작성',True],['내일 이어서 할 업무 기록',False],['처리한 자료 저장 여부 확인',True]]
        self.fill_todos(); self.change_mode('todo' if scene.startswith('todo') else 'journal')
        if scene in ('dirty','failure'): self.body.appendPlainText('\n추가 확인 내용을 이어서 작성하고 있다.')
        if scene=='failure': self.failed=True; self.update_state()
        if scene=='todo-edit': self.todos.setCurrentRow(1); self.edit_todo(); self.todo_edit_text.setText('전달받은 요청 내용과 회신 사항 확인')

    def fill_records(self):
        with QSignalBlocker(self.records):
            self.records.clear()
            for text in self.data.get(self.current_day,[]):
                item=QListWidgetItem(text); item.setToolTip(text); self.records.addItem(item)
        count=self.records.count(); self.list_heading.setText(f'기록 목록  ·  {count}개')
        self.records.setVisible(bool(count)); self.empty.setVisible(not count)

    def dirty(self): return self.body.toPlainText()!=self.original

    def confirm(self, title, text, action):
        box=QMessageBox(self); box.setWindowTitle(title); box.setText(text)
        box.setTextFormat(Qt.TextFormat.PlainText); box.setOption(QMessageBox.Option.DontUseNativeDialog,True)
        yes=box.addButton(action,QMessageBox.ButtonRole.DestructiveRole)
        no=box.addButton('계속 작성' if action=='입력 버리기' else '취소',QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no); box.exec(); return box.clickedButton() is yes

    def allow(self):
        return not self.dirty() or self.confirm('입력 내용 보관','저장하지 않은 기록이 있습니다. 저장하려면 계속 작성을 눌러 주세요.','입력 버리기')

    def load_record(self,index):
        self.selected=index if index>=0 else None
        self.original=self.data.get(self.current_day,[])[index] if index>=0 else ''
        with QSignalBlocker(self.records): self.records.setCurrentRow(index)
        self.body.setPlainText(self.original); self.failed=False; self.update_state()

    def select_record(self,index):
        if index==self.selected:return
        if not self.allow():
            with QSignalBlocker(self.records):self.records.setCurrentRow(self.selected if self.selected is not None else -1)
            return
        self.load_record(index)

    def change_day(self,value):
        if not self.allow():
            with QSignalBlocker(self.day):self.day.setDate(QDate.fromString(self.current_day,'yyyy-MM-dd'))
            return
        self.current_day=value.toString('yyyy-MM-dd'); self.fill_records(); self.load_record(-1)

    def update_state(self):
        dirty=self.dirty()
        self.mode.setText('새 기록 작성 중' if self.selected is None else '저장된 기록 수정 중')
        self.state.setText('저장 실패 · 입력 유지' if self.failed else '미저장' if dirty else '새 기록' if self.selected is None else '저장됨')
        self.notice.setText('저장하지 못했습니다. 기존 기록과 입력은 유지됩니다. 저장 위치와 여유 공간을 확인한 뒤 다시 시도해 주세요.' if self.failed else
                            '변경 내용은 아직 저장되지 않았습니다.' if dirty else '본문을 작성한 뒤 저장해 주세요.' if self.selected is None else '선택한 기록을 읽거나 수정할 수 있습니다.')
        self.notice.setProperty('failed',self.failed); self.notice.style().unpolish(self.notice); self.notice.style().polish(self.notice)
        self.save_button.setText('새 기록 저장' if self.selected is None else '변경 저장')
        self.save_button.setEnabled(bool(self.body.toPlainText().strip()) and dirty)
        self.delete_button.setEnabled(self.selected is not None)

    def new_record(self):
        if self.allow():self.load_record(-1);self.body.setFocus()

    def save_record(self):
        if not self.save_button.isEnabled():return
        if self.scene=='failure':self.failed=True;self.update_state();return
        text=self.body.toPlainText(); rows=self.data.setdefault(self.current_day,[])
        if self.selected is None:rows.append(text);index=len(rows)-1
        else:index=self.selected;rows[index]=text
        self.fill_records();self.load_record(index)
        self.notice.setText('시안 메모리에 반영했습니다. 실제 파일에는 저장하지 않습니다.')

    def delete_record(self):
        if self.selected is None:return
        if not self.confirm('삭제 확인','선택한 업무일지 기록을 삭제할까요? 이 항목만 삭제하며 되돌릴 수 없습니다.','삭제'):return
        del self.data[self.current_day][self.selected];self.fill_records();self.load_record(-1)

    def todo_changed(self):
        row=self.editing_todo
        return row is not None and 0<=row<len(self.todo_data) and self.todo_edit_text.text()!=self.todo_data[row][0]

    def fill_todos(self):
        with QSignalBlocker(self.todos):
            self.todos.clear()
            for text,done in self.todo_data:
                item=QListWidgetItem(text);item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if done else Qt.CheckState.Unchecked)
                font=item.font();font.setStrikeOut(done);item.setFont(font);self.todos.addItem(item)
        self.todo_add.setEnabled(bool(self.todo_input.text().strip()));self.pick_todo(-1)

    def add_todo(self):
        text=self.todo_input.text()
        if not text.strip():return
        item=QListWidgetItem(text);item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
        with QSignalBlocker(self.todos):item.setCheckState(Qt.CheckState.Unchecked);self.todos.addItem(item)
        self.todo_data.append([text,False]);self.todo_input.clear();self.todo_status.setText('할 일을 추가했습니다 · 시안 메모리')

    def toggle_todo(self,item):
        row=self.todos.row(item);done=item.checkState()==Qt.CheckState.Checked;self.todo_data[row][1]=done
        font=item.font();font.setStrikeOut(done)
        with QSignalBlocker(self.todos):item.setFont(font)
        self.todo_status.setText('완료 상태를 반영했습니다 · 시안 메모리')

    def pick_todo(self,index):
        if self.todo_changed() and not self.confirm('입력 내용 보관','수정 중인 할 일 내용이 저장되지 않았습니다.','입력 버리기'):
            with QSignalBlocker(self.todos):self.todos.setCurrentRow(self.editing_todo)
            return
        self.editing_todo=None
        self.todo_edit.hide();self.todos.viewport().update()

    def edit_todo(self):
        row=self.todos.currentRow()
        if row<0:return
        self.editing_todo=row
        self.todo_edit_text.setText(self.todo_data[row][0]);self.position_todo();self.todo_edit_text.setFocus();self.todo_edit_text.selectAll()

    def position_todo(self,*_):
        if self.editing_todo is None:return
        item=self.todos.item(self.editing_todo)
        rect=self.todos.visualItemRect(item).adjusted(36,6,-6,-6)
        self.todo_edit.setGeometry(rect);self.todo_edit.setVisible(rect.intersects(self.todos.viewport().rect()));self.todo_edit.raise_()

    def save_todo(self):
        row=self.editing_todo
        if row is None or not self.todo_changed() or not self.todo_edit_text.text().strip():return
        self.todo_data[row][0]=self.todo_edit_text.text();self.editing_todo=None;self.todo_edit.hide();self.fill_todos()
        self.todo_status.setText('할 일 수정을 반영했습니다 · 시안 메모리')

    def cancel_todo(self):
        if self.todo_changed() and not self.confirm('입력 내용 보관','수정 중인 할 일 내용을 버릴까요?','입력 버리기'):return
        self.editing_todo=None;self.todo_edit.hide();self.todos.viewport().update()

    def delete_todo(self):
        row=self.todos.currentRow()
        if row>=0 and self.confirm('삭제 확인','선택한 할 일을 삭제할까요? 이 항목만 삭제합니다.','삭제'):
            del self.todo_data[row];self.editing_todo=None;self.todo_edit.hide();self.fill_todos()

    def change_mode(self,mode):
        # Same module's two panes keep their RAM input, just like the product.
        self.active=mode;self.stack.setCurrentIndex(0 if mode=='journal' else 1)
        self.journal_button.setChecked(mode=='journal');self.todo_button.setChecked(mode=='todo')
        self.day.setVisible(mode=='journal');self.new_button.setVisible(mode=='journal')

    def resizeEvent(self,event):
        super().resizeEvent(event);narrow=self.width()<800
        self.modules.setVisible(not narrow);self.prototype.setVisible(not narrow);self.version.setVisible(not narrow)
        compact=narrow or self.height()<620
        self.content_layout.setContentsMargins(24,10 if compact else 18,24,8 if compact else 12)
        self.content_layout.setSpacing(8 if compact else 14)
        if narrow!=self.narrow:
            self.narrow=narrow
            self.split.setSizes([184,398] if narrow else [300,830])
        self.position_todo()

    def closeEvent(self,event):
        if not self.allow():event.ignore();return
        if (self.todo_input.text() or self.todo_changed()) and not self.confirm('입력 내용 보관','할 일에 저장하지 않은 입력이 있습니다.','입력 버리기'):
            event.ignore();return
        event.accept()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--theme',choices=COLORS,default='dark');parser.add_argument('--scene',choices=SCENES,default='normal')
    args=parser.parse_args();app=QApplication(sys.argv);app.setStyle('Fusion')
    window=Preview(args.theme,args.scene);window.show();return app.exec()


if __name__=='__main__':raise SystemExit(main())
