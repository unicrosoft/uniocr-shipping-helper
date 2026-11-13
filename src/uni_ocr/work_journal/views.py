"""Notebook presentation only: painted rows and one reusable inline editor."""
from PySide6.QtCore import Qt, QSize, QRect
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import (QStyledItemDelegate, QStyleOptionViewItem,
    QStyleOptionButton, QStyle, QListWidget, QAbstractItemView)


class TodoDelegate(QStyledItemDelegate):
    def __init__(self, pane):
        super().__init__(pane.list)
        self.pane = pane

    @staticmethod
    def action_rects(rect):
        width = 48
        delete = QRect(rect.right()-width-9, rect.center().y()-15, width, 30)
        edit = QRect(delete.left()-width-5, delete.top(), width, 30)
        return edit, delete

    def sizeHint(self, option, index):
        return QSize(180, 52)

    def paint(self, painter, option, index):
        pane = self.pane
        editing = pane.editing and pane.selected == index.data(Qt.ItemDataRole.UserRole)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        edit, delete = self.action_rects(option.rect)
        text=opt.text
        opt.text = ''
        option.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, option.widget)
        if editing:
            return
        text_rect=QRect(option.rect.left()+34,option.rect.top(),max(0,edit.left()-option.rect.left()-42),option.rect.height())
        painter.save();painter.setClipRect(text_rect);painter.setFont(opt.font);painter.setPen(opt.palette.text().color())
        text=painter.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,text_rect.width())
        painter.drawText(text_rect,Qt.AlignmentFlag.AlignVCenter,text);painter.restore()
        for text, rect in (('수정', edit), ('삭제', delete)):
            button = QStyleOptionButton()
            button.rect = rect
            button.text = text
            button.palette = option.palette
            button.fontMetrics = option.fontMetrics
            button.state = QStyle.StateFlag.State_Enabled
            pane.list.style().drawControl(QStyle.ControlElement.CE_PushButton, button, painter, pane.list)

class TodoList(QListWidget):
    def __init__(self, pane):
        super().__init__()
        self.pane = pane
        self.pressed_action = None
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().valueChanged.connect(lambda _: pane.position_editor())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.pane.position_editor()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_F2, Qt.Key.Key_Delete) and self.currentRow() >= 0:
            self.pane.row_action(self.currentRow(), 'edit' if event.key() == Qt.Key.Key_F2 else 'delete')
            event.accept()
            return
        super().keyPressEvent(event)

    def action_at(self, point):
        item=self.itemAt(point)
        if item is None:return None
        for action,rect in zip(('edit','delete'),TodoDelegate.action_rects(self.visualItemRect(item))):
            if rect.contains(point):return self.row(item),action
        return None

    def mousePressEvent(self, event):
        self.pressed_action=self.action_at(event.position().toPoint()) if event.button()==Qt.MouseButton.LeftButton else None
        if self.pressed_action is not None:
            # Selecting on press then editing on release would ask twice about an old draft.
            event.accept();return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        action=self.pressed_action;self.pressed_action=None
        if action is not None:
            if event.button()==Qt.MouseButton.LeftButton and self.action_at(event.position().toPoint())==action:
                self.pane.row_action(*action)
            event.accept();return
        super().mouseReleaseEvent(event)


class EntryDelegate(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.preview_width = 160
        self.theme = None

    def sizeHint(self, option, index):
        # Qt can query this virtual during layout/teardown. Do not re-enter
        # the view's C++ wrapper from this callback (frozen restart crash).
        return QSize(self.preview_width, 76)

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        lines = [line.strip() for line in index.data().splitlines() if line.strip()]
        opt.text = ''
        option.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, option.widget)
        rect = option.rect.adjusted(12, 10, -12, -8)
        painter.save()
        painter.setClipRect(rect)
        font = QFont(option.font)
        font.setPixelSize(14)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(option.palette.text().color())
        title = painter.fontMetrics().elidedText(lines[0] if lines else '', Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(QRect(rect.left(), rect.top(), rect.width(), 25), Qt.AlignmentFlag.AlignVCenter, title)
        font.setPixelSize(12)
        font.setBold(False)
        painter.setFont(font)
        theme = self.theme
        if theme:
            painter.setPen(QColor(theme.muted))
        preview = painter.fontMetrics().elidedText(lines[1] if len(lines)>1 else '', Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(QRect(rect.left(), rect.top()+27, rect.width(), 22), Qt.AlignmentFlag.AlignVCenter, preview)
        painter.restore()


class EntryList(QListWidget):
    def __init__(self):
        super().__init__()
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
