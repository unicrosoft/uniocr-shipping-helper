"""Qt date views; the weekly board is always seven horizontal columns."""
from PySide6.QtCore import Qt,Signal,QDate,QSignalBlocker,QSize,QRect,QRectF,QTimer,QItemSelectionModel
from PySide6.QtGui import QColor,QFont,QFontMetrics,QPen,QTextLayout,QTextOption
from PySide6.QtWidgets import (QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,
    QScrollArea,QWidget,QHBoxLayout,QVBoxLayout,QPushButton,QListWidget,QListWidgetItem,QStyledItemDelegate,QStyle,QLabel)
from .rules import WEEKDAYS,description
from .colors import COLORS,TITLE_INK


class OccurrenceDelegate(QStyledItemDelegate):
    HEIGHT=46
    @staticmethod
    def check_rect(rect):return QRect(rect.x()+10,rect.y()+(rect.height()-18)//2,18,18)

    @staticmethod
    def title_lines(text,font,width,limit):
        layout=QTextLayout(text,font);option=QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere);layout.setTextOption(option)
        lines=[];layout.beginLayout()
        for n in range(limit):
            line=layout.createLine()
            if not line.isValid():break
            line.setLineWidth(max(1,width));start=line.textStart()
            lines.append(text[start:start+line.textLength()] if n<limit-1 else QFontMetrics(font).elidedText(text[start:],Qt.TextElideMode.ElideRight,width))
        layout.endLayout();return lines

    def editorEvent(self,event,model,option,index):return False

    def sizeHint(self,option,index):
        if not self.parent().two_lines:return QSize(80,self.HEIGHT)
        font=QFont('Malgun Gothic');font.setPixelSize(14)
        lines=self.title_lines(index.data(Qt.ItemDataRole.UserRole).event.title,font,max(1,self.parent().viewport().width()-57),2)
        return QSize(80,64 if len(lines)>1 else self.HEIGHT)

    def paint(self,painter,option,index):
        row=index.data(Qt.ItemDataRole.UserRole);theme=self.parent().theme;c=dict(selection=theme.selection,bar=theme.bar,surface=theme.surface,blue=theme.accent,muted=theme.muted,text=theme.text)
        selected=bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save();r=option.rect.adjusted(0,1,-1,-1)
        painter.fillRect(r,QColor(c['selection'] if selected else c['bar'] if row.done else c['surface']))
        hovered=bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hovered:
            painter.setPen(QPen(QColor(c['blue'] if selected else c['muted']),2 if selected else 1));painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(r.adjusted(1,1,-1,-1)),4,4)
        if selected:painter.fillRect(QRect(r.x(),r.y(),3,r.height()),QColor(c['blue']))
        q=self.check_rect(r);painter.setPen(QPen(QColor(c['blue'] if row.done else c['muted']),1.3))
        painter.setBrush(QColor(c['blue']) if row.done else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(q),4,4)
        if row.done:
            painter.setPen(QPen(QColor('#10244B' if self.parent().theme.name=='dark' else '#FFFFFF'),1.7))
            painter.drawLine(q.x()+4,q.y()+9,q.x()+8,q.y()+13);painter.drawLine(q.x()+8,q.y()+13,q.x()+14,q.y()+5)
        text_rect=r.adjusted(38,4,-10,-4)
        font=QFont('Malgun Gothic');font.setPixelSize(14);font.setStrikeOut(row.done);painter.setFont(font)
        lines=self.title_lines(row.event.title,font,max(1,text_rect.width()-8),2 if self.parent().two_lines else 1)
        painter.fillRect(QRect(text_rect.x(),text_rect.y(),text_rect.width(),18*len(lines)+2),QColor(COLORS[row.event.color_key]))
        painter.setPen(QColor(TITLE_INK))
        for n,line in enumerate(lines):painter.drawText(text_rect.x()+4,text_rect.y()+16+n*18,line)
        font.setPixelSize(12);font.setStrikeOut(False);painter.setFont(font);painter.setPen(QColor(c['muted']))
        caption=('완료 기록 보존 · ' if row.archived else '완료 · ' if row.done else '')+description(row.event)
        painter.drawText(text_rect.x(),text_rect.y()+33+(len(lines)-1)*18,painter.fontMetrics().elidedText(caption,Qt.TextElideMode.ElideRight,text_rect.width()))
        painter.restore()

