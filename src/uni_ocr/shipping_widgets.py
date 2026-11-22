"""Presentation widgets for the daily cards and visible checklist. No database writes."""
from PySide6.QtCore import Qt, QSize, QRectF, QPointF, Signal, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPalette
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QToolButton,
    QCheckBox, QMenu, QPlainTextEdit, QScrollArea, QStyledItemDelegate, QStyle, QLayout, QSizePolicy,
    QGridLayout, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QApplication)
import _uni_ui_library
from uni_ui.widgets import plain_label
from uni_ui.theme import DEFAULT_THEME
from shipping_store import STATUSES, TASK_STATES
from visit_shipping import is_visit,caption as visit_caption,locked_task
from shipping_summary import priority_work,calendar_caption,card_arrival,card_hints,card_status,shipment_title


def label(text='', name=''):
    return plain_label(text, name, font=QFont(DEFAULT_THEME.font_family, 10))


class CountBadge(QFrame):
    def __init__(self, caption, tooltip=''):
        super().__init__()
        self.setObjectName('countBadge')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.setSpacing(4)
        self.value = label('0', 'countValue')
        self.caption = label(caption, 'muted')
        layout.addWidget(self.caption)
        layout.addWidget(self.value)
        self.setToolTip(tooltip)

    def set_count(self, count):
        self.value.setText(str(count))
        self.setAccessibleName(f'{self.caption.text()} {count}건')


