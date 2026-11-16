"""Presentation-only arrangement of existing request review controls.

No record, OCR, settings or save-policy ownership. Keep the same form widgets
alive while switching between input, comparison tools and a larger source view.
"""
from PySide6.QtCore import QObject,Qt,QTimer,Slot,QEvent
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QStackedWidget,
    QComboBox,QDialogButtonBox,QScrollArea,QFrame,QSizePolicy,QLabel)
from shipping_ui import button,plain_label


class SourceStatus(QLabel):
    def __init__(self,parent=None):
        super().__init__(parent);self.full_text=''
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.setText('선택 원문 없음')

    @Slot(str)
    def setText(self,text):
        self.full_text=text;self.setToolTip(text)
        super().setText(self.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,max(1,self.width())))
        self.setAccessibleName(text)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.setText(self.full_text)


class ReviewWorkspace(QObject):
    def __init__(self,dialog):
        super().__init__(dialog);self.dialog=dialog;self.source_only=False;self.saved_sizes=None
        d=dialog;pane=d.evidence;outer=d.layout();left=d.left_tabs.parentWidget();left_layout=left.layout()
        outer.setContentsMargins(10,8,10,8);outer.setSpacing(4)
        # Source tab compatibility: callers still use left_tabs index 0 for source jumps.
        reason=d.left_tabs.widget(1);d.left_tabs.removeTab(1)
        reason_scroll=QScrollArea();reason_scroll.setWidgetResizable(True)
        reason_scroll.setFrameShape(QFrame.Shape.NoFrame);reason_scroll.setWidget(reason)
        pane.tabs.addTab(reason_scroll,'추출 근거')
        d.left_tabs.tabBar().hide();pane.tabs.setTabText(0,'원본')
        for i in range(left_layout.count()):
            widget=left_layout.itemAt(i).widget()
            if isinstance(widget,QLabel):widget.hide()
        left_layout.setSpacing(0)
        # Keep full explanations and live status accessible without consuming canvas height.
        form=d.review_form;form_layout=form.layout()
        for widget in (d.intro,d.review_summary):
            form_layout.removeWidget(widget);reason.layout().insertWidget(0,widget)
        for fold in (d.editor_layout.dispatch_fold,d.review_optional):
            fold.toggle.setToolTip(fold.toggle.text())
        d.editor_layout.dispatch_fold.toggle.setText('운송·배차 정보 · 펼치기')
        d.review_optional.toggle.setText('상태 및 기타 · 펼치기')
        self.stack=QStackedWidget();self.stack.setMinimumWidth(0)
        d.review_splitter.replaceWidget(1,self.stack);self.stack.addWidget(form)
        self.tools_page=QWidget();tools=QVBoxLayout(self.tools_page);tools.setContentsMargins(0,0,0,0);tools.setSpacing(5)
        self.back=button('← 입력으로',lambda:d.review_tools.toggle.setChecked(False));tools.addWidget(self.back)
        mode_row=QHBoxLayout();tools.addLayout(mode_row)
        toolbar=next(pane.layout().itemAt(i).layout() for i in range(pane.layout().count())
                     if pane.layout().itemAt(i).layout() is not None and pane.layout().itemAt(i).layout().indexOf(pane.mode)>=0)
        toolbar.removeWidget(pane.mode);mode_row.addWidget(plain_label('OCR 표시'));mode_row.addWidget(pane.mode,1)
        old_fit=toolbar.itemAt(toolbar.count()-1).widget();toolbar.removeWidget(old_fit);old_fit.hide()
        self.fit_mode=QComboBox();self.fit_mode.addItems(['너비 맞춤','페이지 맞춤'])
        self.fit_mode.setAccessibleName('원본 맞춤 방식');self.fit_mode.activated.connect(self.fit)
        toolbar.addWidget(self.fit_mode)
        # Move existing comparison controls, including source-to-field navigation.
        pane.layout().removeWidget(pane.notice);tools.addWidget(pane.notice)
        comparison=d.review_assistance.comparison;pane.layout().removeWidget(comparison)
        comparison.setMinimumHeight(92);comparison.setMaximumHeight(180);tools.addWidget(comparison)
        related=d.review_assistance.related
        for i in range(pane.layout().count()):
            row=pane.layout().itemAt(i).layout()
            if row is not None and row.indexOf(related)>=0:
                pane.layout().removeItem(row);row.setParent(None);tools.addLayout(row);break
        fold=d.review_tools;left_layout.removeWidget(fold)
        fold.layout().removeWidget(fold.toggle)
        fold.toggle.setText('지정·비교');fold.toggle.setAccessibleName('원문 지정·비교·승인 사전')
        fold.toggle.setToolTip('원문 비교·항목 지정·최초 OCR 전환·승인 사전은 오른쪽 도구에서 확인합니다. 입력은 유지됩니다.')
        tools.addWidget(fold);tools.addStretch()
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.tools_page);self.stack.addWidget(scroll)
        fold.toggle.toggled.connect(self.set_tools)
        bottom=QHBoxLayout();pane.layout().addLayout(bottom)
        self.source_status=SourceStatus();bottom.addWidget(self.source_status,1)
        pane.layout().removeWidget(pane.copy_button);pane.copy_button.setText('복사');bottom.addWidget(pane.copy_button)
        d.destination_source_button=button('하차지 지정',d.choose_destination)
        d.destination_source_button.setToolTip('원본에서 문구를 선택하고 후보를 보정한 뒤 현재 출고의 하차지 입력에만 적용합니다. 최종 저장은 별도입니다.')
        bottom.addWidget(d.destination_source_button)
        bottom.addWidget(fold.toggle)
        pane.view.selection_changed.connect(self.source_selected)
        pane.owner.copy_status.connect(self.source_status.setText)
        # Compact section selector keeps all original tabs/widgets and their signals.
        self.section=QComboBox();self.section.setMinimumWidth(0)
        self.section.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.section.setAccessibleName('검수 입력 구역')
        for i in range(d.tabs.count()):self.section.addItem(d.tabs.tabText(i))
        self.section.setCurrentIndex(d.tabs.currentIndex());d.tabs.tabBar().hide()
        self.section.activated.connect(d.tabs.setCurrentIndex);d.tabs.currentChanged.connect(self.section.setCurrentIndex)
        controls=QWidget();controls_layout=QHBoxLayout(controls);controls_layout.setContentsMargins(0,0,0,0)
        controls_layout.addWidget(self.section,1);form_layout.removeWidget(d.autofill_button)
        d.autofill_button.setText('빈 항목 채우기');controls_layout.addWidget(d.autofill_button)
        form_layout.insertWidget(form_layout.indexOf(d.tabs),controls)
        # Buttons and errors belong to the review, outside both scrolling panels.
        actions=form.findChild(QDialogButtonBox);form_layout.removeWidget(actions)
        form_layout.removeWidget(d.error);outer.addWidget(d.error);outer.addWidget(actions)
        heading=QWidget();head=QHBoxLayout(heading);head.setContentsMargins(0,0,0,0)
        self.heading=plain_label('요청서 검토' if d.existing else '요청서 검수');self.heading.setToolTip(d.windowTitle())
        head.addWidget(self.heading,1)
        self.focus_button=button('원본 크게',self.toggle_source);head.addWidget(self.focus_button)
        outer.insertWidget(0,heading)
        pane.setMinimumWidth(270);form.setMinimumWidth(280);self.stack.setMinimumWidth(280)
        d.review_splitter.setStretchFactor(0,55);d.review_splitter.setStretchFactor(1,45)
        d.editor_layout.scroll.viewport().installEventFilter(self)
        QTimer.singleShot(0,self.initial_size)

    @Slot()
    def initial_size(self):
        width=self.dialog.review_splitter.width();self.dialog.review_splitter.setSizes([int(width*.55),int(width*.45)])
        self.reflow_form()
        self.dialog.evidence.initial_position()

    def reflow_form(self):
        layout=self.dialog.editor_layout
        available=max(1,layout.scroll.viewport().width()-layout.layout.contentsMargins().left()-layout.layout.contentsMargins().right())
        for pair in layout.pairs:pair.width_limit=available;pair.reflow()

    def eventFilter(self,watched,event):
        if event.type()==QEvent.Type.Resize:self.reflow_form()
        return False

    @Slot(int)
    def fit(self,index):
        pane=self.dialog.evidence;pane.fit_mode='width' if index==0 else 'page';pane.fit_document()

    @Slot(bool)
    def set_tools(self,opened):
        if opened and self.source_only:self.toggle_source()
        self.stack.setCurrentIndex(1 if opened else 0)

    @Slot()
    def toggle_source(self):
        self.source_only=not self.source_only
        if self.source_only:self.saved_sizes=self.dialog.review_splitter.sizes()
        self.stack.setVisible(not self.source_only)
        if not self.source_only and self.saved_sizes:self.dialog.review_splitter.setSizes(self.saved_sizes)
        self.focus_button.setText('입력 함께 보기' if self.source_only else '원본 크게')
        QTimer.singleShot(0,self.dialog.evidence.fit_document)

    @Slot(int)
    def source_selected(self,count):
        text=self.dialog.evidence.view.selected_text()
        self.source_status.setText('선택 원문: '+text if count else '선택 원문 없음')

    def show_input(self):
        if self.source_only:self.toggle_source()
        self.dialog.review_tools.toggle.setChecked(False)
