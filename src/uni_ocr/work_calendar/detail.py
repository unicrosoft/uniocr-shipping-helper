"""Read-only occurrence documents with actions outside the scrolling area."""
from PySide6.QtCore import Qt,Signal,QSize
from PySide6.QtGui import QColor,QTextCursor,QTextCharFormat,QTextBlockFormat
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QTextBrowser
from ui_layout import ElidingLabel
from .rules import description
from .colors import COLORS,NAMES,TITLE_INK


class DetailDocument(QTextBrowser):
    def minimumSizeHint(self):
        if self.property('commonCalendarDesign'):
            return QSize(0,self.fontMetrics().lineSpacing()+2*self.frameWidth())
        return super().minimumSizeHint()


class OccurrenceDetail(QWidget):
    edit_requested=Signal()
    delete_requested=Signal()
    folded=Signal()

    def __init__(self,*,weekly=False):
        super().__init__();self.weekly=weekly;self.expanded=True;self.item=None;self.signature=None
        self.setObjectName('calendarDetail');self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        self.setMinimumSize(0,0)
        outer=QVBoxLayout(self);outer.setContentsMargins(12,8,12,8);outer.setSpacing(6)
        heading=QHBoxLayout();heading.setSpacing(8);self.heading=heading;self.compact=False
        self.edit=QPushButton('수정');self.delete=QPushButton('삭제')
        self.edit.clicked.connect(self.edit_requested);self.delete.clicked.connect(self.delete_requested)
        if weekly:
            self.fold=QPushButton('▾ 상세 접기');self.fold.clicked.connect(self.toggle)
            self.summary=ElidingLabel('선택한 일정 없음');self.summary.setObjectName('calendarCaption')
            self.state=QLabel();self.state.setObjectName('calendarCaption')
            heading.addWidget(self.fold);heading.addWidget(self.summary,1);heading.addWidget(self.state)
            heading.addWidget(self.edit);heading.addWidget(self.delete)
        else:
            caption=QLabel('선택 일정 상세');caption.setObjectName('calendarSection');self.caption=caption
            heading.addWidget(caption);heading.addStretch()
        outer.addLayout(heading)
        self.document=DetailDocument();self.document.setOpenLinks(False);self.document.setOpenExternalLinks(False)
        self.document.setMinimumSize(0,0);self.document.setAccessibleName('선택 일정 원문과 완료 시각')
        self.document.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        if weekly:
            row=QHBoxLayout();row.setContentsMargins(0,0,0,0)
            row.addStretch();row.addWidget(self.document);row.addStretch();outer.addLayout(row,1)
        else:
            outer.addWidget(self.document,1);actions=QHBoxLayout();actions.addStretch();self.actions=actions
            actions.addWidget(self.edit);actions.addWidget(self.delete);outer.addLayout(actions)
        self.edit.setEnabled(False);self.delete.setEnabled(False)

    def set_compact(self,compact):
        if self.weekly or self.compact==compact:return
        self.compact=compact;outer=self.layout()
        if compact:
            outer.removeItem(self.heading);self.heading.removeWidget(self.caption)
            self.actions.insertWidget(0,self.caption)
            outer.setContentsMargins(8,6,8,6);outer.setSpacing(4)
        else:
            self.actions.removeWidget(self.caption);self.heading.insertWidget(0,self.caption)
            outer.insertLayout(0,self.heading)
            outer.setContentsMargins(12,8,12,8);outer.setSpacing(6)

    def sync_minimum(self):
        if self.weekly:return
        self.setMinimumHeight(0)
        if self.compact:
            # QSplitter's smart minimum can be a few pixels below its legal
            # handle range after a style change. Keep the real content minimum.
            self.ensurePolished();self.layout().activate()
            self.setMinimumHeight(self.minimumSizeHint().height())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.weekly:
            if self.property('commonCalendarDesign'):
                self.document.setMinimumWidth(0);self.document.setMaximumWidth(860)
            else:self.document.setFixedWidth(max(80,min(860,self.width()-24)))

    def toggle(self):
        self.expanded=not self.expanded;self.document.setVisible(self.expanded)
        self.fold.setText('▾ 상세 접기' if self.expanded else '▸ 상세 펼치기');self.folded.emit()

    def fill(self,item,theme):
        modern=bool(self.property('commonCalendarDesign'))
        signature=(theme,item,modern)
        if self.signature==signature:return
        position=self.document.verticalScrollBar().value() if item and self.item and item.key==self.item.key else 0
        self.signature=signature;self.item=item
        self.edit.setEnabled(item is not None and not item.archived);self.delete.setEnabled(item is not None and not item.archived)
        if item is None:
            self.document.setPlainText('일정을 선택하면 원문 제목과 상세 내용을 확인할 수 있습니다.')
            self.document.setToolTip('')
            if self.weekly:self.summary.setText('선택한 일정 없음');self.summary.setStyleSheet('');self.state.clear()
            return
        state=('완료: '+item.completed_at.replace('T',' ')[:16] if item.done else '미완료')+(' · 완료 기록 보존' if item.archived else '')
        # Insert literal text, never parse a user title/body as HTML or rewrite the stored value.
        self.document.clear();cursor=QTextCursor(self.document.document())
        def format_text(size,color,bold=False):
            value=QTextCharFormat();value.setFontFamilies(['Pretendard' if modern else 'Malgun Gothic']);value.setFontPointSize(size*72/96)
            value.setForeground(QColor(color));value.setFontWeight(600 if bold else 400);return value
        title_format=format_text(22 if modern else 18,TITLE_INK,True);title_format.setBackground(QColor(COLORS[item.event.color_key]));meta_format=format_text(16 if modern else 12,theme.muted);body_format=format_text(18 if modern else 14,theme.text)
        cursor.insertText(item.event.title,title_format)
        block=QTextBlockFormat();block.setTopMargin(10)
        cursor.insertBlock(block,meta_format);cursor.insertText(item.date+' · '+description(item.event),meta_format)
        cursor.insertBlock(QTextBlockFormat(),meta_format);cursor.insertText(state+' · 표시 색상: '+NAMES[item.event.color_key],meta_format)
        cursor.insertBlock(QTextBlockFormat(),body_format);cursor.insertText('\n'+item.event.details,body_format)
        self.document.setToolTip(item.event.title);self.document.verticalScrollBar().setValue(position)
        if self.weekly:
            self.summary.setText(item.event.title);self.summary.setToolTip(item.event.title);self.state.setText('완료' if item.done else '미완료')
            self.summary.setStyleSheet(f'background:{COLORS[item.event.color_key]};color:{TITLE_INK};padding:2px 4px;border-radius:3px;')