class ShipmentCardDelegate(QStyledItemDelegate):
    """Paint lightweight cards; don't instantiate one QWidget per stored shipment."""
    HEIGHT = 68

    def __init__(self, parent, *, search=False):
        super().__init__(parent)
        self.search = search
        self.expanded_id = None

    def sizeHint(self, option, index):
        row=index.data(Qt.ItemDataRole.UserRole+1) or {}
        warning=row.get('proof_status',{}).get('warning',False)
        if self.property('highVisibility'):
            return QSize(0,(168 if self.search else 112)+(28 if warning else 0)+(28 if not self.search and row.get('delivery_scope_caption') else 0))
        return QSize(0, (108 if self.search else self.HEIGHT)+(20 if warning else 0)+(18 if not self.search and row.get('delivery_scope_caption') else 0))

    def paint(self, painter, option, index):
        row = index.data(Qt.ItemDataRole.UserRole + 1)
        if not row: return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(1, 2, -2, -2)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        urgent = bool(row['urgent'] and row['status'] == 'active')
        closed=row['status']!='active'
        proof=row.get('proof_status',{})
        warning=bool(proof.get('warning'))
        complete=bool(row.get('work_complete') and not warning and not self.search)
        # The shell may keep a system Window palette while this page uses its own
        # local theme. Its explicitly styled list text reflects the actual scheme.
        dark=option.palette.color(QPalette.ColorRole.Text).lightness()>128
        warning_bg='#5c4b22' if dark else '#FFF3C4'
        warning_fg='#fff4ce' if dark else '#503b13'
        workspace_selection=self.property('workspaceSelection')
        ordinary=(workspace_selection if selected else option.palette.color(QPalette.ColorRole.Base).name()) if workspace_selection else ('#3c424c' if selected and dark else '#f5f5f6' if selected else '#282b30' if dark else '#ffffff')
        painter.setBrush(QColor(warning_bg if warning else '#383c42' if complete and dark else '#eef0f2' if complete else ordinary))
        border=option.palette.color(QPalette.ColorRole.Highlight).name() if workspace_selection else '#dfe2e6'
        painter.setPen(QPen(QColor('#699BF7' if dark else '#366AC5'),2) if selected else Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, 7, 7)
        x, y = int(rect.left()+10), int(rect.top()+8)
        width = int(rect.width()-20)
        font = QFont(option.font)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(warning_fg if warning else '#e0e3e7' if complete and dark else '#59616b' if complete else '#b5bdc8' if closed and dark else '#8b9097' if closed else '#edf0f4' if dark else '#25282c'))
        title = ('★ ' if row['urgent'] else '') + shipment_title(row)
        if row.get('inquiry'):title+=' · '+row['inquiry_company']
        state,kind=(STATUSES[row['status']],row['status']) if self.search else card_status(row)
        if warning:state,kind='증빙 확인 필요','attention'
        elif complete:state,kind='업무 완료','completed'
        if self.property('highVisibility'):
            from shipping_design_cards import paint_card
            paint_card(painter,option,self,row,title,state,kind,selected,warning,complete)
            painter.restore();return
        badge_width=painter.fontMetrics().horizontalAdvance(state)+16
        painter.drawText(x, y+16, painter.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, max(30,width-badge_width-8)))
        badge = QRectF(rect.right()-badge_width-10, rect.top()+7, badge_width, 20)
        bg, fg = {'active':('#f0f1f3','#777b82'), 'completed':('#edf6f0','#609074'),
                  'cancelled':('#f0f1f3','#92969b'),'urgent':('#ffe8e5','#c84f43'),
                  'attention':('#fff6e6','#9b702e'),'dispatch':('#eff3f6','#617c91')}[kind]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(badge, 10, 10)
        painter.setPen(QColor(fg))
        font.setBold(False)
        painter.setFont(font)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, state)
        if self.search:
            lines = self.search_lines(row)
        else:
            caption=card_hints(row)
            preferred_date=min(painter.fontMetrics().horizontalAdvance(card_arrival(row)),int(width*.6))
            hint_width=min(max(0,width-preferred_date-10),painter.fontMetrics().horizontalAdvance(caption)+2) if caption else 0
            date_width=width-hint_width-(10 if caption else 0)
            painter.setPen(QColor(warning_fg if warning and dark else '#c3c8cf' if dark else '#999da3' if closed else '#7c8188'))
            painter.drawText(x,y+43,painter.fontMetrics().elidedText(card_arrival(row),Qt.TextElideMode.ElideRight,max(0,date_width)))
            if caption:
                text=painter.fontMetrics().elidedText(caption,Qt.TextElideMode.ElideRight,hint_width)
                painter.drawText(QRectF(rect.right()-10-hint_width,y+26,hint_width,23),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,text)
            if warning:
                painter.setPen(QColor(warning_fg))
                painter.drawText(x,y+63,painter.fontMetrics().elidedText(' · '.join(proof['reasons']),Qt.TextElideMode.ElideRight,width))
            if row.get('delivery_scope_caption'):
                painter.drawText(x,y+(81 if warning else 63),painter.fontMetrics().elidedText(row['delivery_scope_caption'],Qt.TextElideMode.ElideRight,width))
            painter.restore();return
        for offset, (text, color) in enumerate(lines):
            painter.setPen(QColor(warning_fg if warning and dark else '#979ba1' if closed else color))
            painter.drawText(x, y+34+offset*18,
                             painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, width))
        if warning:
            painter.setPen(QColor(warning_fg))
            painter.drawText(x,y+92,painter.fontMetrics().elidedText(' · '.join(proof['reasons']),Qt.TextElideMode.ElideRight,width))
        painter.restore()

    def search_lines(self,row):
        lines=[(row.get('item_names') or '품목 미입력','#454950'),
               ((row['unloading_date'] or row['loading_date'] or row['request_date'] or '일정 미정')+' · '+(row['driver'] or '기사 미정'),'#777b82'),
               (('▲ 상세 닫기' if self.expanded_id==row['id'] else '⌄ 상세 보기'),'#777b82')]
        if row.get('inquiry'):
            schedule=('방문 '+(row['visit_day'] or '날짜 확인 필요')+' '+row['visit_start'] if is_visit(row) else
                '상차 '+(row['loading_day'] or '날짜 확인 필요')+' '+row['loading_time']+' / 하차 '+(row['unloading_day'] or '미정')+' '+(row['arrival_request'] or row['unloading_time']))
            lines=[(schedule,'#777b82'),(row.get('item_names') or '품목 미입력','#454950'),(row['confirmation_warning'] or row['inquiry_status'],'#777b82')]
        return lines


class FoldSection(QWidget):
    def __init__(self, title, content):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 3, 0, 3)
        self.toggle = QToolButton()
        self.toggle.setText(title)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.toggle.setCheckable(True)
        self.toggle.setObjectName('foldTitle')
        self.content = content
        layout.addWidget(self.toggle)
        layout.addWidget(content)
        content.hide()
        self.toggle.toggled.connect(self.set_open)

    def set_open(self, opened):
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow)
        self.content.setVisible(opened)

    def open(self):
        self.toggle.setChecked(True)


