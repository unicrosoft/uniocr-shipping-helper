"""Small native widgets for the list-preserving review screen."""
from PySide6.QtCore import Qt,QSize,QRectF
from PySide6.QtGui import QColor,QPen,QPainter
from PySide6.QtWidgets import QPushButton,QStyledItemDelegate,QStyle,QLabel,QSizePolicy,QWidget
from proof_queue_data import short_reasons


class ReviewNotice(QWidget):
    """Use the same yellow meaning as the list, with native readable child palettes."""
    def paintEvent(self,event):
        painter=QPainter(self)
        dark=self.palette().window().color().lightness()<128
        painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor('#5c4b22' if dark else '#FFF3C4'))
        painter.drawRoundedRect(QRectF(self.rect()),6,6);painter.end()
        super().paintEvent(event)


class ReviewAction(QPushButton):
    """Wrap a full human task title instead of clipping it at high DPI."""
    def __init__(self,parent=None):
        super().__init__(parent);self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)

    def set_caption(self,text):
        self.caption=text;self.setAccessibleName(text);self.setToolTip(text);self.wrap()

    def resizeEvent(self,event):
        super().resizeEvent(event);self.wrap()

    def wrap(self):
        text=getattr(self,'caption','')
        width=max(65,self.width()-26);metrics=self.fontMetrics();lines=[];line=''
        for char in text:
            if char=='\n' or (line and metrics.horizontalAdvance(line+char)>width):
                lines.append(line);line='' if char=='\n' else char
            else:line+=char
        if line:lines.append(line)
        if len(lines)>3:lines=lines[:2]+[metrics.elidedText(''.join(lines[2:]),Qt.TextElideMode.ElideMiddle,width)]
        label='\n'.join(lines)
        if self.text()!=label:self.setText(label)


class ReviewLabel(QLabel):
    """Keep long names/filters available without displacing the fixed footer."""
    def __init__(self,parent=None):
        super().__init__(parent);self.full_text='';self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0);self.setTextFormat(Qt.TextFormat.PlainText)

    def setText(self,text):
        self.full_text=text;self.setToolTip(text);self.setAccessibleName(text);self.elide()

    def resizeEvent(self,event):
        super().resizeEvent(event);self.elide()

    def elide(self):
        super().setText(self.fontMetrics().elidedText(self.full_text,Qt.TextElideMode.ElideRight,max(20,self.width())))


class ReviewDelegate(QStyledItemDelegate):
    def sizeHint(self,option,index):
        row=index.data(Qt.ItemDataRole.UserRole+1) or {}
        lines=2+max(1,len(short_reasons(row)))
        return QSize(0,option.fontMetrics.height()*lines+24)

    def paint(self,painter,option,index):
        row=index.data(Qt.ItemDataRole.UserRole+1) or {}
        painter.save()
        rect=QRectF(option.rect).adjusted(1,2,-2,-2)
        dark=option.palette.color(option.palette.ColorRole.Text).lightness()>128
        warning=row.get('proof_status',{}).get('warning',False)
        complete=row.get('work_complete',False) and not warning
        selected=bool(option.state & QStyle.StateFlag.State_Selected)
        selection=self.property('workspaceSelection')
        ordinary=(selection if selected else option.palette.color(option.palette.ColorRole.Base).name()) if selection else ('#282b30' if dark else '#ffffff')
        bg=('#5c4b22' if dark else '#FFF3C4') if warning else ('#383c42' if dark else '#eef0f2') if complete else ordinary
        fg=('#fff4ce' if dark else '#503b13') if warning else ('#edf0f4' if dark else '#25282c')
        painter.setBrush(QColor(bg));painter.setPen(Qt.PenStyle.NoPen);painter.drawRoundedRect(rect,6,6)
        if selected:
            border=option.palette.color(option.palette.ColorRole.Highlight).name() if selection and not complete else '#8795aa'
            painter.setBrush(Qt.BrushStyle.NoBrush);painter.setPen(QPen(QColor('#d2a138' if warning else border),2));painter.drawRoundedRect(rect,6,6)
        metrics=option.fontMetrics;x=int(rect.x()+9);y=int(rect.y()+metrics.ascent()+7);width=max(10,int(rect.width()-18))
        title=('★ ' if row.get('urgent') else '')+(row.get('customer') or '거래처 미확인')
        texts=[title,row.get('queue_schedule',''),*short_reasons(row)]
        if len(texts)==2:texts.append(row.get('proof_status',{}).get('caption',''))
        painter.setPen(QColor(fg))
        for i,text in enumerate(texts):
            font=option.font;font.setBold(i==0);painter.setFont(font)
            painter.drawText(x,y,metrics.elidedText(text,Qt.TextElideMode.ElideRight,width));y+=metrics.height()
        painter.restore()
