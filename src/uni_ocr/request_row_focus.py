"""A non-interactive row annotation, separate from original-text copy selection."""
from PySide6.QtCore import Qt,QRectF,QTimer,QObject,Slot
from PySide6.QtGui import QColor,QPen,QBrush
from PySide6.QtWidgets import QWidget,QHBoxLayout
from shipping_ui import plain_label,button
from row_location import locate_row


class RowFocus(QObject):
    def __init__(self,pane,scope,dictionary):
        super().__init__(pane)
        self.pane=pane;self.location=locate_row(pane.packet,scope,dictionary)
        self.marker=None;self.target_index=None
        self.bar=QWidget();layout=QHBoxLayout(self.bar);layout.setContentsMargins(0,2,0,2)
        self.label=plain_label();self.label.setMinimumWidth(0)
        self.label.setStyleSheet('color:#0f766e;background:#effaf7;padding:5px;border-radius:5px;')
        self.jump_button=button('해당 행으로',self.jump)
        self.jump_button.setAccessibleName('검토할 원본 페이지와 행으로 이동')
        layout.addWidget(self.label,1);layout.addWidget(self.jump_button)
        pane.layout().insertWidget(1,self.bar)
        if self.location:
            loc=self.location
            self.target_index=next((i for i,(s,p) in enumerate(pane.page_refs) if (s.id,p.index)==(loc.source_id,loc.page)),None)
        self.jump_button.setEnabled(self.target_index is not None)
        self.label.setText(self.caption() if self.location else '원본 행 위치 확인 필요 · 임의로 다른 행을 강조하지 않았습니다.')
        self.label.setToolTip('초록 테두리는 검토할 출고 행입니다. 파란 복사 선택과 별개이며 원본 이미지·OCR·저장값을 바꾸지 않습니다.')

    def caption(self):
        loc=self.location
        return f'검토할 출고 · {loc.page+1}쪽 · 표 {loc.row}/{loc.row_count}행'

    def current_is_target(self):return self.target_index is not None and self.pane.pages.currentIndex()==self.target_index

    def before_page(self):
        # PageView.set_page owns clearing the old scene, including this annotation.
        self.marker=None

    def page_failed(self):
        self.marker=None;self.jump_button.setEnabled(False)
        self.label.setText('원본 이미지를 표시하지 못해 행을 강조하지 않았습니다.')

    def page_loaded(self):
        if self.location is None:return
        self.jump_button.setEnabled(True)
        if not self.current_is_target():
            self.label.setText('다른 페이지를 보는 중 · '+self.caption());return
        self.label.setText(self.caption())
        x1,y1,x2,y2=self.location.box
        pen=QPen(QColor('#0f766e'),2.5);pen.setCosmetic(True)
        self.marker=self.pane.view.scene().addRect(QRectF(x1,y1,x2-x1,y2-y1),pen,QBrush(QColor(13,148,136,24)))
        self.marker.setZValue(.25);self.marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.marker.setToolTip(self.caption()+' · 복사 선택과 별개')
        if self.pane.initial_fit:QTimer.singleShot(0,self.center)

    @Slot()
    def center(self):
        if not self.current_is_target() or self.marker is None or not self.pane.isVisible():return
        view=self.pane.view;rect=self.marker.rect()
        image=view.sceneRect();margin=max(20.,rect.height())
        context=rect.adjusted(-15,-margin,15,margin).intersected(image)
        view.fitInView(context,Qt.AspectRatioMode.KeepAspectRatio)
        view.centerOn(rect.center())

    def jump(self):
        if self.target_index is None:return
        self.pane.tabs.setCurrentIndex(0)
        self.pane.pages.setCurrentIndex(self.target_index)
        self.center()
        self.pane.view.setFocus(Qt.FocusReason.OtherFocusReason)