class TaskCheckBox(QCheckBox):
    """Show the persisted NA state, but mouse/space only toggles done and pending."""
    def nextCheckState(self):
        self.setCheckState(Qt.CheckState.Unchecked if self.checkState()==Qt.CheckState.Checked else Qt.CheckState.Checked)

    def hitButton(self,point):return self.rect().contains(point)

    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        state=self.checkState();checked=state!=Qt.CheckState.Unchecked
        painter.setPen(QPen(QColor('#699BF7' if checked else '#a9b3c5'),1))
        painter.setBrush(QColor('#699BF7' if checked else self.palette().color(QPalette.ColorRole.Base)))
        painter.drawEllipse(QRectF(3,3,18,18))
        if checked:
            painter.setPen(QPen(QColor('#10244B'),1.8,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            if state==Qt.CheckState.Checked:
                painter.drawLine(QPointF(7,12),QPointF(10.5,15.5));painter.drawLine(QPointF(10.5,15.5),QPointF(17,8.5))
            else:painter.drawLine(QPointF(7,12),QPointF(17,12))
        if self.hasFocus():
            painter.setPen(QPen(QColor('#7e8791'),1,Qt.PenStyle.DotLine));painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(1,1,22,22))


class TaskRow(QWidget):
    activated = Signal()

    def __init__(self):
        super().__init__()
        self.pressed_at=None
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.pressed_at=event.position().toPoint();event.accept()
        else:super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        start=self.pressed_at;self.pressed_at=None
        if event.button()==Qt.MouseButton.LeftButton and start is not None:
            end=event.position().toPoint()
            if self.rect().contains(end) and (end-start).manhattanLength()<QApplication.startDragDistance():
                self.activated.emit()
            event.accept()
        else:super().mouseReleaseEvent(event)


class ItemSummary(QTableWidget):
    """The detail panel owns scrolling; every item row remains in its document flow."""
    def __init__(self, items):
        super().__init__(len(items), 5)
        self.setAccessibleName('출고 품목·규격·수량·단위·비고')
        self.setHorizontalHeaderLabels(['품목', '규격', '수량', '단위', '비고'])
        self.verticalHeader().hide()
        self.horizontalHeader().setMinimumSectionSize(26)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setWordWrap(True)
        self.setShowGrid(False)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for row, item in enumerate(items):
            for column, value in enumerate((item.name,item.specification,item.quantity,item.unit,item.note)):
                cell=QTableWidgetItem(value)
                cell.setToolTip(value)
                self.setItem(row,column,cell)
        self.height_timer=QTimer(self)
        self.height_timer.setSingleShot(True)
        self.height_timer.timeout.connect(self.fit_rows)
        self.horizontalHeader().sectionResized.connect(lambda *_:self.height_timer.start(0))
        self.fit_rows()

    def fit_rows(self):
        self.resizeRowsToContents()
        self.setFixedHeight(self.horizontalHeader().height()+sum(self.rowHeight(r) for r in range(self.rowCount()))+2*self.frameWidth())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'height_timer'):self.height_timer.start(0)


class DetailHeading(QWidget):
    def __init__(self,title,actions):
        super().__init__();self.title=title;self.actions=actions;self.stacked=None
        self.grid=QGridLayout(self);self.grid.setContentsMargins(0,0,0,0);self.grid.setSpacing(3)
        self.reflow()
    def reflow(self):
        stacked=self.width()<460
        if stacked==self.stacked:return
        self.stacked=stacked
        for widget in (self.title,self.actions):self.grid.removeWidget(widget)
        self.grid.addWidget(self.title,0,0,1,2 if stacked else 1)
        self.grid.addWidget(self.actions,1 if stacked else 0,0 if stacked else 1)
        self.grid.setColumnStretch(0,1)
    def resizeEvent(self,event):
        super().resizeEvent(event);self.reflow()


