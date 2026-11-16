"""Presentation-only OCR review layout. Synthetic data, no product imports or DB."""
from pathlib import Path
from io import BytesIO
import sys
from PIL import Image,ImageDraw,ImageFont
AUDIT={'network_attempts':0,'database_attempts':0}
def guard(event,args):
    if event=='sqlite3.connect':
        AUDIT['database_attempts']+=1;raise PermissionError('This UI preview does not open databases')
    if event in {'socket.connect','socket.connect_ex','socket.getaddrinfo','socket.sendto','socket.bind'}:
        AUDIT['network_attempts']+=1;raise PermissionError('This UI preview is offline')
sys.addaudithook(guard)
from PySide6.QtCore import Qt,QTimer,QRectF,Signal
from PySide6.QtGui import QColor,QFont,QFontDatabase,QPainter,QPen,QBrush,QPixmap,QImage,QKeySequence,QShortcut
from PySide6.QtWidgets import (QApplication,QDialog,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QComboBox,QLineEdit,QPlainTextEdit,QStackedWidget,QScrollArea,QSplitter,QTabWidget,
    QTableWidget,QTableWidgetItem,QHeaderView,QGraphicsView,QGraphicsScene,QMessageBox,QFrame)

ROOT=Path(__file__).resolve().parents[2]
FONT_FAMILY='Malgun Gothic'
def install_fonts(app):
    global FONT_FAMILY
    for name in ('malgun.ttf','malgunbd.ttf'):
        identifier=QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+name)
        families=QFontDatabase.applicationFontFamilies(identifier)
        if families:FONT_FAMILY=families[0]
    font=QFont(FONT_FAMILY);font.setPixelSize(14);app.setFont(font)
SOURCE_LINES=['요청일: 2034-06-21','거래처: 합성 요청 거래처','수신인: 합성수신',
    '상차지: 충북 음성군 합성로 1','하차지: 서울 합성로 2','상차일: 2034-06-21',
    '하차일: 2034-06-22','도착요청시간: 오전 중','품목: SyntheticA 수량: 12 단위: 박스',
    '품목: SyntheticB 수량: 7 단위: 박스','특이사항: 합성 원문 보존']
RAW='\n'.join(SOURCE_LINES)


def source_fixture():
    # Match the existing input-probe paper pixels exactly for a fair UI comparison.
    image=Image.new('RGB',(1200,1600),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',28);quantity=None
    for line,text in enumerate(SOURCE_LINES):
        x=30;y=30+line*65
        for token in text.split():
            width=int(draw.textlength(token,font=font));draw.text((x,y),token,font=font,fill='black')
            if token=='12':quantity=QRectF(x-5,y-4,width+10,46)
            x+=width+12
    output=BytesIO();image.save(output,format='PNG');return output.getvalue(),quantity


def button(text,callback=None):
    b=QPushButton(text)
    if callback:b.clicked.connect(callback)
    return b


def label(text,muted=False):
    w=QLabel(text);w.setWordWrap(True)
    if muted:w.setObjectName('muted')
    return w


def scrolled(widget):
    area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.Shape.NoFrame);area.setWidget(widget)
    return area


