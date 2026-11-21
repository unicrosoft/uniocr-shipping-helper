"""Approved N22/N23 inner structure. Shared styling, frozen layout metrics."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel
from uni_ui.design import button,label,panel,row,line_edit

UNCONNECTED='UI 검토 단계입니다. 실제 업무 처리는 연결하지 않았습니다.'


def frozen_row(*widgets,stretch=False):
    result=row(*widgets,stretch=stretch);result.layout().setSpacing(12);return result


def frozen_panel(title):
    result,layout=panel(title);layout.setContentsMargins(18,18,18,18);layout.setSpacing(12);return result,layout


def inactive(caption):
    result=button(caption,enabled=False,icon_name='plus' if caption=='검수한 내용으로 출고 등록' else None)
    result.setToolTip(UNCONNECTED);return result


class DocumentPane(QWidget):
    def __init__(self,content,*,review=False):
        super().__init__();self.content=content;self.review=review
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(14)
        self.open=inactive('파일 열기');self.region=inactive('영역 재인식');self.enlarge=inactive('원문 크게 보기')
        layout.addWidget(frozen_row(self.open,self.region,self.enlarge,stretch=True))
        body=QWidget();self.columns=QHBoxLayout(body);self.columns.setContentsMargins(0,0,0,0);self.columns.setSpacing(22)
        self.source,source_layout=frozen_panel('원본 요청서 · 합성 이미지 예시')
        self.paper=QLabel(content.source_text);self.paper.setTextFormat(Qt.TextFormat.PlainText)
        self.paper.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
        self.paper.setStyleSheet('background: #FFFFFF; color: #202735; padding: 38px; font-size: 24px;')
        source_layout.addWidget(self.paper,1);self.columns.addWidget(self.source,5)
        self.target,target_layout=frozen_panel('추출 후보와 검수 입력' if review else 'OCR 원문 / 선택한 글자 미리보기')
        target_layout.addWidget(label('원문과 수정 입력을 분리합니다.','muted'))
        self.form=QWidget();self.grid=QGridLayout(self.form);self.grid.setContentsMargins(0,0,0,0);self.grid.setHorizontalSpacing(28);self.grid.setVerticalSpacing(10)
        self.inputs={}
        for i,(name,value) in enumerate(content.fields):
            r=(i//2)*2;c=i%2;self.grid.addWidget(label(name,'muted'),r,c)
            control=line_edit(value) if review else label(value)
            control.setMinimumHeight(48 if review else 35);control.setToolTip(value);control.setAccessibleName(name)
            if review:control.textChanged.connect(control.setToolTip)
            self.grid.addWidget(control,r+1,c);self.inputs[name]=control
        for c in (0,1):self.grid.setColumnStretch(c,1)
        target_layout.addWidget(self.form);target_layout.addWidget(label('날짜 판단 근거','section'))
        self.reason=label(content.date_basis,'warning');target_layout.addWidget(self.reason)
        self.destination=inactive('원본에서 하차지 지정');target_layout.addWidget(self.destination);target_layout.addStretch()
        self.columns.addWidget(self.target,4);layout.addWidget(body,1)
        self.register=inactive('검수한 내용으로 출고 등록');self.copy=inactive('원문 복사')
        layout.addWidget(frozen_row(self.register,self.copy,stretch=True))

    def values(self):return {name:control.text() for name,control in self.inputs.items()}
