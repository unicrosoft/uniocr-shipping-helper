"""Common calendar painting; immutable occurrences and colors remain caller-owned."""
from PySide6.QtCore import Qt, QRect, QSize, QDate
from PySide6.QtGui import QColor, QPen, QFont
from PySide6.QtWidgets import QStyledItemDelegate, QStyle
from uni_ui.design.assets import design_font
from uni_ui.design.theme import COLORS as C
from .views import OccurrenceDelegate
from .colors import COLORS, TITLE_INK
from .rules import description


class CommonOccurrenceDelegate(OccurrenceDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.two_lines = view.two_lines
        self.text_width = max(1, view.viewport().width()-64)

    @staticmethod
    def check_rect(rect):
        return QRect(rect.x()+12, rect.y()+(rect.height()-24)//2, 24, 24)

    def set_width(self, width):
        self.text_width = max(1, width-64)

    def sizeHint(self, option, index):
        # No calls back into a separate view wrapper during native teardown.
        count = max(len(self.title_lines(index.data(Qt.ItemDataRole.UserRole).event.title,
                    design_font(18,weight), self.text_width, 2))
                    for weight in (QFont.Weight.Normal,QFont.Weight.DemiBold)) if self.two_lines else 1
        return QSize(0, 96 if count>1 else 72)

    def paint(self, painter, option, index):
        item = index.data(Qt.ItemDataRole.UserRole)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        rect = option.rect.adjusted(1, 1, -2, -2)
        painter.fillRect(rect, QColor(C['selected'] if selected else C['auxiliary'] if item.done or hovered else C['surface']))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(C['blue'] if selected else C['control'] if hovered else C['line']), 2 if selected else 1))
        painter.drawRect(rect)
        check = self.check_rect(option.rect)
        painter.setPen(QPen(QColor(C['blue'] if item.done else C['control']), 2))
        painter.setBrush(QColor(C['blue'] if item.done else C['surface']))
        painter.drawRoundedRect(check, 4, 4)
        if item.done:
            painter.setPen(QPen(QColor('white'), 2))
            painter.drawLine(check.x()+5,check.y()+12,check.x()+10,check.y()+17)
            painter.drawLine(check.x()+10,check.y()+17,check.x()+19,check.y()+7)
        area = option.rect.adjusted(48, 8, -8, -8)
        font = design_font(18, QFont.Weight.DemiBold if selected else QFont.Weight.Normal)
        font.setStrikeOut(item.done)
        lines = self.title_lines(item.event.title, font, max(1,area.width()-8), 2 if self.two_lines else 1)
        title = QRect(area.x(),area.y(),area.width(),24*len(lines))
        painter.fillRect(title,QColor(COLORS[item.event.color_key]))
        painter.setFont(font);painter.setPen(QColor(TITLE_INK))
        for i,line in enumerate(lines):painter.drawText(title.x()+4,title.y()+19+i*24,line)
        painter.setFont(design_font(16, QFont.Weight.DemiBold if selected else QFont.Weight.Normal))
        painter.setPen(QColor(C['helper']))
        caption=('완료 기록 보존 · ' if item.archived else '완료 · ' if item.done else '')+description(item.event)
        painter.drawText(area.x(),title.bottom()+22,painter.fontMetrics().elidedText(caption,Qt.TextElideMode.ElideRight,area.width()))
        painter.restore()


class CommonMonthDelegate(QStyledItemDelegate):
    minimum_row_height = 128

    def paint(self, painter, option, index):
        date=index.data(Qt.ItemDataRole.UserRole);context=self.parent().context
        if not date or not date.isValid() or context is None:return
        selected_date,_,_=context
        rows=index.data(Qt.ItemDataRole.UserRole+1) or []
        pending=[r for r in rows if not r.done];done=len(rows)-len(pending)
        selected=date==selected_date;same=date.month()==selected_date.month()
        painter.save();rect=option.rect.adjusted(1,1,-1,-1)
        painter.fillRect(rect,QColor(C['selected'] if selected else C['surface'] if same else C['auxiliary']))
        painter.setPen(QPen(QColor(C['blue'] if selected else C['line']),2 if selected else 1));painter.drawRect(rect)
        painter.setFont(design_font(18,QFont.Weight.DemiBold))
        painter.setPen(QColor(C['text'] if same else C['helper']))
        pill=QRect(rect.x()+8,rect.y()+8,32,28)
        if date==QDate.currentDate():
            painter.fillRect(pill,QColor(C['blue']));painter.setPen(QColor('white'))
        painter.drawText(pill,Qt.AlignmentFlag.AlignCenter,str(date.day()))
        painter.setFont(design_font(16));painter.setPen(QColor(C['helper']))
        if rows:painter.drawText(rect.adjusted(42,10,-8,0),Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignRight,str(len(rows))+'건')
        slots=min(3 if rect.height()>=160 else 2,max(0,(rect.height()-70)//28))
        painter.setFont(design_font(18,QFont.Weight.DemiBold if selected else QFont.Weight.Normal))
        for i,item in enumerate(pending[:slots]):
            title=QRect(rect.x()+8,rect.y()+44+i*28,rect.width()-16,24)
            painter.fillRect(title,QColor(COLORS[item.event.color_key]));painter.setPen(QColor(TITLE_INK))
            text=painter.fontMetrics().elidedText(item.event.title,Qt.TextElideMode.ElideRight,max(1,title.width()-8))
            painter.drawText(title.x()+4,title.y()+19,text)
        extra=len(pending)-min(slots,len(pending))
        caption=('+'+str(extra)+'건' if extra else '')+(' · ' if extra and done else '')+(f'✓ 완료 {done}' if done else '')
        if caption:
            painter.setFont(design_font(16));painter.setPen(QColor(C['helper']))
            painter.drawText(rect.x()+8,rect.bottom()-9,painter.fontMetrics().elidedText(caption,Qt.TextElideMode.ElideRight,rect.width()-16))
        painter.restore()