class ShipmentDetails(QScrollArea):
    rendered = Signal()
    task_changed = Signal(str, str, str)  # shipment identity, task identity, desired state
    dispatch_requested = Signal(str)
    dispatch_copy_requested = Signal(str)
    jl_requested = Signal(str)
    confirmation_requested = Signal(str)
    proof_requested = Signal(str,str)
    delivery_requested = Signal(str)
    work_requested = Signal(str,object)

    def __init__(self, *, edit_control=None,document_controls=None):
        super().__init__()
        self.setWidgetResizable(True)
        self.setObjectName('detailScroll')
        self.setMinimumWidth(220)
        self.card = QFrame()
        self.card.setObjectName('detailCard')
        self.layout = QVBoxLayout(self.card)
        self.layout.setContentsMargins(8, 6, 8, 6)
        self.layout.setSpacing(5)
        self.layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.setWidget(self.card)
        self.task_actions = {}
        self.task_menu_buttons = {}
        self.task_toggles = {}
        self.sections = {}
        self.record = None
        self.edit_control,self.document_controls=edit_control,document_controls
        self.extra_section=None
        self.info = self.text_area()
        self.memo = self.text_area()
        self.history = self.text_area()
        from shipping_workbench import DetailWorkbench
        self.workbench=DetailWorkbench(self)
        self.load(None)

    @staticmethod
    def text_area():
        edit = QPlainTextEdit()
        edit.setReadOnly(True)
        edit.setMinimumWidth(0)
        edit.setFixedHeight(200)
        return edit

    def load(self, record, *, info='', memo='', history='', dispatch_text='', dispatch_reason='',intake=None,summary_context=None):
        priority_expanded=bool(getattr(self,'priority_label',None) is not None and hasattr(self.priority_label,'toggle') and self.priority_label.toggle.isChecked())
        opened = {key for key,section in self.sections.items() if section.toggle.isChecked()}
        extra_open=self.extra_section is not None and self.extra_section.toggle.isChecked()
        scroll = self.verticalScrollBar().value()
        same = self.record is not None and record is not None and self.record.id == record.id
        self.workbench.begin_load()
        # These text widgets are re-used. Detach before deleting their old section containers.
        for edit in (self.info,self.memo,self.history):
            edit.hide()
            edit.setParent(None)
        for control in (self.edit_control,self.document_controls):
            if control is not None:control.hide();control.setParent(None)
        while self.layout.count():
            item = self.layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.record = record
        self.intake_label=None
        self.dispatch_summary,self.dispatch_edit=None,None
        self.delivery_button=None
        self.checklist_bar,self.task_progress=None,None
        self.jl_button,self.confirmation_button,self.jl_actions=None,None,None
        self.priority_label,self.calendar_reason=None,None
        self.proof_actions,self.dispatch_notice=None,None
        self.basic_info,self.item_table,self.special_text=None,None,None
        self.items_section=None
        self.extra_section=None
        self.sections, self.task_actions, self.task_toggles, self.task_menu_buttons, self.task_rows = {}, {}, {}, {}, {}
        self.proof_buttons={}
        self.info.setPlainText(info)
        self.memo.setPlainText(memo)
        self.history.setPlainText(history)
        if record is None:
            for control in (self.edit_control,self.document_controls):
                if control is not None:control.setParent(self.card)
            self.layout.addWidget(label('출고를 선택하면 상세 정보와 업무 체크리스트를 확인할 수 있습니다.', 'muted'))
            self.layout.addStretch()
            self.workbench.compose(None,{},same,opened)
            self.rendered.emit()
            return
        from ui_layout import ElidingLabel
        title = ElidingLabel(('★ ' if record.urgent else '') + shipment_title({**(summary_context or {}),**vars(record)}))
        title.setObjectName('detailCustomer')
        title.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        actions=QWidget();title_row=QHBoxLayout(actions);title_row.setContentsMargins(0,0,0,0)
        title_bar=DetailHeading(title,actions)
        status=label(STATUSES[record.status], 'muted')
        title_row.addWidget(status);title_row.addStretch();self.layout.addWidget(title_bar)
        delivery=(summary_context or {}).get('delivery',{})
        caption='수령' if is_visit(record) else '배송';at=delivery.get('completed_at','')
        self.delivery_button=QToolButton();self.delivery_button.setText(caption+' 완료 ✓' if at else caption+' 완료 확인')
        self.delivery_button.setToolTip((caption+' 완료 확인 처리: '+at+'\n다시 누르면 완료 해제를 확인합니다.' if at else '실제로 완료된 것을 확인한 뒤 눌러 주세요.')+
            '\n출고 진행 상태·배차 완료·증빙·체크리스트와 별도로 보관합니다.')
        self.delivery_button.clicked.connect(lambda _,sid=record.id:self.delivery_requested.emit(sid))
        title_row.addWidget(self.delivery_button)
        if self.edit_control is not None:title_row.addWidget(self.edit_control);self.edit_control.show()
        proof=(summary_context or {}).get('proof_status',{})
        proof_warning=bool(proof.get('warning'))
        self.proof_attention=label((proof.get('caption') or '증빙 대기')+
            (' · '+' · '.join(proof.get('reasons',[])) if proof.get('warning') else ''),'proofAttention' if proof.get('warning') else 'muted')
        self.proof_attention.setAccessibleName('출고 증빙 확인 상태')
        from ui_layout import FlowLayout
        proof_actions=QWidget();self.proof_actions=proof_actions
        self.proof_action_layout=FlowLayout();proof_actions.setLayout(self.proof_action_layout)
        proof_layout=self.proof_action_layout
        for category,caption in (('receipt','영수증·인수증·명세서'),('slip','파레트 전표')):
            control=QToolButton();control.setText(caption)
            control.clicked.connect(lambda checked=False,k=category,sid=record.id:self.proof_requested.emit(sid,'@'+k));proof_layout.addWidget(control)
        if proof_warning:
            self.layout.addWidget(self.proof_attention)
            self.layout.addWidget(proof_actions)
        context={**(summary_context or {}),**vars(record)}
        context['pending_titles']=[task.title for task in record.tasks if task.state=='pending' and not task.excluded]
        from shipping_dashboard import actions
        from dashboard_widgets import ActionList
        work=actions(context,context.get('display_day',''))
        if proof_warning:
            # The warning and its two category entry points already occupy the top.
            work=tuple(action for action in work if action.target!='proof')
        if work:
            self.priority_label=ActionList(work,expanded=same and priority_expanded)
            self.priority_label.requested.connect(lambda action,sid=record.id:self.work_requested.emit(sid,action))
            self.layout.addWidget(self.priority_label)
        if context.get('regional_result') or context.get('priority_reason'):
            self.dispatch_notice=label(dispatch_text if context.get('regional_result') else '배차 우선순위 · '+context['priority_label'],'muted')
            self.dispatch_notice.setToolTip(dispatch_reason or context.get('priority_reason',''))
            self.layout.addWidget(self.dispatch_notice)
        if intake:
            self.intake_label=label(('요청서 미검토 · 필요한 항목은 나중에 수정할 수 있습니다.' if intake['state']=='unreviewed' else
                '요청서 검토 완료 · '+intake['reviewed_at'].replace('T',' ')[:19])+'\n접수일 '+intake['received_day']+' · 문서의 요청일과 별도',
                'attention' if intake['state']=='unreviewed' else 'muted')
        state_label=label(STATUSES[record.status] + ' · ' + {'unknown':'운송 미정','own':'자차','hired':'용차'}[record.transport], 'muted')
        self.basic_info=QWidget()
        basic=QGridLayout(self.basic_info);basic.setContentsMargins(0,3,0,5);basic.setHorizontalSpacing(12);basic.setVerticalSpacing(6)
        def schedule(day, clock):
            return (day+' · '+clock if clock else day+' · 시간 미정') if day else '일정 미정'
        values=[('상차 예정',schedule(record.loading_date,record.loading_time)),
                ('하차 예정',schedule(record.unloading_date,record.unloading_time)),
                ('도착 요청시간',record.arrival_request or '미정'),
                ('운송',{'unknown':'미정','own':'자차','hired':'용차'}[record.transport]),
                ('상차지',record.loading_place or '미정'),('하차지',record.unloading_place or '미정')]
        if is_visit(record):values=[('출고 유형','방문출고'),('방문 예정',visit_caption(record)),('방문 장소',record.visit_place or '미정'),('배차 접수','해당 없음')]
        if record.driver:values.append(('기사',record.driver))
        self.basic_values={}
        for index,(caption,value) in enumerate(values):
            field=QWidget();field_layout=QVBoxLayout(field);field_layout.setContentsMargins(0,0,0,0);field_layout.setSpacing(1)
            field_layout.addWidget(label(caption,'muted'))
            text=label(value);text.setMinimumWidth(0);text.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            field_layout.addWidget(text);self.basic_values[caption]=text
            basic.addWidget(field,index//2,index%2)
        basic.setColumnStretch(0,1);basic.setColumnStretch(1,1)
        self.layout.addWidget(self.basic_info)
        reason=calendar_caption(context)
        if reason:
            self.calendar_reason=label('이 날짜에 표시: '+reason,'muted')
            self.layout.addWidget(self.calendar_reason)
        from jl_dispatch import COMPANIES,METHODS
        confirmation=(summary_context or {}).get('jl_confirmation')
        received=any(t.title.strip()=='배차 접수' and t.state=='done' and not t.excluded for t in record.tasks)
        receipt='해당 없음' if is_visit(record) else '접수 완료' if received else '미접수'
        from ui_layout import ElidingLabel
        from uni_data.reference_data import company_label
        self.jl_state=ElidingLabel(company_label(record)+' · '+METHODS[record.dispatch_method]+' · 배차 접수: '+receipt+' · 기사 배정: '+('배차 완료' if confirmation else '미확정'))
        self.company_label=self.jl_state
        if confirmation:
            self.layout.addWidget(label('기사: '+confirmation['driver']+' · '+confirmation['vehicle']+' · '+confirmation['phone']+'\n확정 운임비: '+confirmation['confirmed_fare']))
        self.layout.addWidget(self.jl_state)
        jl_actions=QWidget();self.jl_actions=jl_actions;jl_layout=FlowLayout();jl_actions.setLayout(jl_layout)
        self.jl_button=QToolButton();self.jl_button.setText('배차 요청서 작성');self.jl_button.setEnabled(not is_visit(record) and record.status=='active' and record.dispatch_method!='gosok')
        self.jl_button.clicked.connect(lambda _,sid=record.id:self.jl_requested.emit(sid));jl_layout.addWidget(self.jl_button)
        self.confirmation_button=QToolButton();self.confirmation_button.setText('배차 완료 정보');self.confirmation_button.setEnabled(not is_visit(record) and record.status=='active')
        self.confirmation_button.clicked.connect(lambda _,sid=record.id:self.confirmation_requested.emit(sid));jl_layout.addWidget(self.confirmation_button)
        self.layout.addWidget(jl_actions)
        self.layout.addWidget(label('품목 및 수량','sectionTitle'))
        if record.items:
            self.item_table=ItemSummary(record.items);self.layout.addWidget(self.item_table)
        else:self.layout.addWidget(label('품목 미입력','muted'))
        if record.calculation is not None:
            from uni_data.shipment_calculation import summary,TAX,plan_current
            totals=summary(record.calculation,(record.reference or {}).get('customer_id'))
            amount=' / '.join(TAX[k]+': '+v+'원' for k,v in totals['groups'].items()) or '확인된 금액 없음'
            text='저장 당시 제품 금액 · '+amount+'\n준비 계산 '+str(totals['pallets'])+'판 + '+str(totals['loose'])+'박스 (총 '+str(totals['boxes'])+'박스)'
            if totals['pending'] or totals['loading_pending']:text+=' · 일부 확인 필요'
            plan=record.calculation['plan']
            if plan:text+='\n'+('수기 준비수량 ' if plan_current(record.calculation,(record.reference or {}).get('customer_id')) else '이전 수기값 · 재확인 ')+str(plan['pallets'])+'판 + '+str(plan['loose'])+'박스'
            text+='\n제품 금액·배차 준비용 수량이며 운송비·실제 파레트 출고와 별도'
            self.layout.addWidget(label(text))
        self.layout.addWidget(label('특이사항','sectionTitle'))
        self.special_text=label(record.special or '특이사항 없음')
        self.special_text.setMinimumWidth(0)
        self.special_text.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.special_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.layout.addWidget(self.special_text)
        if context.get('regional_result'):
            evidence=label(dispatch_reason)
            evidence.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            evidence.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            self.layout.addWidget(FoldSection('배차 판단 근거',evidence))
        preparation=QWidget();preparation_layout=QHBoxLayout(preparation)
        preparation_layout.setContentsMargins(0,0,0,0)
        self.dispatch_summary=label(dispatch_text,'muted')
        self.dispatch_summary.setMinimumWidth(0)
        self.dispatch_summary.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.dispatch_summary.setToolTip(dispatch_reason)
        preparation_layout.addWidget(self.dispatch_summary,1)
        self.dispatch_edit=QToolButton();self.dispatch_edit.setText('시각 수정')
        self.dispatch_edit.setEnabled(not is_visit(record))
        self.dispatch_edit.setAccessibleName('배차 요청 예정 시각 수정')
        self.dispatch_edit.clicked.connect(lambda _,sid=record.id:self.dispatch_requested.emit(sid))
        preparation_layout.addWidget(self.dispatch_edit)
        self.dispatch_copy=QToolButton();self.dispatch_copy.setText('기존 정보 복사')
        self.dispatch_copy.setToolTip('저장된 출고 정보만 복사합니다. 제이엘 배차 요청문과 별개이며 배차 접수를 완료하지 않습니다.')
        self.dispatch_copy.setEnabled(not is_visit(record))
        self.dispatch_copy.clicked.connect(lambda _,sid=record.id:self.dispatch_copy_requested.emit(sid))
        preparation_layout.addWidget(self.dispatch_copy)
        checklist_bar=QWidget();self.checklist_bar=checklist_bar;checklist_heading=QHBoxLayout(checklist_bar);checklist_heading.setContentsMargins(0,0,0,0)
        checklist_heading.addWidget(label('업무 체크리스트', 'sectionTitle'),1)
        tasks=[task for task in record.tasks if not task.excluded]
        actionable=sum(t.state!='na' for t in tasks) if is_visit(record) else len(tasks)
        progress=f'{sum(t.state=="done" for t in tasks)}/{actionable} 완료'
        if any(t.state=='na' for t in tasks):progress+=f' · 해당 없음 {sum(t.state=="na" for t in tasks)}'
        self.task_progress=label(progress,'muted')
        if is_visit(record):self.task_progress.setWordWrap(False)
        checklist_heading.addWidget(self.task_progress)
        self.layout.addWidget(checklist_bar)
        self.task_page = QWidget()
        self.task_page.setToolTip('순서에 관계없이 처리 · 상태 변경 즉시 저장')
        self.task_layout = QVBoxLayout(self.task_page)
        self.task_layout.setContentsMargins(0,0,0,0)
        self.task_layout.setSpacing(0)
        self.task_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        for task in record.tasks:
            if task.excluded: continue
            row = TaskRow()
            block = QHBoxLayout(row)
            block.setContentsMargins(0,2,0,2)
            block.setSpacing(6)
            block.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
            toggle = TaskCheckBox()
            toggle.setObjectName('taskCircle')
            toggle.setFixedSize(24,24)
            toggle.setTristate(True)
            toggle.setCheckState({'done':Qt.CheckState.Checked,'na':Qt.CheckState.PartiallyChecked,'pending':Qt.CheckState.Unchecked}[task.state])
            toggle.setAccessibleName(task.title+' · '+TASK_STATES[task.state]+' · 완료 전환')
            toggle.setEnabled(not locked_task(task,record))
            toggle.clicked.connect(lambda _, identity=task.id, state=task.state, sid=record.id:
                self.request_task_change(sid,identity,'pending' if state=='done' else 'done'))
            row.activated.connect(lambda box=toggle:(box.setFocus(Qt.FocusReason.MouseFocusReason),box.click()))
            name = label(task.title)
            name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            name.setMinimumWidth(0)
            name.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            if task.state!='pending':name.setStyleSheet('color:#878b91;')
            menu_button=QToolButton();menu_button.setText('⋯');menu_button.setObjectName('taskMenu')
            menu_button.setFixedSize(28,26);menu_button.setAccessibleName(task.title+' 상태 메뉴')
            menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu=QMenu(menu_button);actions={}
            for key,caption in TASK_STATES.items():
                action=menu.addAction(caption);action.setCheckable(True);action.setChecked(task.state==key)
                action.setEnabled(task.state!=key and not locked_task(task,record))
                action.triggered.connect(lambda _, identity=task.id, state=key, sid=record.id:
                    self.request_task_change(sid,identity,state))
                actions[key]=action
            if task.completed_at:
                completed='완료 '+task.completed_at.replace('T',' ')[:19]
                row.setToolTip(completed);toggle.setToolTip(completed);name.setToolTip(completed)
                menu.addSeparator();menu.addAction(completed).setEnabled(False)
            if task.state=='na':name.setText(task.title+' · 해당 없음')
            if locked_task(task,record):row.setToolTip('방문출고는 배차 접수 해당 없음 · 이전 배차 상태와 완료 시각은 보존됩니다.')
            menu_button.setMenu(menu)
            block.addWidget(toggle,0,Qt.AlignmentFlag.AlignTop)
            block.addWidget(name,1)
            from proof_storage import TASKS
            proof=(summary_context or {}).get('proof',{})
            category=proof.get('families',{}).get(task.id) or TASKS.get(task.title.strip())
            if category:
                proof_button=QToolButton();proof_button.setText('증빙 '+str(proof.get(category,0)))
                proof_button.setFixedHeight(24);proof_button.setAccessibleName(task.title+' 증빙 관리')
                hint=('영수증·인수증·거래명세서' if category=='receipt' else '파레트 전표 · '+{'unknown':'출고 여부 미확인','yes':'파레트 출고 있음','no':'파레트 출고 없음'}.get(proof.get('pallet','unknown'),'구분 확인 필요'))
                if task.state=='done' and not proof.get(category,0):hint+=' · 기존 완료 기록 보존 · 증빙 미첨부'
                proof_button.setToolTip(hint+' · 원본 보기·내보내기·삭제 후 복원')
                proof_button.clicked.connect(lambda checked=False,sid=record.id,tid=task.id:self.proof_requested.emit(sid,tid))
                block.addWidget(proof_button,0,Qt.AlignmentFlag.AlignTop);self.proof_buttons[task.id]=proof_button
            block.addWidget(menu_button,0,Qt.AlignmentFlag.AlignTop)
            self.task_actions[task.id],self.task_toggles[task.id],self.task_menu_buttons[task.id]=actions,toggle,menu_button
            self.task_rows[task.id]=row
            self.task_layout.addWidget(row)
        excluded = sum(task.excluded for task in record.tasks)
        if excluded:self.task_layout.addWidget(label(f'제외한 업무 {excluded}개 · 출고 수정에서 복원할 수 있습니다.','muted'))
        self.layout.addWidget(self.task_page)
        if not proof_warning:
            self.layout.addWidget(self.proof_attention)
            self.layout.addWidget(proof_actions)
        dispatch=QWidget();dispatch_layout=QVBoxLayout(dispatch);dispatch_layout.setContentsMargins(0,0,0,0)
        dispatch_layout.addWidget(state_label)
        dispatch_layout.addWidget(label('배차 요청 준비','sectionTitle'));dispatch_layout.addWidget(preparation)
        dispatch_layout.addWidget(label('기사: '+(record.driver or '미정')+'\n차량: '+(record.vehicle or '미정')+'\n'+(record.dispatch_note or '배차 메모 없음')))
        sections=[('dispatch','배차 준비·차량 정보',dispatch),('info','기타 출고 정보',self.info),
                                  ('memo','자유 메모',self.memo),('history','변경 이력',self.history)]
        if self.intake_label is not None:sections.append(('intake','요청서 접수·검토 정보',self.intake_label))
        extras=QWidget();extra_layout=QVBoxLayout(extras);extra_layout.setContentsMargins(0,0,0,0);extra_layout.setSpacing(3)
        if self.document_controls is not None:extra_layout.addWidget(self.document_controls);self.document_controls.show()
        self.extra_section=FoldSection('메모 · 변경 이력 · 원본 문서',extras)
        self.extra_section.toggle.setObjectName('detailsFold')
        self.extra_section.toggle.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        for key,caption,content in sections:
            section = FoldSection(caption,content)
            self.sections[key] = section
            extra_layout.addWidget(section)
            if same and key in opened: section.open()
            section.toggle.toggled.connect(lambda opened: self.extra_section.open() if opened else None)
        self.layout.addWidget(self.extra_section)
        if same and extra_open:self.extra_section.open()
        self.layout.addStretch()
        self.workbench.compose(record,summary_context or {},same,opened)
        if same:self.verticalScrollBar().setValue(scroll)
        else:self.verticalScrollBar().setValue(0)
        self.rendered.emit()

    def ensureWidgetVisible(self,widget,xmargin=50,ymargin=50):
        area=self.workbench.reveal(widget)
        if area is self:return super().ensureWidgetVisible(widget,xmargin,ymargin)
        return area.ensureWidgetVisible(widget,xmargin,ymargin)

    def request_task_change(self,shipment_id,task_id,state):
        if self.record is None or self.record.id!=shipment_id:return
        task=next((t for t in self.record.tasks if t.id==task_id and not t.excluded),None)
        if task is None:return
        if locked_task(task,self.record):return
        # The persisted state stays visible until confirmation and save succeed.
        self.task_toggles[task_id].setCheckState({'done':Qt.CheckState.Checked,'na':Qt.CheckState.PartiallyChecked,'pending':Qt.CheckState.Unchecked}[task.state])
        if state!=task.state:self.task_changed.emit(shipment_id,task_id,state)

    def show_section(self, key):
        if key=='items' and self.items_section is not None:
            self.items_section.open();target=self.items_section
        elif key=='tasks': target=next(iter(self.task_rows.values()),self.task_page) if self.record else self.card
        elif key=='proof':target=self.proof_attention
        elif key in self.sections:
            self.extra_section.open()
            self.sections[key].open()
            target=self.sections[key]
        else:return
        self.ensureWidgetVisible(target,0,12)
