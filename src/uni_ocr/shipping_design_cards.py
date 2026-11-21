"""High-visibility drawing only; caller supplies existing status/priority results."""
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QColor,QPen,QFont
from PySide6.QtWidgets import QStyle
from uni_ui.design import COLORS,design_font
from uni_ui.design.tables import font_plan
from shipping_summary import card_arrival,card_hints


def paint_card(painter,option,delegate,row,title,state,kind,selected,warning,complete):
    rect=QRectF(option.rect).adjusted(1,2,-2,-2)
    background='#FFF3C4' if warning else '#eef0f2' if complete else COLORS['selected'] if selected else COLORS['auxiliary'] if option.state&QStyle.StateFlag.State_MouseOver else COLORS['surface']
    painter.fillRect(rect,QColor(background))
    if selected:
        # A legacy delegate brush is still active on entry. The selection border
        # must not refill the row with that earlier theme's background.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(COLORS['blue']),2));painter.drawRect(rect.adjusted(1,1,-1,-1))
    fg='#503B13' if warning else COLORS['helper'] if complete or row['status']!='active' else COLORS['text']
    def text(value,x,y,width,size=16,color=fg):
        font=design_font(size,QFont.Weight.DemiBold if selected else QFont.Weight.Normal)
        painter.setFont(font);painter.setPen(QColor(color))
        for dx,dy,part in font_plan(value,font.toString(),max(1,int(width)),24,int(Qt.AlignmentFlag.AlignLeft)):
            painter.drawText(QPointF(x+dx,y+dy),part)
    reserve=design_font(16,QFont.Weight.DemiBold)
    from PySide6.QtGui import QFontMetrics
    badge_width=QFontMetrics(reserve).horizontalAdvance(state)+24
    x=rect.left()+16;width=rect.width()-32;y=rect.top()+12
    text(title,x,y,max(1,width-badge_width-16),18)
    colors={'active':('waiting_bg','waiting'),'completed':('success_bg','success'),'cancelled':('cancelled_bg','cancelled'),
            'urgent':('danger_bg','danger'),'attention':('warning_bg','warning'),'dispatch':('info_bg','info')}
    bg,ink=colors[kind];badge=QRectF(rect.right()-badge_width-16,y-2,badge_width,32)
    painter.fillRect(badge,QColor(COLORS[bg]));text(state,badge.left()+12,badge.top()+4,badge.width()-24,16,COLORS[ink])
    if delegate.search:
        lines=[r[0] for r in delegate.search_lines(row)]
    else:lines=[card_arrival(row),card_hints(row)]
    if warning:lines.append(' · '.join(row['proof_status']['reasons']))
    if not delegate.search and row.get('delivery_scope_caption'):lines.append(row['delivery_scope_caption'])
    for index,value in enumerate(lines):text(value,x,y+36+index*28,width)
