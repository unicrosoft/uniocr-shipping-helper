"""Isolated approved preview UI; no recognition or registration commands."""
from PySide6.QtCore import Signal,Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTabWidget
from uni_ui.design import apply_design,label
from .pane import DocumentPane

SCREENS={'N22':'UniOCR · 기존 구조 유지','N23':'요청서 검수 · 기존 구조 유지'}


class OcrPreviewWorkspace(QWidget):
    screen_changed=Signal(str)

    def __init__(self,content):
        super().__init__();self.content=content;self.current_code='N22'
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        layout=QVBoxLayout(self);layout.setContentsMargins(32,32,32,24);layout.setSpacing(24)
        self.heading=label(SCREENS['N22'],'title');layout.addWidget(self.heading)
        layout.addWidget(label('N22·N23 UI 단독 검토 · 합성 문서 · OCR·영역 재인식·복사·등록은 연결하지 않았습니다.','muted'))
        self.tabs=QTabWidget();self.reader=DocumentPane(content);self.review=DocumentPane(content,review=True)
        self.tabs.addTab(self.reader,'UniOCR');self.tabs.addTab(self.review,'요청서 검수');layout.addWidget(self.tabs,1)
        self.tabs.currentChanged.connect(self.changed);apply_design(self)

    def changed(self,index):
        self.current_code=tuple(SCREENS)[index];self.heading.setText(SCREENS[self.current_code]);self.screen_changed.emit(self.current_code)

    def show_screen(self,code):
        if code not in SCREENS:raise ValueError('Unknown OCR preview screen')
        self.tabs.setCurrentIndex(tuple(SCREENS).index(code))

    def review_values(self):return self.review.values()
