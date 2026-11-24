"""Required captions and draft/ready proposals; never validate or save business data."""
from html import escape
from PySide6.QtCore import QObject, Qt,QRect,Signal,QSize
from PySide6.QtGui import QColor,QPalette
from PySide6.QtWidgets import QComboBox,QLineEdit,QPlainTextEdit,QHeaderView,QStyleOptionHeader,QStyle,QLabel,QSizePolicy
from .widgets import label


def field_label(caption, control, *, required=False):
    result=label(caption)
    set_field_required(result,caption,control,required=required)
    return result


def set_field_required(result,caption,control,*,required=True):
    """Update presentation only, including reversible conditional requirements."""
    if control.property('uniRequiredAccessibleBase') is None:
        control.setProperty('uniRequiredAccessibleBase',control.accessibleName() or caption)
    name=control.property('uniRequiredAccessibleBase')
    if required:
        result.setTextFormat(Qt.TextFormat.RichText)
        result.setText(escape(caption)+' <span style="color:#B42318">*</span>')
    else:
        result.setTextFormat(Qt.TextFormat.PlainText);result.setText(caption)
    result.setBuddy(control)
    if required and '필수' not in name:name+=' 필수'
    control.setAccessibleName(name)
    control.setProperty('uniRequiredFieldCaption',caption)
    result.setProperty('uniRequired',required)
    return result


def mark_form_required(form,controls):
    """Decorate explicitly supplied existing form fields; infer no business rules."""
    result={}
    for control in controls:
        caption=form.labelForField(control)
        if caption is None:raise ValueError('Required control needs an existing caption')
        title=caption.property('uniRequiredCaption') or caption.text()
        caption.setProperty('uniRequiredCaption',title)
        set_field_required(caption,title,control)
        result[control]=caption
    return result


class RequiredHeader(QHeaderView):
    """Paint explicit required input captions without changing table data/geometry."""
    def __init__(self,columns,parent):
        super().__init__(Qt.Orientation.Horizontal,parent);self.required_columns=dict(columns)

    def paintSection(self,painter,rect,index):
        if index not in self.required_columns:return super().paintSection(painter,rect,index)
        caption,suffix=self.required_columns[index]
        option=QStyleOptionHeader();self.initStyleOption(option);self.initStyleOptionForIndex(option,index);option.rect=rect;option.text=''
        painter.save();painter.setFont(self.font())
        self.style().drawControl(QStyle.ControlElement.CE_Header,option,painter,self)
        area=self.style().subElementRect(QStyle.SubElement.SE_HeaderLabel,option,self).adjusted(4,0,-4,0)
        metrics=painter.fontMetrics();star=' *';tail=metrics.horizontalAdvance(star+suffix)
        text=metrics.elidedText(caption,Qt.TextElideMode.ElideRight,max(0,area.width()-tail))
        width=metrics.horizontalAdvance(text)+tail;left=area.x()
        if option.textAlignment&Qt.AlignmentFlag.AlignHCenter:left+=(area.width()-width)//2
        elif option.textAlignment&Qt.AlignmentFlag.AlignRight:left+=area.width()-width
        painter.setClipRect(area)
        for value,color in ((text,option.palette.color(QPalette.ColorRole.ButtonText)),(star,QColor('#B42318')),(suffix,option.palette.color(QPalette.ColorRole.ButtonText))):
            span=metrics.horizontalAdvance(value)
            painter.setPen(color);painter.drawText(QRect(left,area.y(),span,area.height()),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,value);left+=span
        painter.restore()


def mark_required_columns(table,columns,*,purpose='저장 시 필수'):
    """Call while constructing an input table, before configuring its header."""
    previous=table.horizontalHeader();state=previous.saveState();header=RequiredHeader(columns,table)
    for name in ('sectionsClickable','sectionsMovable','highlightSections','cascadingSectionResizes','stretchLastSection'):
        getattr(header,'set'+name[0].upper()+name[1:])(getattr(previous,name)())
    header.setDefaultAlignment(previous.defaultAlignment());header.setMinimumSectionSize(previous.minimumSectionSize())
    table.setHorizontalHeader(header)
    if not header.restoreState(state):raise ValueError('Cannot preserve existing header layout')
    for index,(caption,suffix) in columns.items():
        item=table.horizontalHeaderItem(index)
        if item is not None:
            description=caption+' · '+purpose+suffix
            item.setToolTip(description);item.setData(Qt.ItemDataRole.AccessibleDescriptionRole,description)
    return header


