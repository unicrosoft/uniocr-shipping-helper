"""Existing quick tasks and inline more menu; all writes are caller requests."""
from pathlib import Path
from PySide6.QtCore import Signal,Qt,QSignalBlocker,QSize
from PySide6.QtGui import QIcon,QKeySequence,QShortcut
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QCheckBox,QFrame,QLabel
from uni_ui.design import label,line_edit,button,panel,row,scroll


class TaskLabel(QLabel):
    def __init__(self,text,check):
        super().__init__(text);self.check=check;self.setTextFormat(Qt.TextFormat.PlainText);self.setWordWrap(True);self.setToolTip(text)
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.check.click();event.accept()
        else:super().mouseReleaseEvent(event)


class TodoPanel(QWidget):
    add_requested=Signal()
    edit_requested=Signal(object)
    delete_requested=Signal(object)
    done_requested=Signal(object,bool)

    def __init__(self):
        super().__init__();self.cards={}
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(16)
        self.input=line_edit(placeholder='할 일을 입력하세요');self.input.setAccessibleName('할 일 빠른 입력')
        self.add=button('추가',self.add_requested.emit,primary=True,icon_name='plus');self.input.returnPressed.connect(self.add_requested)
        layout.addWidget(row(self.input,self.add));self.entries=QWidget();self.entries_layout=QVBoxLayout(self.entries)
        self.entries_layout.setContentsMargins(0,0,0,0);self.entries_layout.setSpacing(16);self.entries_layout.addStretch()
        self.area=scroll(self.entries);layout.addWidget(self.area,1);self.notice=label('체크하면 시제품 안에서만 유지됩니다.','muted');layout.addWidget(self.notice)

    def fill(self,tasks):
        for card in self.cards.values():self.entries_layout.removeWidget(card);card.hide();card.deleteLater()
        self.cards={}
        for task in tasks:
            card,content=panel();card.setMinimumHeight(104);content.setContentsMargins(16,16,16,16)
            check=QCheckBox();check.setFixedSize(28,48);check.setAccessibleName(task.title);check.setChecked(task.done)
            title=TaskLabel(task.title,check);more=button('');more.setCheckable(True);more.setFixedSize(48,48)
            more.setIcon(QIcon(str(Path(__file__).resolve().parent/'assets/ellipsis.svg')));more.setAccessibleName('더보기 · '+task.title);more.setToolTip('할 일 수정·삭제')
            more.setIconSize(QSize(24,24))
            more.setStyleSheet('QPushButton:checked {background:#E8F0FF;border:1px solid #155EEF;}')
            content.addWidget(row(check,title,more))
            menu=QFrame();menu.setObjectName('panel');menu_layout=QVBoxLayout(menu);menu_layout.setContentsMargins(8,8,8,8);menu_layout.setSpacing(8)
            edit=button('수정',lambda checked=False,t=task:self.edit_requested.emit(t));delete=button('삭제',lambda checked=False,t=task:self.delete_requested.emit(t),role='danger')
            menu_layout.addWidget(edit);menu_layout.addWidget(delete);menu.setFixedSize(184,120);menu.hide()
            menu_row=row(stretch=True);menu_row.layout().addWidget(menu);menu_row.hide();content.addWidget(menu_row)
            card.check=check;card.saved_done=task.done;card.more=more;card.title=title;card.menu=menu;card.menu_row=menu_row;card.edit=edit;card.delete=delete
            self.cards[task.key]=card;self.entries_layout.insertWidget(self.entries_layout.count()-1,card)
            check.toggled.connect(lambda done,t=task:self.done_requested.emit(t,done))
            more.toggled.connect(lambda opened,key=task.key:self.open_menu(key,opened))
            escape=QShortcut(QKeySequence('Esc'),menu);escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut);escape.activated.connect(lambda b=more:b.setChecked(False))

    def open_menu(self,key,opened):
        for other,c in self.cards.items():
            if other!=key and opened:c.more.setChecked(False)
        card=self.cards[key];card.menu.setVisible(opened);card.menu_row.setVisible(opened)
        if opened:card.edit.setFocus();self.area.ensureWidgetVisible(card.menu,16,16)
