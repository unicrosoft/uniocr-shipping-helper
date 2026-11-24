"""Grouped presentation of existing editor controls. No database or business rules."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QFrame,QLabel,
    QScrollArea,QSizePolicy,QToolButton,QDialog,QDialogButtonBox,QPlainTextEdit,QMessageBox,QStackedWidget)
from shipping_style import SHIPPING_STYLE
from shipping_widgets import FoldSection
from uni_ui.design import field_label,set_field_required


class ColumnPair(QWidget):
    """Keep related columns together, stacking them when the form becomes narrow."""
    def __init__(self,left,right,minimum=600):
        super().__init__();self.left,self.right=left,right;self.two_columns=None;self.minimum=minimum;self.width_limit=None
        self.grid=QGridLayout(self);self.grid.setContentsMargins(0,0,0,0)
        self.grid.setHorizontalSpacing(16);self.grid.setVerticalSpacing(8)
        self.reflow()

    def reflow(self):
        available=self.width() if self.width_limit is None else min(self.width(),self.width_limit)
        two=available>=self.minimum
        if two==self.two_columns:return
        self.two_columns=two
        for widget in (self.left,self.right):self.grid.removeWidget(widget)
        self.grid.addWidget(self.left,0,0,alignment=Qt.AlignmentFlag.AlignTop)
        self.grid.addWidget(self.right,0 if two else 1,1 if two else 0,alignment=Qt.AlignmentFlag.AlignTop)
        self.grid.setColumnStretch(0,1);self.grid.setColumnStretch(1,1 if two else 0)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.reflow()


class ExpandedField(QDialog):
    def __init__(self,control,caption,parent):
        super().__init__(parent);self.control=control;self.initial=control.text()
        self.setObjectName('expandedFieldEditor');self.setWindowTitle(caption+' · 넓게 편집')
        area=self.screen().availableGeometry();self.resize(min(760,area.width()-40),min(350,area.height()-40))
        self.setMinimumSize(440,260)
        layout=QVBoxLayout(self)
        self.note=QLabel('입력 반영 후 출고 수정창의 저장을 눌러야 출고에 저장됩니다.');self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.edit=QPlainTextEdit(self.initial);self.edit.setAccessibleName(caption+' 넓은 입력')
        self.edit.setTabChangesFocus(True);layout.addWidget(self.edit,1)
        actions=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        self.apply_button=actions.button(QDialogButtonBox.StandardButton.Save);self.apply_button.setText('입력 반영')
        actions.button(QDialogButtonBox.StandardButton.Cancel).setText('취소')
        actions.accepted.connect(self.apply);actions.rejected.connect(self.reject);layout.addWidget(actions)

    def apply(self):
        text=self.edit.toPlainText()
        # QLineEdit otherwise silently truncates an overlong pasted value.
        if len(text.encode('utf-16-le',errors='surrogatepass'))//2>self.control.maxLength():
            self.note.setText('기존 입력칸에 담을 수 있는 길이를 넘었습니다. 내용을 줄인 뒤 다시 반영해 주세요. 원래 값은 그대로입니다.')
            return
        self.control.setText(text);self.accept()

    def reject(self):
        from work_input_guard import leave_once
        with leave_once(self) as allowed:
            if not allowed:return
            if self.edit.toPlainText()!=self.initial:
                answer=QMessageBox.question(self,'입력 내용 보관','반영하지 않은 입력을 버리고 닫을까요?',
                    QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)
                if answer!=QMessageBox.StandardButton.Discard:return
            super().reject()


class EditorLayout:
    def __init__(self,dialog,*,review=False):
        self.dialog=dialog;self.review=review;self.sections={};self.pairs=[];self.expansion_buttons={};self.field_actions={};self.expanded_dialog=None
        self.review_keys={control:key for key,control in dialog.inputs.items()}
        self.review_keys.update({getattr(dialog,key):key for key in ('request_date','transport','status','urgent','cancel_reason','shipment_type','visit_date','visit_start','visit_end')})
        self.review_keys.update({dialog.loading:'loading_date',dialog.unloading:'unloading_date'})
        self.review_keys.update({dialog.shipping_company:'shipping_company',dialog.dispatch_method:'dispatch_method'})
        if review:dialog.review_labels={}
        controls=set(dialog.inputs.values())|{dialog.request_date,dialog.loading,dialog.unloading,
            dialog.visit_date,dialog.visit_start,dialog.visit_end,dialog.shipment_type,dialog.transport,
            dialog.status,dialog.urgent,dialog.cancel_reason,dialog.visit_notice,dialog.shipping_company,dialog.dispatch_method}
        controls.update(dialog.reference_controls)
        while dialog.original_form.count():
            item=dialog.original_form.takeAt(0);widget=item.widget()
            if widget is None:continue
            if widget in controls:widget.setParent(None)
            else:widget.hide();widget.deleteLater()
        old_scroll=dialog.tabs.widget(0)
        self.form=QWidget();self.form.setObjectName('editorForm')
        self.layout=QVBoxLayout(self.form);self.layout.setContentsMargins(2,0,8,0);self.layout.setSpacing(3)
        basic=self.section('basic','기본 정보')
        basic.addWidget(self.pair(dialog.reference_select,dialog.reference_unlink))
        basic.addWidget(dialog.reference_status)
        basic.addWidget(self.pair(self.field('거래처',dialog.inputs['customer']),self.field('수신인',dialog.inputs['recipient'])))
        self.configure_date(dialog.request_date,'요청일')
        basic.addWidget(self.field('요청일',dialog.request_date))
        basic.addWidget(self.pair(self.field('출고 회사 · 새 출고 필수',dialog.shipping_company),self.field('배차 수단',dialog.dispatch_method)))

        schedules=self.section('schedules','상차 · 하차 정보')
        loading=self.column();unloading=self.column()
        loading.layout().addWidget(self.field('상차지',dialog.inputs['loading_place'],expand=True))
        self.configure_date(dialog.loading,'상차 예정')
        loading.layout().addWidget(self.field('상차 예정일 · 시간',dialog.loading))
        unloading.layout().addWidget(self.field('하차지',dialog.inputs['unloading_place'],expand=True))
        self.configure_date(dialog.unloading,'하차 예정')
        unloading.layout().addWidget(self.field('하차 예정일 · 시간',dialog.unloading))
        unloading.layout().addWidget(self.field('도착 요청시간',dialog.inputs['arrival_request']))
        unloading.layout().addWidget(self.field('납품 담당자',dialog.reference_contact))
        unloading.layout().addWidget(self.field('납품 연락처',dialog.reference_phone))
        schedules.addWidget(self.pair(loading,unloading))

        visit=self.section('visit','방문 예정 정보')
        self.configure_date(dialog.visit_date,'방문 예정일')
        for clock,caption in ((dialog.visit_start,'방문 시작시간'),(dialog.visit_end,'방문 종료시간')):
            self.configure_clock(clock,caption)
        visit.addWidget(self.pair(self.field('방문 예정일',dialog.visit_date),self.field('방문 장소',dialog.inputs['visit_place'],expand=True)))
        visit.addWidget(self.pair(self.field('방문 시작시간',dialog.visit_start),self.field('방문 종료시간',dialog.visit_end)))
        dialog.visit_notice.show();visit.addWidget(dialog.visit_notice)

        transport=self.section('transport','운송 정보')
        transport.addWidget(self.field('출고 유형',dialog.shipment_type))
        dispatch=self.column()
        dispatch.layout().addWidget(self.pair(self.field('자차 / 용차',dialog.transport),self.field('기사명',dialog.inputs['driver'])))
        dispatch.layout().addWidget(self.pair(self.field('차량 정보',dialog.inputs['vehicle']),self.field('배차 메모',dialog.inputs['dispatch_note'],expand=True)))
        self.dispatch_fold=FoldSection('기존 운송·배차 정보 · 필요 시 보기',dispatch)
        transport.addWidget(self.dispatch_fold)

        state=self.section('state','상태 및 기타')
        state.addWidget(self.pair(self.field('진행 상태',dialog.status),self.field('긴급 여부',dialog.urgent)))
        self.cancel_field=self.field('취소 사유',dialog.cancel_reason,expand=True)
        state.addWidget(self.cancel_field)
        if review:
            box=self.sections['state'];self.layout.removeWidget(box)
            dialog.review_optional=FoldSection('상태 및 기타 · 필요 시 보기',box)
            self.layout.addWidget(dialog.review_optional)
        self.layout.addStretch()
        self.scroll=QScrollArea();self.scroll.setObjectName('editorScroll');self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame);self.scroll.setWidget(self.form)
        dialog.tabs.removeTab(0);dialog.tabs.insertTab(0,self.scroll,'출고 정보');dialog.tabs.setCurrentIndex(0)
        old_scroll.deleteLater()
        dialog.setObjectName('shipmentEditor')
        dialog.save_button.setObjectName('primaryAction')
        dialog.setStyleSheet(SHIPPING_STYLE.replace('QWidget#shippingWorkspace','QDialog#shipmentEditor')+'''
QDialog#shipmentEditor {background:white;}
QLabel#editorHeading {font-size:14px;font-weight:700;color:#25282c;}
QLabel#editorCaption {font-size:12px;color:#777d84;}
QLabel#unspecifiedInput {padding:5px;min-height:20px;border:1px solid #e4e4e8;border-radius:7px;color:#92969c;background:#fafafb;}
QFrame#editorSection {border:0;border-bottom:1px solid #ededf0;}
QScrollArea#editorScroll {border:0;background:white;}
QWidget#editorForm {background:white;}
QDateEdit,QTimeEdit {padding:4px;min-height:20px;border:1px solid #e4e4e8;border-radius:7px;background:white;}
QToolButton#expandField {border:0;padding:2px 4px;}
QLineEdit[cancelled="true"] {border:1px solid #c96a48;background:#fff7ed;}
''')
        dialog.layout().setContentsMargins(14,12,14,12);dialog.layout().setSpacing(8)
        dialog.status.currentIndexChanged.connect(self.update_status)
        self.update_type();self.update_status();self.tab_order()
        dialog.ensurePolished();self.layout.activate()
        if not review:
            area=dialog.screen().availableGeometry()
            dialog.resize(min(900,area.width()-32),min(self.form.sizeHint().height()+120,area.height()-48))

    @staticmethod
    def column():
        widget=QWidget();widget.setMinimumWidth(0)
        layout=QVBoxLayout(widget);layout.setContentsMargins(0,0,0,0);layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        return widget

    def section(self,key,title):
        box=QFrame();box.setObjectName('editorSection');box.setMinimumWidth(0)
        layout=QVBoxLayout(box);layout.setContentsMargins(0,8,0,10);layout.setSpacing(8)
        heading=QLabel(title);heading.setObjectName('editorHeading');layout.addWidget(heading)
        self.layout.addWidget(box);self.sections[key]=box
        return layout

    def pair(self,left,right):
        pair=ColumnPair(left,right,480 if self.review else 600);self.pairs.append(pair);return pair

    def field(self,caption,control,*,expand=False):
        widget=self.column();widget.layout().setSpacing(3)
        widget.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        required=(control is self.dialog.inputs.get('customer') and self.dialog.customer_required) or (control is self.dialog.shipping_company and not self.dialog.record.version)
        title=field_label(caption,control,required=required);title.setObjectName('editorCaption');title.setWordWrap(True);widget.layout().addWidget(title)
        self.dialog.required_labels[control]=title
        if self.review and control in self.review_keys:self.dialog.review_labels[self.review_keys[control]]=title
        control.setMinimumWidth(0);control.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        if expand:
            row=QHBoxLayout();row.setContentsMargins(0,0,0,0);row.setSpacing(2);row.addWidget(control,1)
            button=QToolButton();button.setText('↗');button.setObjectName('expandField')
            button.setAccessibleName(caption+' 넓게 편집');button.setToolTip(caption+'를 넓은 입력창에서 편집')
            button.clicked.connect(lambda:self.expand(control,caption));row.addWidget(button)
            self.expansion_buttons[caption]=button;self.field_actions[control]=button;widget.layout().addLayout(row)
        else:widget.layout().addWidget(control)
        control.show()
        if control is self.dialog.inputs.get('loading_place'):
            from PySide6.QtWidgets import QMenu
            from dispatch_request import recommended_origin
            from dispatch_rule_settings import RuleSettings
            window=self.dialog.window().parentWidget()
            while window is not None and not hasattr(window,'settings_store'):window=window.parentWidget()
            settings=RuleSettings(window.settings_store.path if window is not None else None)
            rules,warning=settings.load()
            self.origin_button=QToolButton();self.origin_button.setText('기본 상차지 선택')
            self.origin_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu=QMenu(self.origin_button)
            if rules is not None:
                for name,address in (('대소',rules.daeso),('신내로',rules.sinnaero)):
                    action=menu.addAction(name+' · '+address)
                    action.triggered.connect(lambda checked=False,address=address:self.choose_origin(control,address))
            self.origin_button.setMenu(menu);self.origin_button.setEnabled(rules is not None)
            widget.layout().addWidget(self.origin_button)
            self.origin_hint=QLabel();self.origin_hint.setWordWrap(True);widget.layout().addWidget(self.origin_hint)
            def hint():
                from shipping_store import Item
                items=[Item(self.dialog.items.item(row,0).text()) for row in range(self.dialog.items.rowCount()) if self.dialog.items.item(row,0)]
                address=recommended_origin(items,rules,control.text())
                self.origin_hint.setText(warning or ('상조용품 · 신내로 추천: '+address+' (선택 후 저장)' if address else '원문 상차지 우선 · 미입력 시 대소 또는 신내로를 선택하세요.'))
            control.textChanged.connect(hint);self.dialog.items.itemChanged.connect(hint);hint()
        return widget

    def choose_origin(self,control,address):
        if control.text().strip() and control.text()!=address:
            if QMessageBox.question(self.dialog,'상차지 변경','입력된 상차지를 선택한 주소로 바꿀까요? 원본 요청서는 유지됩니다.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        control.setText(address)

    def expand(self,control,caption):
        if self.expanded_dialog is not None:return
        editor=ExpandedField(control,caption,self.dialog);self.expanded_dialog=editor
        try:editor.exec()
        finally:self.expanded_dialog=None;editor.deleteLater()

    @staticmethod
    def optional_input(control,message):
        stack=QStackedWidget();placeholder=QLabel(message);placeholder.setObjectName('unspecifiedInput')
        stack.addWidget(placeholder);stack.addWidget(control)
        return stack,placeholder

    @staticmethod
    def configure_date(control,caption):
        row=control.layout()
        while row.count():row.takeAt(0)
        stacked=QVBoxLayout();stacked.setContentsMargins(0,0,0,0);stacked.setSpacing(4)
        day=QHBoxLayout();day.setContentsMargins(0,0,0,0);day.setSpacing(6)
        day_stack,control.unknown_day=EditorLayout.optional_input(control.day,'날짜 미지정')
        day.addWidget(control.known);day.addWidget(day_stack,1);stacked.addLayout(day)
        control.day.setMinimumWidth(120);control.day.setAccessibleName(caption+' 날짜')
        control.known.setAccessibleName(caption+' 날짜 지정')
        if control.time_known is not None:
            clock=QHBoxLayout();clock.setContentsMargins(0,0,0,0);clock.setSpacing(6)
            time_stack,control.unknown_time=EditorLayout.optional_input(control.time,'시간 미지정')
            clock.addWidget(control.time_known);clock.addWidget(time_stack,1);stacked.addLayout(clock)
            control.time.setAccessibleName(caption+' 시간');control.time_known.setAccessibleName(caption+' 시간 지정')
        row.addLayout(stacked)
        def update(*_):
            day_stack.setCurrentIndex(1 if control.known.isChecked() else 0)
            if control.time_known is not None:
                time_stack.setCurrentIndex(1 if control.known.isChecked() and control.time_known.isChecked() else 0)
        control.known.toggled.connect(update)
        if control.time_known is not None:control.time_known.toggled.connect(update)
        update()

    @staticmethod
    def configure_clock(control,caption):
        control.time.setAccessibleName(caption);control.known.setAccessibleName(caption+' 지정')
        row=control.layout();row.removeWidget(control.time)
        stack,control.unknown_time=EditorLayout.optional_input(control.time,'시간 미지정')
        row.insertWidget(1,stack,1)
        def update(*_):stack.setCurrentIndex(1 if control.known.isChecked() else 0)
        control.known.toggled.connect(update);update()

    def update_type(self):
        visiting=self.dialog.shipment_type.currentData()=='visit'
        self.sections['schedules'].setVisible(not visiting);self.sections['visit'].setVisible(visiting)
        self.dispatch_fold.toggle.setVisible(visiting)
        self.dispatch_fold.toggle.setChecked(not visiting)
        self.dispatch_fold.set_open(not visiting)

    def update_status(self):
        control=self.dialog.cancel_reason;control.setProperty('cancelled',self.dialog.status.currentData()=='cancelled')
        set_field_required(self.dialog.required_labels[control],'취소 사유',control,required=self.dialog.status.currentData()=='cancelled')
        control.style().unpolish(control);control.style().polish(control)

    def tab_order(self):
        d=self.dialog
        ordered=[d.reference_select,d.reference_unlink,d.inputs['customer'],d.inputs['recipient'],d.request_date.known,d.request_date.day,d.shipping_company,d.dispatch_method]
        for place,control in ((d.inputs['loading_place'],d.loading),(d.inputs['unloading_place'],d.unloading)):
            ordered.extend((place,control.known,control.day,control.time_known,control.time))
        ordered.extend((d.inputs['arrival_request'],d.reference_contact,d.reference_phone,d.visit_date.known,d.visit_date.day,d.inputs['visit_place'],
            d.visit_start.known,d.visit_start.time,d.visit_end.known,d.visit_end.time,d.shipment_type,
            self.dispatch_fold.toggle,d.transport,d.inputs['driver'],d.inputs['vehicle'],d.inputs['dispatch_note'],
            d.status,d.urgent,d.cancel_reason,d.save_button))
        expanded=[]
        for control in ordered:
            expanded.append(control)
            if control in self.field_actions:expanded.append(self.field_actions[control])
        for first,second in zip(expanded,expanded[1:]):QWidget.setTabOrder(first,second)