class AutomaticSaveState(QObject):
    """An explicit Save action remains with the caller; this updates display only."""
    changed=Signal()
    def __init__(self,state,required_controls,parent):
        super().__init__(parent)
        if any(state.findData(key)<0 for key in ('draft','ready')):
            raise ValueError('Use existing draft and ready choices')
        self.state=state;self.controls=tuple(required_controls)
        for control in self.controls:
            if isinstance(control,QComboBox):signal=control.currentIndexChanged
            elif isinstance(control,(QLineEdit,QPlainTextEdit)):signal=control.textChanged
            else:raise TypeError('Unsupported required control')
            signal.connect(self.refresh)
        state.setEnabled(False);state.setAccessibleName('저장 구분 자동')
        state.setToolTip('필수 입력에 따라 자동으로 구분합니다. 실제 반영은 저장 버튼을 눌렀을 때 수행합니다.')
        self.refresh()

    def missing(self):
        def present(control):
            value=(control.currentData() if isinstance(control,QComboBox) else
                   control.toPlainText() if isinstance(control,QPlainTextEdit) else control.text())
            return value is not None and (bool(value.strip()) if isinstance(value,str) else True)
        return tuple((c.property('uniRequiredFieldCaption') or c.accessibleName() or '필수 항목').removesuffix(' 필수').removesuffix(' ·') for c in self.controls if not present(c))

    def refresh(self,*_):
        key='draft' if self.missing() else 'ready'
        self.state.setCurrentIndex(self.state.findData(key))
        self.changed.emit()


class AutomaticSaveAction(QObject):
    """Display-only routing proposal. Business rules and writes remain callers'."""
    changed=Signal()
    def __init__(self,button,parent,*,missing,can_draft,ready_enabled=lambda:True,ready_text='저장',signals=()):
        super().__init__(parent)
        self.button=button;self.missing=missing;self.can_draft=can_draft
        self.ready_enabled=ready_enabled;self.ready_text=ready_text
        for signal in signals:signal.connect(self.refresh)
        self.refresh()

    def refresh(self,*_):
        missing=tuple(self.missing());draft=bool(missing)
        text='임시 저장' if draft else self.ready_text() if callable(self.ready_text) else self.ready_text
        self.button.setText(text);self.button.setProperty('uniSaveRoute','draft' if draft else 'ready')
        detail=('필수 입력 부족: '+', '.join(missing)+' · 현재 입력만 임시 보관합니다. 정상 기록과 완료 상태는 바뀌지 않습니다.' if draft else
                '필수 입력 완료 · 저장 전입니다. 저장할 때 기존 형식·연결·중복 검증과 확인 절차를 거칩니다.')
        self.button.setToolTip(detail);self.button.setAccessibleDescription(detail)
        self.button.setEnabled(bool(self.can_draft() if draft else self.ready_enabled()))
        self.changed.emit()


class MissingFieldsNotice(QLabel):
    """Compact, read-only reasons from the caller's existing presence rules."""
    def __init__(self,parent,source,*,changed):
        super().__init__(parent);self.source=source;self.fields=();self.full_text=''
        self.setObjectName('requiredMissingNotice');self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAccessibleName('임시 저장 사유');self.setMargin(4)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)
        self.setStyleSheet('QLabel#requiredMissingNotice {color:#9A5700;background:#FFF0C2;border-radius:4px;font-size:16px;}')
        changed.connect(self.refresh);self.refresh()

    def refresh(self,*_):
        self.fields=tuple(dict.fromkeys(self.source()))
        self.full_text=('필수 미입력 '+str(len(self.fields))+'개: '+' · '.join(self.fields)) if self.fields else ''
        self.setToolTip(self.full_text);self.setAccessibleDescription(self.full_text)
        self.setVisible(bool(self.fields));self.update_text();self.updateGeometry()

    def update_text(self):
        self.setText(self.fontMetrics().elidedText(self.full_text,Qt.TextElideMode.ElideRight,max(0,self.contentsRect().width()-2*self.margin())))

    def sizeHint(self):return QSize(0,self.fontMetrics().height()+2*self.margin())
    def minimumSizeHint(self):return self.sizeHint()
    def resizeEvent(self,event):
        super().resizeEvent(event);self.update_text()