class SourceView(QGraphicsView):
    selected=Signal(str)
    def __init__(self):
        super().__init__();self.setScene(QGraphicsScene(self));self.setMinimumHeight(170)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag);self.mode='width'
        self.source_bytes,self.quantity_rect=source_fixture();image=QImage.fromData(self.source_bytes,'PNG')
        self.scene().addPixmap(QPixmap.fromImage(image));self.scene().setSceneRect(0,0,image.width(),image.height())
        self.marker=self.scene().addRect(self.quantity_rect,QPen(QColor('#3977dc'),3),QBrush(QColor(105,155,247,50)))
    def fit(self,mode=None):
        if mode:self.mode=mode
        if self.mode=='width':
            self.resetTransform();s=max(.1,(self.viewport().width()-20)/self.sceneRect().width());self.scale(s,s)
            self.horizontalScrollBar().setValue(0);self.verticalScrollBar().setValue(0)
        elif self.mode=='page':self.fitInView(self.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.mode in ('width','page'):self.fit()
    def zoom(self,factor):self.mode='manual';self.scale(factor,factor)
    def focus_quantity(self):
        self.marker.setRect(self.quantity_rect);self.ensureVisible(self.marker,30,35);self.selected.emit('12')
    def mouseDoubleClickEvent(self,event):self.focus_quantity();event.accept()


class Preview(QDialog):
    def __init__(self,theme='dark'):
        super().__init__();self.setWindowTitle('업무돌이 · OCR 검수 UI 시안 · 합성 자료')
        self.setMinimumSize(620,360);self.dirty=False;self.pending=True;self.source_only=False
        self.root=QVBoxLayout(self);self.root.setContentsMargins(10,8,10,8);self.root.setSpacing(6)
        header=QHBoxLayout();self.heading=label('요청서 검수');self.heading.setObjectName('heading');header.addWidget(self.heading)
        self.summary=label('원문 대조 중');self.summary.setObjectName('warning');header.addWidget(self.summary);header.addStretch()
        self.focus_button=button('원본 크게',self.toggle_source);header.addWidget(self.focus_button)
        self.theme_button=button('라이트' if theme=='dark' else '다크',self.toggle_theme);header.addWidget(self.theme_button);self.root.addLayout(header)
        self.splitter=QSplitter(Qt.Orientation.Horizontal);self.splitter.setChildrenCollapsible(False)
        self.left=QWidget();left=QVBoxLayout(self.left);left.setContentsMargins(0,0,0,0);left.setSpacing(4)
        tools=QHBoxLayout();self.pages=QComboBox();self.pages.addItems(['합성 요청서 · 1/1쪽']);self.pages.setMinimumWidth(0);tools.addWidget(self.pages,1)
        tools.addWidget(button('-',lambda:self.view.zoom(1/1.2)));tools.addWidget(button('+',lambda:self.view.zoom(1.2)))
        self.fit_mode=QComboBox();self.fit_mode.addItems(['너비 맞춤','페이지 맞춤']);self.fit_mode.currentIndexChanged.connect(lambda i:self.view.fit('width' if i==0 else 'page'));tools.addWidget(self.fit_mode);left.addLayout(tools)
        self.source_tabs=QTabWidget();self.view=SourceView();self.source_tabs.addTab(self.view,'원본')
        raw=QPlainTextEdit(RAW);raw.setReadOnly(True);self.source_tabs.addTab(raw,'OCR 원문')
        origin=QPlainTextEdit('날짜 판단 근거\n\n상차일 2034-06-21: 원문에 연도 명시\n하차일 2034-06-22: 원문에 연도 명시\n상차시간: 원문에 없어 확인 필요\n\n추출 근거·검수 이력·최초 OCR 전환은 기존 기능을 유지합니다.');origin.setReadOnly(True);self.source_tabs.addTab(origin,'추출 근거')
        left.addWidget(self.source_tabs,1)
        selection=QHBoxLayout();self.selection=QLabel('선택 원문 없음');self.selection.setObjectName('muted');selection.addWidget(self.selection,1)
        selection.addWidget(button('복사',lambda:self.status.setText('시안 · 원문 복사 기능은 실제 연결 전입니다.')))
        self.tools_button=button('지정·비교',self.show_tools);selection.addWidget(self.tools_button);left.addLayout(selection)
        self.view.selected.connect(lambda text:self.selection.setText('선택 원문: '+text))
        self.right=QWidget();right=QVBoxLayout(self.right);right.setContentsMargins(0,0,0,0);right.setSpacing(4)
        nav=QHBoxLayout();self.issues=QComboBox();self.issues.addItems(['상차시간 · 확인 필요','출고 회사 · 직접 선택','수량 · 원문 대조']);self.issues.setMinimumWidth(0)
        nav.addWidget(button('이전',lambda:self.navigate(-1)));nav.addWidget(self.issues,1);nav.addWidget(button('다음',lambda:self.navigate(1)));right.addLayout(nav)
        self.section=QComboBox();self.section.addItems(['출고 정보','품목·수량','체크리스트','특이사항·메모'])
        sections=QHBoxLayout();sections.addWidget(self.section,1);sections.addWidget(button('빈 항목 채우기',lambda:self.status.setText('시안 · 자동 분류는 기존 규칙을 연결할 예정입니다.')));right.addLayout(sections)
        self.right_stack=QStackedWidget();self.editor_pages=QStackedWidget();self.right_stack.addWidget(self.editor_pages)
        self.inputs={};basic=QWidget();form=QVBoxLayout(basic);form.setContentsMargins(4,4,4,4);form.setSpacing(8)
        for key,caption,value in [('company','출고 회사 · 직접 선택',''),('customer','거래처','합성 요청 거래처'),('recipient','수신인','합성수신'),('loading','상차일','2034-06-21'),('clock','상차시간 · 미정 유지',''),('from','상차지','충북 음성군 합성로 1'),('to','하차지','서울 합성로 2'),('unload','하차일','2034-06-22'),('arrival','도착 요청시간','오전 중')]:
            form.addWidget(label(caption));edit=QLineEdit(value);edit.setPlaceholderText('미정 · 직접 확인');self.inputs[key]=edit;edit.textEdited.connect(self.mark_dirty);form.addWidget(edit)
        form.addStretch();self.editor_pages.addWidget(scrolled(basic))
        items=QWidget();il=QVBoxLayout(items);il.setContentsMargins(0,0,0,0)
        self.table=QTableWidget(2,5);self.table.setHorizontalHeaderLabels(['품목','수량','단위','규격','비고'])
        for row,values in enumerate([['SyntheticA','12','박스','',''],['SyntheticB','7','박스','','']]):
            for col,text in enumerate(values):self.table.setItem(row,col,QTableWidgetItem(text))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents);self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemChanged.connect(self.mark_dirty);self.table.cellClicked.connect(lambda r,c:self.view.focus_quantity());il.addWidget(self.table,1)
        il.addWidget(label('수량은 입력한 표현 그대로 보관합니다.',True))
        item_actions=QHBoxLayout();item_actions.addWidget(button('추가',self.add_item));item_actions.addWidget(button('선택 제거',self.remove_item));item_actions.addWidget(button('제거 취소',self.restore_item));il.addLayout(item_actions);self.removed=[];self.editor_pages.addWidget(items)
        tasks=QPlainTextEdit('출고요청서 공유 · 미완료\n물품 및 수량 확인 · 미완료\n배차 접수 · 미완료\n영수증 처리 · 미완료\n전표 마감 · 미완료');tasks.setReadOnly(True);self.editor_pages.addWidget(tasks)
        memo_page=QWidget();ml=QVBoxLayout(memo_page);ml.setContentsMargins(4,4,4,4);ml.addWidget(label('특이사항 원문'))
        special=QPlainTextEdit('합성 원문 보존');special.setReadOnly(True);special.setMaximumHeight(100);ml.addWidget(special);ml.addWidget(label('메모 · 수정 중 입력 보호'))
        self.memo=QPlainTextEdit('');self.memo.setPlaceholderText('검수 메모를 입력하세요.');self.memo.textChanged.connect(self.mark_dirty);ml.addWidget(self.memo,1);self.editor_pages.addWidget(memo_page)
        self.section.currentIndexChanged.connect(self.editor_pages.setCurrentIndex)
        utility=QWidget();ul=QVBoxLayout(utility);ul.setContentsMargins(4,4,4,4);ul.addWidget(button('← 입력으로',self.hide_tools));ul.addWidget(label('선택 원문과 입력값 비교'))
        ul.addWidget(label('OCR 원문: 12\n현재 수량: 12'));target=QComboBox();target.addItems(['선택 품목 행 · 수량','거래처','상차일','하차일']);ul.addWidget(target)
        ul.addWidget(button('선택 글자를 항목에 넣기',lambda:self.status.setText('시안 · 실제 원문 지정은 기존 기능을 연결할 예정입니다.')))
        for text in ('영역 재인식','최초 OCR / 검수 OCR','항목명·거래처·하차지 사전','사전 관리','날짜 판단 근거·검수 이력'):ul.addWidget(button(text,lambda:self.status.setText('시안 · 기존 기능의 진입 위치입니다.')))
        ul.addStretch();self.right_stack.addWidget(scrolled(utility));right.addWidget(self.right_stack,1)
        self.splitter.addWidget(self.left);self.splitter.addWidget(self.right);self.root.addWidget(self.splitter,1)
        footer=QHBoxLayout();self.status=label('UI 시안 · 합성 자료',True);footer.addWidget(self.status,1)
        self.cancel=button('취소',self.reject);footer.addWidget(self.cancel);self.save=button('검수 완료 · 출고 등록',self.save_memory);self.save.setObjectName('primary');footer.addWidget(self.save);self.root.addLayout(footer)
        self.issues.activated.connect(lambda _:self.view.focus_quantity())
        self.shortcuts=[QShortcut(QKeySequence('F6'),self),QShortcut(QKeySequence('Shift+F6'),self)]
        self.shortcuts[0].activated.connect(lambda:self.navigate(1));self.shortcuts[1].activated.connect(lambda:self.navigate(-1))
        self.apply_theme(theme);QTimer.singleShot(0,lambda:self.splitter.setSizes([550,440]));QTimer.singleShot(30,self.view.fit)
    def add_item(self):self.table.insertRow(self.table.rowCount());self.mark_dirty()
    def remove_item(self):
        row=self.table.currentRow()
        if row>=0:
            self.removed.append((row,[self.table.item(row,col).text() if self.table.item(row,col) else '' for col in range(5)]))
            self.table.removeRow(row);self.mark_dirty()
    def restore_item(self):
        if not self.removed:return
        row,values=self.removed.pop();self.table.insertRow(row)
        for col,text in enumerate(values):self.table.setItem(row,col,QTableWidgetItem(text))
        self.mark_dirty()
    def navigate(self,delta):self.issues.setCurrentIndex((self.issues.currentIndex()+delta)%self.issues.count());self.view.focus_quantity()
    def show_tools(self):
        if self.source_only:self.toggle_source()
        self.right_stack.setCurrentIndex(1);self.section.setEnabled(False)
    def hide_tools(self):self.right_stack.setCurrentIndex(0);self.section.setEnabled(True)
    def toggle_source(self):
        self.source_only=not self.source_only;self.right.setVisible(not self.source_only)
        self.focus_button.setText('입력 함께 보기' if self.source_only else '원본 크게')
    def mark_dirty(self,*_):self.dirty=True;self.status.setText('● 저장하지 않은 변경 있음')
    def save_memory(self):self.dirty=False;self.status.setText('시안에서만 확인함 · 업무 자료는 저장하지 않았습니다.')
    def reject(self):
        if self.dirty:
            box=QMessageBox(self);box.setWindowTitle('변경 내용 확인');box.setText('저장하지 않은 입력이 있습니다. 어떻게 할까요?')
            save=box.addButton('시안에서 확인',QMessageBox.ButtonRole.AcceptRole);discard=box.addButton('변경 버리기',QMessageBox.ButtonRole.DestructiveRole);cancel=box.addButton('계속 편집',QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is cancel:return
            if box.clickedButton() is save:self.save_memory()
            if box.clickedButton() not in (save,discard):return
        super().reject()
    def toggle_theme(self):self.apply_theme('light' if self.theme=='dark' else 'dark')
    def apply_theme(self,theme):
        self.theme=theme;self.theme_button.setText('라이트' if theme=='dark' else '다크')
        dark=theme=='dark';bg='#171B23' if dark else '#F5F7FB';surface='#222733' if dark else '#FFFFFF';edit='#303846' if dark else '#FFFFFF';fg='#F1F3F8' if dark else '#202735';muted='#B4BDCD' if dark else '#5D6878';border='#424D60' if dark else '#D7DFEB';active='#2A4165' if dark else '#DFEAFE'
        self.setStyleSheet(f'''QWidget{{font-family:"{FONT_FAMILY}";font-size:14px;color:{fg};}} QDialog{{background:{bg};}} QLabel#heading{{font-size:18px;font-weight:700;}} QLabel#muted{{color:{muted};font-size:12px;}} QLabel#warning{{color:{'#F4D76B' if dark else '#765500'};}} QPushButton,QComboBox{{background:{surface};border:1px solid {border};border-radius:5px;padding:5px 9px;}} QPushButton:hover{{background:{active};}} QPushButton#primary{{background:#699BF7;color:#102748;border:1px solid #699BF7;}} QLineEdit,QPlainTextEdit,QTableWidget{{background:{edit};border:1px solid {border};border-radius:4px;padding:5px;selection-background-color:{active};}} QScrollArea,QStackedWidget{{background:{bg};}} QScrollArea>QWidget>QWidget{{background:{bg};}} QTabWidget::pane{{border:1px solid {border};}} QTabBar::tab{{background:{surface};padding:6px 13px;}} QTabBar::tab:selected{{background:{active};}} QHeaderView::section{{background:{surface};padding:5px;border:0px;}} QSplitter::handle{{background:{border};width:4px;}} QGraphicsView{{background:{surface};border:1px solid {border};}}''')


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--theme',choices=('dark','light'),default='dark');args=p.parse_args()
    app=QApplication([]);install_fonts(app)
    window=Preview(args.theme);area=app.primaryScreen().availableGeometry();window.resize(min(1240,area.width()-24),min(820,area.height()-48));window.show()
    raise SystemExit(app.exec())
