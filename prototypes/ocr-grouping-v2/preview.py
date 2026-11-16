"""Independent PySide6 review prototype. Synthetic paper, memory state, no product imports."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys

AUDIT={'database_attempts':0,'network_attempts':0}
def audit(event,args):
    if event=='sqlite3.connect':
        AUDIT['database_attempts']+=1;raise PermissionError('UI prototype refuses database access')
    if event in {'socket.connect','socket.connect_ex','socket.getaddrinfo','socket.bind','socket.sendto'}:
        AUDIT['network_attempts']+=1;raise PermissionError('UI prototype is offline')
sys.addaudithook(audit)

from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import Qt,QRectF,Signal
from PySide6.QtGui import QBrush,QColor,QFont,QFontDatabase,QImage,QPen,QPixmap,QPainter
from PySide6.QtWidgets import (QApplication,QDialog,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLabel,QPushButton,QLineEdit,QPlainTextEdit,QCheckBox,QComboBox,QScrollArea,QSplitter,
    QTabWidget,QTableWidget,QTableWidgetItem,QHeaderView,QGraphicsScene,QGraphicsView,
    QGroupBox,QSizePolicy,QMessageBox,QFrame)
from model import Review,RAW_RANGE,RAW_ORDER,RAW_SPECIAL,RAW_HAND,positive_integer


def install_fonts(app):
    identifier=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf')
    families=QFontDatabase.applicationFontFamilies(identifier)
    font=QFont(families[0] if families else 'Malgun Gothic');font.setPixelSize(14);app.setFont(font)

def label(text='',kind=''):
    w=QLabel(text);w.setWordWrap(True);w.setTextFormat(Qt.TextFormat.PlainText)
    if kind:w.setObjectName(kind)
    return w

def button(text,callback):
    b=QPushButton(text);b.clicked.connect(callback);return b

def scroll(content):
    w=QScrollArea();w.setWidgetResizable(True);w.setFrameShape(QFrame.Shape.NoFrame)
    w.setWidget(content);w.setMinimumHeight(0);w.setMinimumWidth(0)
    w.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
    return w

def section(title,parent):
    box=QGroupBox(title);layout=QVBoxLayout(box);layout.setContentsMargins(10,16,10,10);layout.setSpacing(6)
    parent.addWidget(box);return layout


def paper(rows,destination):
    image=Image.new('RGB',(1200,1120),'white');draw=ImageDraw.Draw(image)
    regular=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',27)
    title=ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf',38)
    draw.text((360,45),'생산/출고요청서',font=title,fill='#20252c')
    draw.text((60,130),'작업주문일: '+RAW_ORDER+'    /    합성 재구성',font=regular,fill='#343943')
    x=[35,580,770,965,1165]
    for y in (205,270,375,480):draw.line((35,y,1165,y),fill='#59606a',width=2)
    for v in x:draw.line((v,205,v,480),fill='#59606a',width=2)
    for pos,text in zip((80,605,795,985),('품명 / 규격','수량(box)','파레트 종류','판수')):draw.text((pos,219),text,font=regular,fill='black')
    rects={}
    for i,row in enumerate(rows):
        y=285+i*105
        draw.text((75,y),row.original_name or row.name+' / '+row.specification,font=regular,fill='black')
        draw.text((620,y),str(row.boxes),font=regular,fill='black')
        draw.text((790,y),row.pallet_kind,font=regular,fill='black')
        draw.text((1010,y),str(row.pallets)+'판',font=regular,fill='black')
        rects[row.key]=QRectF(35,270+i*105,1130,105)
    lines=[(525,'출고일: '+RAW_RANGE+'   /   5톤 용차'),(625,'* '+destination),
           (715,'※ 합성 바코드 구분 확인'),(770,'* QA-파레트 전표처리'),
           (900,'+ '+RAW_HAND)]
    for y,text in lines:draw.text((60,y),text,font=regular,fill='black')
    draw.text((60,1040),'실제 원본 파일을 읽지 않은 UI 검토용 이미지입니다.',font=regular,fill='#626873')
    output=BytesIO();image.save(output,format='PNG')
    return output.getvalue(),rects


class SourceView(QGraphicsView):
    row_clicked=Signal(str)
    def __init__(self,rows,destination):
        super().__init__();self.setScene(QGraphicsScene(self));self.mode='width'
        self.source_bytes,self.rects=paper(rows,destination);self.source_sha=sha256(self.source_bytes).hexdigest()
        image=QImage.fromData(self.source_bytes,'PNG');self.scene().addPixmap(QPixmap.fromImage(image))
        self.scene().setSceneRect(0,0,image.width(),image.height());self.markers={}
        for key,rect in self.rects.items():self.markers[key]=self.scene().addRect(rect,QPen(QColor('#699bf7'),4),QBrush(QColor(105,155,247,32)))
        self.focus_marker=self.scene().addRect(QRectF(),QPen(QColor('#b78628'),5),QBrush(Qt.BrushStyle.NoBrush))
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag);self.setMinimumSize(100,100)
    def fit(self,mode=None):
        if mode:self.mode=mode
        if self.mode=='width':
            self.resetTransform();factor=max(.05,(self.viewport().width()-18)/self.sceneRect().width());self.scale(factor,factor)
        elif self.mode=='page':self.fitInView(self.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.mode in ('width','page'):self.fit()
    def mark(self,selected):
        for key,item in self.markers.items():item.setVisible(key in selected)
    def focus_part(self,kind):
        area=self.rects.get(kind,{'destination':QRectF(40,603,1120,64),'date':QRectF(40,505,1120,70),'hand':QRectF(40,880,1120,86),'special':QRectF(40,697,1120,115)}.get(kind,QRectF()))
        self.focus_marker.setRect(area);self.ensureVisible(area,10,15)
    def mousePressEvent(self,event):
        point=self.mapToScene(event.position().toPoint())
        for key,rect in self.rects.items():
            if rect.contains(point):self.row_clicked.emit(key);event.accept();return
        super().mousePressEvent(event)


class Preview(QDialog):
    def __init__(self,theme='dark',destination='QA-하차처-가상지점',model=None):
        super().__init__();self.model=model or Review(destination);self.theme=theme;self.source_only=False
        self.setWindowTitle('업무돌이 · 다품목 배차 검수 시안 · 저장 없음');self.setMinimumSize(640,400)
        root=QVBoxLayout(self);root.setContentsMargins(10,8,10,8);root.setSpacing(6)
        top=QHBoxLayout();title=label('품목을 묶어 배차 검수','heading');top.addWidget(title,1)
        self.focus_button=button('원문 크게',self.toggle_source);top.addWidget(self.focus_button)
        self.theme_button=button('라이트',self.toggle_theme);top.addWidget(self.theme_button);root.addLayout(top)
        self.global_note=label('합성 재구성 · 원문 기재 / 요청용 검수 / 실제 출고를 분리합니다.','muted');root.addWidget(self.global_note)
        self.splitter=QSplitter(Qt.Orientation.Horizontal);self.splitter.setChildrenCollapsible(False)
        left=QWidget();left.setMinimumWidth(230);ll=QVBoxLayout(left);ll.setContentsMargins(0,0,0,0);ll.setSpacing(5)
        self.source_toolbar=QWidget();tools=QHBoxLayout(self.source_toolbar);tools.setContentsMargins(0,0,0,0);self.source_tool_layout=tools
        tools.addWidget(label('원문 · 표 행을 눌러 선택', 'muted'),1)
        self.fit_mode=QComboBox();self.fit_mode.addItems(['너비 맞춤','페이지 맞춤']);self.fit_mode.currentIndexChanged.connect(lambda i:self.view.fit('width' if i==0 else 'page'));tools.addWidget(self.fit_mode);ll.addWidget(self.source_toolbar)
        self.source_tabs=QTabWidget();self.source_tabs.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        self.view=SourceView(self.model.rows,destination);self.view.row_clicked.connect(self.toggle_row);self.source_tabs.addTab(self.view,'원문 재구성')
        self.original=QPlainTextEdit();self.original.setReadOnly(True)
        self.original.setPlainText('작업주문일: '+RAW_ORDER+'\n출고일: '+RAW_RANGE+'\n차량: 5톤 용차\n장소: '+destination+'\n\n'+RAW_SPECIAL+'\n\n수기 후보: '+RAW_HAND)
        self.source_tabs.addTab(self.original,'원문·후보 대조');ll.addWidget(self.source_tabs,1)
        self.row_boxes={};choices=QHBoxLayout()
        for i,row in enumerate(self.model.rows):
            box=QCheckBox(f'표 {i+1}행');box.setChecked(True);box.toggled.connect(lambda value,key=row.key:self.choose_row(key,value));self.row_boxes[row.key]=box;choices.addWidget(box)
        choices.addStretch();ll.addLayout(choices);self.selection_notice=label('','muted');ll.addWidget(self.selection_notice)
        source_tools=label('기존 원문 도구 유지 · 시안 미연결','muted')
        self.source_tools_note=source_tools
        source_tools.setToolTip('원문 선택·복사·재인식·승인 사전은 기존 기능을 연결할 위치를 유지하며 이 시안에서는 실행하지 않습니다.')
        ll.addWidget(source_tools)
        self.left=left;self.splitter.addWidget(left)
        self.right=QTabWidget();self.right.setMinimumWidth(310);self.right.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        self.build_group();self.build_review();self.build_request();self.splitter.addWidget(self.right)
        self.splitter.setStretchFactor(0,52);self.splitter.setStretchFactor(1,48);root.addWidget(self.splitter,1)
        self.status=label('','status');root.addWidget(self.status)
        footer=QHBoxLayout();self.group_button=button('묶음 확인',self.confirm_group);footer.addWidget(self.group_button)
        self.pallet_button=button('파레트 승인',self.approve_pallets);self.pallet_button.setObjectName('primary');footer.addWidget(self.pallet_button)
        self.request_button=button('요청문 보기',self.show_request);footer.addWidget(self.request_button);footer.addStretch()
        self.findings_button=button('확인 사항',self.show_findings);footer.addWidget(self.findings_button)
        self.close_button=button('닫기',self.reject);footer.addWidget(self.close_button);root.addLayout(footer)
        self.resize(1320,900);self.apply_theme();self.refresh()

    def build_group(self):
        content=QWidget();body=QVBoxLayout(content);body.setContentsMargins(4,4,4,4);body.setSpacing(6)
        group=section('현재 묶음 / 공통 조건',body);self.group_summary=label();group.addWidget(self.group_summary)
        self.conflict=label('','warning');group.addWidget(self.conflict)
        self.items=QTableWidget(0,5);self.items.setHorizontalHeaderLabels(['품명·규격','박스','판수','출처','위치'])
        self.items.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);self.items.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.items.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for col,width in ((1,55),(2,55),(3,65),(4,48)):self.items.setColumnWidth(col,width)
        self.items.verticalHeader().hide();self.items.setMinimumHeight(105);self.items.setMaximumHeight(155)
        self.items.cellClicked.connect(self.focus_item);group.addWidget(self.items)
        self.box_summary=label('','quantity');group.addWidget(self.box_summary)
        dest=section('공통 하차지 후보',body);destline=QHBoxLayout();self.destination=QLineEdit(self.model.destination_input)
        self.destination.setPlaceholderText('사용자가 확인한 하차지 문구');self.destination.textEdited.connect(self.edit_destination)
        destline.addWidget(self.destination,1);self.link_button=button('연결',self.link_destination);destline.addWidget(self.link_button)
        self.dest_source=button('원문 위치',lambda:self.focus_source('destination'));destline.addWidget(self.dest_source);dest.addLayout(destline)
        self.destination_state=label();dest.addWidget(self.destination_state)
        pallet=section('QA-파레트 · 세 수량을 따로 확인',body)
        self.source_pallet=label();pallet.addWidget(self.source_pallet)
        line=QHBoxLayout();line.addWidget(label('요청용 검수 입력'));self.pallet_input=QLineEdit(self.model.pallet_input);self.pallet_input.setMaximumWidth(95)
        self.pallet_input.textEdited.connect(self.edit_pallets);line.addWidget(self.pallet_input);line.addWidget(label('판'));line.addStretch();pallet.addLayout(line)
        self.approved_pallet=label();pallet.addWidget(self.approved_pallet);self.actual_pallet=label();pallet.addWidget(self.actual_pallet)
        self.pallet_difference=label('','warning');pallet.addWidget(self.pallet_difference)
        pallet.addWidget(label('하단 ‘파레트 승인’은 요청문 사용 승인입니다. 실제 출고·증빙·전표 마감을 완료하지 않습니다.','muted'))
        self.hand_summary=label('','warning');body.addWidget(self.hand_summary)
        body.addWidget(button('날짜 범위·수기 추가 검수 →',lambda:self.right.setCurrentIndex(1)))
        note=section('원문 특이사항',body);note.addWidget(label(RAW_SPECIAL));note.addWidget(label('전표 발행·전달·회수 중 어느 행동인지는 추가 근거 없이 확정하지 않습니다.','muted'))
        body.addStretch();self.group_scroll=scroll(content);self.right.addTab(self.group_scroll,'묶음·수량')

    def build_review(self):
        content=QWidget();body=QVBoxLayout(content);body.setContentsMargins(4,4,4,4);body.setSpacing(6)
        schedule=section('날짜 범위 · 사용자가 확인한 일정만 반영',body)
        schedule.addWidget(label('작업주문일: '+RAW_ORDER+' / 출고일 원문: '+RAW_RANGE,'warning'))
        schedule.addWidget(label('범위의 의미와 연도는 확인 필요입니다. 17일 상차·18일 하차로 자동 지정하지 않습니다.','muted'))
        grid=QGridLayout();self.schedule_inputs={}
        for row,(prefix,caption) in enumerate((('loading','상차'),('unloading','하차'))):
            grid.addWidget(label(caption),row,0)
            for col,(part,placeholder) in enumerate((('date','날짜 미정 · YYYY-MM-DD'),('time','시각 미정 · HH:mm')),1):
                key=prefix+'_'+part;field=QLineEdit();field.setPlaceholderText(placeholder);field.textEdited.connect(lambda value,k=key:self.edit_schedule(k,value));self.schedule_inputs[key]=field;grid.addWidget(field,row,col)
        schedule.addLayout(grid);dates=QHBoxLayout();self.schedule_button=button('입력 일정 확인',self.approve_schedule);dates.addWidget(self.schedule_button)
        dates.addWidget(button('범위 원문 위치',lambda:self.focus_source('date')));dates.addStretch();schedule.addLayout(dates)
        self.schedule_state=label();schedule.addWidget(self.schedule_state)
        hand=section('수기 추가 · 원문 표와 출처 분리',body);hand.addWidget(label('판독 후보: '+RAW_HAND,'warning'))
        form=QGridLayout();self.hand_fields={}
        for row,(key,caption,value) in enumerate((('name','확인 품목명',self.model.hand_name),('boxes','확인 박스 수',self.model.hand_boxes),('note','부가 문구 검수 메모',self.model.hand_note))):
            field=QLineEdit(value);field.textEdited.connect(self.edit_hand);self.hand_fields[key]=field;form.addWidget(label(caption),row,0);form.addWidget(field,row,1)
        hand.addLayout(form);self.hand_check=QCheckBox('원문을 확인했고 같은 배차에 포함합니다');self.hand_check.toggled.connect(self.check_hand);hand.addWidget(self.hand_check)
        actions=QHBoxLayout();self.hand_apply=button('추가 확정',self.apply_hand);actions.addWidget(self.hand_apply)
        self.hand_remove=button('추가 취소',self.remove_hand);actions.addWidget(self.hand_remove)
        self.hand_cancel_edit=button('수정 취소',self.cancel_hand_edit);actions.addWidget(self.hand_cancel_edit);actions.addStretch();hand.addLayout(actions)
        self.hand_state=label();hand.addWidget(self.hand_state)
        hand.addWidget(button('수기 원문 위치',lambda:self.focus_source('hand')))
        hand.addWidget(label('입력만 바꾸면 합계는 바뀌지 않습니다. 직접 확정한 수기 품목만 합계와 요청문에 반영합니다.','muted'))
        body.addStretch();self.review_scroll=scroll(content);self.right.addTab(self.review_scroll,'일정·수기')

    def build_request(self):
        content=QWidget();body=QVBoxLayout(content);body.setContentsMargins(6,6,6,6);body.setSpacing(7)
        body.addWidget(label('요청문 검수 예시 · 실제 복사·전송·배차 접수 미연결','warning'))
        body.addWidget(label('요청서 수량과 승인된 요청 수량을 구분합니다. 상세 주소·연락처·상차시각 등은 기존 제이엘 검수 규칙을 따릅니다.','muted'))
        self.request_text=QPlainTextEdit();self.request_text.setReadOnly(True);self.request_text.setMinimumSize(0,100);body.addWidget(self.request_text,1)
        body.addWidget(label('기존 생성 초안 / 수기 수정본은 별도 보존합니다. 이 예시는 기존 수기 본문이나 완료 이력을 변경하지 않습니다.','muted'))
        self.copy_button=QPushButton('복사 · 기존 제이엘 검수 연결 후');self.copy_button.setEnabled(False);body.addWidget(self.copy_button)
        body.addWidget(label('비활성 사유: 제품 미연결 시안입니다. 실제 복사 가능 여부는 기존 필수 조건 검사를 거쳐야 합니다.','muted'))
        self.request_scroll=scroll(content);self.right.addTab(self.request_scroll,'요청문')

    def action(self,method):
        try:method()
        except ValueError as exc:self.status.setText(str(exc));return
        self.refresh()
    def choose_row(self,key,value):self.model.select(key,value);self.refresh()
    def toggle_row(self,key):self.row_boxes[key].setChecked(not self.row_boxes[key].isChecked())
    def confirm_group(self):self.action(self.model.confirm_group)
    def approve_pallets(self):self.action(self.model.approve_pallets)
    def edit_pallets(self,value):self.model.edit_pallets(value);self.refresh()
    def edit_destination(self,value):self.model.edit_destination(value);self.refresh()
    def link_destination(self):self.action(self.model.link_destination)
    def edit_schedule(self,key,value):self.model.schedule_input[key]=value;self.model.dirty=True;self.refresh()
    def approve_schedule(self):self.action(self.model.approve_schedule)
    def edit_hand(self,*args):
        self.model.edit_hand(*(self.hand_fields[k].text() for k in ('name','boxes','note')));self.refresh()
    def check_hand(self,value):self.model.hand_checked=value;self.model.dirty=True;self.refresh()
    def apply_hand(self):self.action(self.model.apply_hand)
    def remove_hand(self):self.model.remove_hand();self.refresh()
    def cancel_hand_edit(self):
        self.model.cancel_hand_edit()
        for key,value in (('name',self.model.hand_name),('boxes',self.model.hand_boxes),('note',self.model.hand_note)):self.hand_fields[key].setText(value)
        self.refresh()
    def focus_source(self,key):
        self.source_tabs.setCurrentIndex(0);self.view.focus_part(key)
    def focus_item(self,row,column):
        selected=self.model.chosen
        self.focus_source(selected[row].key if row<len(selected) else 'hand')
    def show_request(self):self.right.setCurrentIndex(2);self.refresh()
    def show_findings(self):
        dialog=QDialog(self);dialog.setWindowTitle('현재 묶음 · 확인 필요 항목');dialog.resize(570,380)
        layout=QVBoxLayout(dialog);view=QPlainTextEdit();view.setReadOnly(True);view.setPlainText('\n'.join('• '+v for v in self.model.warnings()))
        layout.addWidget(view);layout.addWidget(button('닫기',dialog.accept));dialog.exec()
    def toggle_source(self):
        self.source_only=not self.source_only;self.right.setVisible(not self.source_only)
        self.focus_button.setText('입력 함께 보기' if self.source_only else '원문 크게')
    def toggle_theme(self):self.theme='light' if self.theme=='dark' else 'dark';self.apply_theme()

    def refresh(self):
        m=self.model;conflicts=m.conflicts();remaining=len(m.rows)-len(m.chosen)
        self.view.mark(m.selected)
        self.selection_notice.setText(f'선택 {len(m.chosen)}행 · 남은 후보 {remaining}행 · 원문 보존')
        vehicle=' / '.join(dict.fromkeys(r.vehicle for r in m.chosen)) or '미확인'
        dates=' / '.join(dict.fromkeys(r.date_range for r in m.chosen)) or '미확인'
        self.group_summary.setText('배차 1건 '+('묶음 확인됨' if m.group_confirmed else '제안 · 확인 전')+' / 차량: '+vehicle+'\n출고일 범위: '+dates+' · 일정 의미 확인 필요')
        self.conflict.setText('\n'.join(conflicts));self.conflict.setVisible(bool(conflicts))
        self.group_button.setEnabled(bool(m.chosen) and not conflicts);self.group_button.setToolTip('\n'.join(conflicts) or '선택 품목을 한 배차로 검수합니다. 접수·기사 배정은 하지 않습니다.')
        self.group_button.setText('묶음 해제' if m.group_confirmed else '묶음 확인')
        values=[(r.name+' / '+r.specification,str(r.boxes),str(r.pallets),'원문 표',f'{m.rows.index(r)+1}행') for r in m.chosen]
        if m.hand:values.append((m.hand.name,str(m.hand.boxes),'미기재','수기 확인','하단'))
        self.items.blockSignals(True);self.items.setRowCount(len(values))
        for row,parts in enumerate(values):
            for col,value in enumerate(parts):item=QTableWidgetItem(value);item.setToolTip(value);self.items.setItem(row,col,item)
            self.items.setRowHeight(row,34)
        self.items.blockSignals(False)
        self.items.setFixedHeight(self.items.horizontalHeader().height()+34*len(values)+4)
        self.box_summary.setText(f'원문 표 {m.printed_boxes}박스 + 수기 확인 {m.hand.boxes if m.hand else 0}박스 = 총 {m.total_boxes}박스')
        self.destination_state.setText(('이 묶음에 연결: '+m.linked_destination if m.linked_destination else '후보 · 사용자 연결 전')+' / 상세 주소 확인 필요')
        self.link_button.setEnabled(bool(m.chosen) and bool(m.destination_input.strip()))
        formula=' + '.join(str(r.pallets) for r in m.chosen) or '0'
        self.source_pallet.setText(f'① 요청서 기재: QA-파레트 {formula} = {m.printed_pallets}판 [명시됨]')
        self.approved_pallet.setText('② 사용자 검수: '+(f'{m.approved_pallets}판 · 요청문 사용 승인' if m.approved_pallets is not None else '승인 전 · 요청서 수량은 명시되어 있습니다.'))
        self.actual_pallet.setText('③ 실제 출고: '+(str(m.actual.quantity)+'판 / '+m.actual.evidence if m.actual else '미확인 · 기존 증빙/사용자 확인에서 확정'))
        differences=[]
        entered=positive_integer(m.pallet_input)
        if entered is not None and entered!=m.printed_pallets and m.approved_pallets!=entered:differences.append(f'입력 {entered}판 / 기재 {m.printed_pallets}판 · 입력한 차이 확인 후 승인')
        if m.approved_pallets is not None and m.approved_pallets!=m.printed_pallets:differences.append(f'기재 {m.printed_pallets}판 ↔ 검수 {m.approved_pallets}판: 차이 {m.approved_pallets-m.printed_pallets:+}판')
        if m.actual and m.actual.quantity!=m.printed_pallets:differences.append(f'기재 {m.printed_pallets}판 ↔ 실제 {m.actual.quantity}판: 차이 {m.actual.quantity-m.printed_pallets:+}판 확인 필요')
        if m.actual and m.approved_pallets is not None and m.actual.quantity!=m.approved_pallets:differences.append(f'검수 {m.approved_pallets}판 ↔ 실제 {m.actual.quantity}판: 차이 {m.actual.quantity-m.approved_pallets:+}판')
        if m.approved_pallets is not None and positive_integer(m.pallet_input)!=m.approved_pallets:differences.append('검수 입력 변경 중 · 승인한 값은 아직 바꾸지 않았습니다.')
        self.pallet_difference.setText('\n'.join(differences));self.pallet_difference.setVisible(bool(differences))
        valid=bool(m.chosen) and not conflicts and positive_integer(m.pallet_input) is not None
        self.pallet_button.setEnabled(valid);self.pallet_button.setText('승인 해제' if valid and m.approved_pallets==positive_integer(m.pallet_input) else (f'{m.pallet_input}판 승인' if valid else '파레트 승인'))
        if not valid:self.pallet_difference.setText('승인 조건: 선택 행의 조건과 양의 정수 요청 수량을 확인하세요.');self.pallet_difference.show()
        self.pallet_button.setToolTip('요청용 수량 확인/해제 · 실제 출고나 전표 마감과 별개')
        self.hand_summary.setText(f'수기 확인: {m.hand.name} {m.hand.boxes}박스 포함 · 출처 별도 보존' if m.hand else '수기 후보 합성 추가컵 5박스: 확인 전 · 합계 제외')
        self.hand_check.blockSignals(True);self.hand_check.setChecked(m.hand_checked);self.hand_check.blockSignals(False)
        reason=m.hand_reason();self.hand_apply.setEnabled(not reason);self.hand_apply.setToolTip(reason or '판독과 동일 배차 포함 여부를 확인한 값만 적용합니다.')
        self.hand_apply.setText('수정 확정' if m.hand else '추가 확정');self.hand_remove.setEnabled(m.hand is not None);self.hand_cancel_edit.setEnabled(m.hand is not None)
        self.hand_state.setText(reason or ('확정값을 수정할 수 있습니다. 원문 후보는 그대로 보존합니다.' if m.hand else '확인한 품목을 같은 배차에 추가할 수 있습니다.'))
        valid_schedule=not m.schedule_reason();self.schedule_button.setEnabled(valid_schedule or m.approved_schedule is not None)
        self.schedule_button.setText('일정 확인 해제' if m.approved_schedule==m.schedule_input else '입력 일정 확인')
        confirmed=[]
        if m.approved_schedule:
            for prefix,caption in (('loading','상차'),('unloading','하차')):
                day=m.approved_schedule[prefix+'_date'];clock=m.approved_schedule[prefix+'_time']
                if day:confirmed.append(caption+' '+day+(' '+clock if clock else ' · 시각 미정'))
        self.schedule_state.setText('확인한 일정: '+' / '.join(confirmed) if confirmed else m.schedule_reason())
        self.request_text.setPlainText(m.request_example())
        warnings=m.warnings();self.status.setText(f'총 {m.total_boxes}박스 · 요청서 {m.printed_pallets}판 / 검수 '+(str(m.approved_pallets)+'판' if m.approved_pallets is not None else '승인 전')+' / 실제 '+(str(m.actual.quantity)+'판' if m.actual else '미확인')+'\n배차 미접수 · 전표 미마감 · 확인 필요: '+' / '.join(warnings[:3])+(' 외 '+str(len(warnings)-3)+'건' if len(warnings)>3 else ''))
        self.status.setToolTip('\n'.join(warnings))

    def apply_theme(self):
        dark=self.theme=='dark'
        bg,panel,field,text,muted,border,blue,warning=('#171b23','#222733','#303846','#f1f3f8','#b9c4d3','#465266','#699bf7','#ffe59b') if dark else ('#f3f5f8','#ffffff','#ffffff','#202733','#536174','#c4ccd8','#2865c9','#795611')
        self.setStyleSheet(f'''QDialog,QWidget{{background:{bg};color:{text};font-size:14px;}}
          QLabel{{background:transparent;}} QLabel#heading{{font-size:21px;font-weight:600;}} QLabel#muted{{color:{muted};font-size:12px;}}
          QLabel#warning{{color:{warning};}} QLabel#quantity{{font-size:16px;font-weight:600;}} QLabel#status{{background:{panel};padding:6px;border:1px solid {border};border-radius:4px;font-size:12px;}}
          QGroupBox{{background:{panel};border:1px solid {border};border-radius:5px;margin-top:12px;padding-top:5px;}} QGroupBox::title{{subcontrol-origin:margin;left:10px;padding:0 5px;}}
          QLineEdit,QPlainTextEdit,QComboBox{{background:{field};color:{text};border:1px solid {border};border-radius:4px;padding:5px;selection-background-color:{blue};}}
          QPushButton{{background:{field};color:{text};border:1px solid {border};border-radius:4px;padding:6px 9px;}}
          QPushButton:disabled{{color:{muted};border-color:{border};}} QPushButton:hover{{border-color:{blue};}} QPushButton#primary{{background:{blue};color:{'#101c30' if dark else '#ffffff'};}}
          QTabWidget::pane{{border:1px solid {border};}} QTabBar::tab{{background:{panel};padding:7px 10px;}} QTabBar::tab:selected{{border-bottom:2px solid {blue};}}
          QTableWidget{{background:{panel};gridline-color:{border};alternate-background-color:{field};selection-background-color:{blue};}} QHeaderView::section{{background:{field};color:{text};padding:5px;border:0;}}
          QCheckBox{{background:transparent;spacing:6px;}} QCheckBox::indicator{{width:17px;height:17px;}}
          QScrollArea{{border:0;}} QSplitter::handle{{background:{border};}}''')
        self.theme_button.setText('라이트' if dark else '다크')

    def reject(self):
        if self.model.dirty:
            box=QMessageBox(self);box.setWindowTitle('검수 입력 유지');box.setText('저장되지 않은 시안 입력이 있습니다. 계속 검토할까요?')
            keep=box.addButton('계속 검토',QMessageBox.ButtonRole.RejectRole);box.addButton('시안 닫기',QMessageBox.ButtonRole.DestructiveRole);box.setDefaultButton(keep);box.exec()
            if box.clickedButton()==keep:return
        super().reject()
    def closeEvent(self,event):self.reject();event.ignore() if self.isVisible() else event.accept()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--theme',choices=('dark','light'),default='dark');args=parser.parse_args()
    app=QApplication([]);install_fonts(app);w=Preview(args.theme);w.show();raise SystemExit(app.exec())
if __name__=='__main__':main()