class OccurrenceList(QListWidget):
    chosen=Signal(object)
    toggled=Signal(object,bool)

    def __init__(self,parent=None,*,two_lines=False):
        super().__init__(parent);self.two_lines=two_lines;self.pressed_check=None;self.fill_count=0;self.theme=None
        self.setItemDelegate(OccurrenceDelegate(self));self.setMinimumSize(0,0)
        self.setMouseTracking(True);self.viewport().setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel);self.setSpacing(1)
        self.currentItemChanged.connect(lambda item,_:self.chosen.emit(item.data(Qt.ItemDataRole.UserRole)) if item else None)
        self.itemChanged.connect(lambda item:self.toggled.emit(item.data(Qt.ItemDataRole.UserRole),item.checkState()==Qt.CheckState.Checked))

    def check_at(self,point):
        item=self.itemAt(point)
        return item if item and self.itemDelegate().check_rect(self.visualItemRect(item)).adjusted(-4,-4,4,4).contains(point) else None

    def focusInEvent(self,event):
        # Restoring focus after a modal is not a request to select the first row.
        current=self.currentItem();selected=self.selectedItems()
        with QSignalBlocker(self):
            super().focusInEvent(event)
            self.clearSelection();self.setCurrentItem(current,QItemSelectionModel.SelectionFlag.NoUpdate)
            for item in selected:item.setSelected(True)

    def mousePressEvent(self,event):
        item=self.check_at(event.position().toPoint())
        if event.button()==Qt.MouseButton.LeftButton and item:
            self.pressed_check=item.data(Qt.ItemDataRole.UserRole).key;event.accept();return
        self.pressed_check=None;super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if self.pressed_check is not None:
            item=self.check_at(event.position().toPoint());pressed=self.pressed_check;self.pressed_check=None
            if item and item.data(Qt.ItemDataRole.UserRole).key==pressed:
                row=item.data(Qt.ItemDataRole.UserRole);QTimer.singleShot(0,lambda:self.toggled.emit(row,not row.done))
            event.accept();return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self,event):
        if self.check_at(event.position().toPoint()):self.pressed_check=None;event.accept();return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Space and self.currentItem():
            row=self.currentItem().data(Qt.ItemDataRole.UserRole);QTimer.singleShot(0,lambda:self.toggled.emit(row,not row.done));event.accept();return
        super().keyPressEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self.itemDelegate(),'set_width'):self.itemDelegate().set_width(self.viewport().width())
        if self.two_lines:self.scheduleDelayedItemsLayout()

    def fill(self,rows,theme,selected=None):
        self.theme=theme;self.fill_count+=1
        with QSignalBlocker(self):
            self.clear()
            for value in sorted(rows,key=lambda r:r.done):
                item=QListWidgetItem(value.event.title);item.setData(Qt.ItemDataRole.UserRole,value)
                item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if value.done else Qt.CheckState.Unchecked)
                item.setToolTip(value.event.title+'\n'+value.date+' · '+description(value.event)+'\n'+('완료: '+value.completed_at if value.done else '미완료'))
                self.addItem(item)
                if value.key==selected:self.setCurrentItem(item)


class CalendarMonthDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        date=index.data(Qt.ItemDataRole.UserRole)
        if not date or not date.isValid() or self.parent().context is None:return
        selected_date,_,theme=self.parent().context
        c=dict(selection=theme.selection,bg=theme.background,surface=theme.surface,blue=theme.accent,text=theme.text,muted=theme.muted,border=theme.border)
        rows=index.data(Qt.ItemDataRole.UserRole+1) or []
        pending=[r for r in rows if not r.done];done=len(rows)-len(pending)
        selected=date==selected_date;same=date.month()==selected_date.month()
        painter.save();r=option.rect.adjusted(1,1,-1,-1)
        painter.fillRect(r,QColor(c['selection'] if selected else c['bg'] if not same else c['surface']))
        painter.setPen(QPen(QColor(c['blue'] if selected else c['border']),1))
        painter.drawRect(r)
        f=QFont('Malgun Gothic');f.setPixelSize(15);f.setBold(True);painter.setFont(f)
        painter.setPen(QColor(c['text'] if same else c['muted']))
        if date==QDate.currentDate():
            pill=QRect(r.x()+8,r.y()+7,26,24)
            painter.fillRect(pill,QColor(c['blue']));painter.setPen(QColor('#10244B' if theme.name=='dark' else '#FFFFFF'))
            painter.drawText(pill,Qt.AlignmentFlag.AlignCenter,str(date.day()))
        else:painter.drawText(r.x()+11,r.y()+25,str(date.day()))
        f.setBold(False);f.setPixelSize(12);painter.setFont(f);painter.setPen(QColor(c['muted']))
        if rows:painter.drawText(r.adjusted(37,7,-8,0),Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignRight,str(len(rows))+'건')
        slots=3 if r.width()>=140 and r.height()>=122 else 2
        # Reserve separate date/header, title lines and the completion/overflow caption.
        slots=min(slots,max(0,(r.height()-55)//20))
        f.setPixelSize(13);painter.setFont(f);painter.setPen(QColor(c['text'] if same else c['muted']))
        for n,row in enumerate(pending[:slots]):
            title_rect=QRect(r.x()+7,r.y()+34+n*20,r.width()-14,19)
            painter.fillRect(title_rect,QColor(COLORS[row.event.color_key]));painter.setPen(QColor(TITLE_INK))
            text=painter.fontMetrics().elidedText(row.event.title,Qt.TextElideMode.ElideRight,max(1,title_rect.width()-8))
            painter.drawText(title_rect.x()+4,title_rect.y()+15,text)
        extra=len(pending)-min(len(pending),slots)
        caption=('+'+str(extra)+'건' if extra else '')+('  ·  ' if extra and done else '')+(f'✓ 완료 {done}' if done else '')
        if caption:
            f.setPixelSize(12);painter.setFont(f);painter.setPen(QColor(c['muted']))
            painter.drawText(r.x()+9,r.bottom()-9,painter.fontMetrics().elidedText(caption,Qt.TextElideMode.ElideRight,r.width()-18))
        painter.restore()


class MonthGrid(QTableWidget):
    picked=Signal(QDate)

    def __init__(self):
        super().__init__(6,7);self.setAccessibleName('월력 날짜와 일정');self.setItemDelegate(CalendarMonthDelegate(self))
        self.setHorizontalHeaderLabels([s[0] for s in WEEKDAYS]);self.verticalHeader().hide()
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setWordWrap(False);self.setMinimumWidth(280);self.setShowGrid(False)
        self.context=None;self.compact=True
        self.cellClicked.connect(self.pick)

    def pick(self,row,column):
        item=self.item(row,column)
        if item is not None and item.data(Qt.ItemDataRole.UserRole) is not None:self.picked.emit(item.data(Qt.ItemDataRole.UserRole))

    def fill(self,selected,by_day,theme):
        self.context=(selected,by_day,theme);self.compact=self.width()<600
        first=QDate(selected.year(),selected.month(),1);begin=first.addDays(1-first.dayOfWeek())
        with QSignalBlocker(self):
            self.clearContents()
            for index in range(42):
                value=begin.addDays(index);row,column=divmod(index,7)
                if not value.isValid():continue
                items=by_day.get(value.toString(Qt.DateFormat.ISODate),[])
                title=str(value.day())+(' · 오늘' if value==QDate.currentDate() and not self.compact else '')
                if items:
                    title+='\n'+(f'{len(items)}건' if self.compact else f'{len(items)}건 · {sum(v.done for v in items)}완료'+'\n'+'\n'.join(('✓ ' if v.done else '• ')+v.event.title for v in items[:2]))
                cell=QTableWidgetItem(title);cell.setData(Qt.ItemDataRole.UserRole,value)
                cell.setData(Qt.ItemDataRole.UserRole+1,items)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
                cell.setForeground(QColor(theme.text if value.month()==selected.month() else theme.muted))
                cell.setToolTip(value.toString('yyyy-MM-dd')+'\n'+'\n'.join(('완료 · ' if v.done else '미완료 · ')+v.event.title for v in items))
                self.setItem(row,column,cell)
                if value==selected:self.setCurrentCell(row,column)
        self.fit_rows()

    def fit_rows(self):
        minimum=getattr(self.itemDelegate(),'minimum_row_height',88)
        for row in range(6):self.setRowHeight(row,max(minimum,self.viewport().height()//6))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.context is not None and self.compact!=(self.width()<600):self.fill(*self.context)
        else:self.fit_rows()


class WeekBoard(QScrollArea):
    picked=Signal(QDate)

    def __init__(self):
        super().__init__();self.setAccessibleName('주력 월요일부터 일요일까지 7열')
        self.setWidgetResizable(True);self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content=QWidget();self.content.setObjectName('calendarWeekContent');self.content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        layout=QHBoxLayout(self.content);layout.setContentsMargins(0,0,0,0);layout.setSpacing(6)
        self.columns=[];self.headings=[];self.counts=[]
        self.content.setMinimumWidth(7*176+6*6)
        for _ in range(7):
            column=QWidget();column.setObjectName('calendarWeekColumn');column.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
            vertical=QVBoxLayout(column);vertical.setContentsMargins(0,0,0,0);vertical.setSpacing(6)
            button=QPushButton();button.setMinimumHeight(34)
            listing=OccurrenceList();count=QLabel();count.setObjectName('calendarCaption')
            vertical.addWidget(button);vertical.addWidget(count);vertical.addWidget(listing,1);self.counts.append(count)
            self.headings.append(button);self.columns.append(listing);layout.addWidget(column,1)
            button.clicked.connect(lambda checked=False,b=button:self.picked.emit(b.property('date')))
        self.setWidget(self.content)

    def fill(self,selected,by_day,theme,key):
        first=selected.addDays(1-selected.dayOfWeek())
        for index,(button,listing) in enumerate(zip(self.headings,self.columns)):
            value=first.addDays(index);button.setProperty('date',value)
            button.setText(value.toString('MM.dd')+' ('+WEEKDAYS[index][0]+')')
            listing.setAccessibleName(value.toString('yyyy-MM-dd')+' 일정')
            rows=by_day.get(value.toString(Qt.DateFormat.ISODate),[]);done=sum(r.done for r in rows)
            self.counts[index].setText(f'미완료 {len(rows)-done} · 완료 {done}' if rows else '일정 없음')
            button.setProperty('selectedDay',value==selected);button.style().unpolish(button);button.style().polish(button)
            listing.fill(rows,theme,key)
