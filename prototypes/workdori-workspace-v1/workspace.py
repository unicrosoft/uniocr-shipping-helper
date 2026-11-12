"""Standalone PySide6 design prototype. No product imports, DB, settings or OCR.

Only explicitly requested --capture outputs are written. All sample edits are RAM-only.
"""
import argparse
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPalette, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton, QComboBox,
    QTabBar, QStackedWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea,
    QSplitter, QListWidget, QListWidgetItem, QAbstractItemView, QPlainTextEdit,
    QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView, QSizePolicy,
    QGraphicsView, QGraphicsScene, QSlider, QToolButton, QStyledItemDelegate, QStyle,
)

THEMES = {
    'dark': dict(bg='#171B23', bar='#222733', surface='#303846', text='#F1F3F8',
                 muted='#A9B3C5', line='#3D4759', accent='#699BF7', ink='#101D36',
                 hover='#353F52', yellow='#4A4128', yellow_text='#FFE7A3',
                 done='#343840', done_text='#BDC3CD', red='#FFB3B5'),
    'light': dict(bg='#F3F5F9', bar='#E8ECF3', surface='#FFFFFF', text='#202735',
                  muted='#5C687C', line='#D6DDE8', accent='#699BF7', ink='#10244B',
                  hover='#EAF0FB', yellow='#FFF3C4', yellow_text='#674D0B',
                  done='#E7E9EE', done_text='#5E6674', red='#A93240'),
}
SAMPLES = [
    dict(name='★ 가온유통', arrival='11/12 · 15:00 도착 요청', reason='긴급 · 배차 접수 확인', kind='urgent'),
    dict(name='한빛패키지', arrival='11/12 · 11:00 도착 요청', reason='증빙 확인 필요 · 인수증 미첨부', kind='warning'),
    dict(name='다온엠알오', arrival='11/12 · 13:00~14:00 방문', reason='방문출고 · 물품 및 수량 확인', kind='visit'),
    dict(name='새봄산업', arrival='11/13 · 오전 중 도착 요청', reason='오늘 배차 필요 · 상차지 확인', kind='regular'),
    dict(name='온유리테일', arrival='11/12 · 09:00 도착', reason='필요 업무 전체 완료', kind='done'),
]


def text(value, role='', wrap=False):
    w = QLabel(value)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(wrap)
    w.setObjectName(role)
    w.setMinimumWidth(0)
    return w


def button(caption, callback=None, role=''):
    w = QPushButton(caption)
    w.setObjectName(role)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    if callback:
        w.clicked.connect(callback)
    return w


def placeholder(caption):
    w = button(caption)
    w.setEnabled(False)
    w.setToolTip('UI 배치 확인용입니다. 실제 업무 기능은 연결하지 않았습니다.')
    return w


def scroll(widget):
    area = QScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(widget)
    return area


def emblem(kind, color='#699BF7', size=24):
    pix = QPixmap(size * 2, size * 2)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 24, size / 24)
    p.setPen(QPen(QColor(color), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if kind == 'shipping':
        p.drawRoundedRect(QRectF(3, 6, 12, 12), 1, 1)
        p.drawLine(15, 11, 20, 11); p.drawLine(20, 11, 22, 15); p.drawLine(22, 15, 22, 18); p.drawLine(15, 18, 22, 18)
        p.drawEllipse(QRectF(6, 17, 4, 4)); p.drawEllipse(QRectF(17, 17, 4, 4))
    elif kind == 'ocr':
        for x, y, dx, dy in ((3, 3, 5, 5), (21, 3, -5, 5), (3, 21, 5, -5), (21, 21, -5, -5)):
            p.drawLine(x, y, x+dx, y); p.drawLine(x, y, x, y+dy)
        p.drawLine(7, 8, 17, 8); p.drawLine(12, 8, 12, 17); p.drawLine(8, 17, 16, 17)
    else:
        p.drawLine(3, 11, 12, 3); p.drawLine(12, 3, 21, 11)
        p.drawRoundedRect(QRectF(6, 10, 12, 11), 1, 1)
        p.drawRect(QRectF(10, 15, 4, 6))
    p.end()
    return QIcon(pix)


class ModuleTabs(QTabBar):
    def tabSizeHint(self, index):
        return QSize((82, 142, 114)[index], 44)


class Home(QWidget):
    open_module = Signal(int)

    def __init__(self):
        super().__init__()
        content = QWidget(); layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 32, 32, 24); layout.setSpacing(16)
        layout.addWidget(text('업무를 이어갈 공간', 'eyebrow'))
        layout.addWidget(text('필요한 도구를 한 창에서.', 'hero'))
        layout.addWidget(text('탭을 바꿔도 열어 둔 문서와 입력은 그대로 남습니다.', 'muted', True))
        self.cards = QWidget(); self.grid = QGridLayout(self.cards)
        self.grid.setContentsMargins(0, 14, 0, 14); self.grid.setSpacing(16)
        self.modules = []
        for index, title, icon, summary, note in (
            (1, '출고도우미', 'shipping', '일력 · 출고 정보 · 증빙 검수', '선택한 출고와 메모를 유지합니다.'),
            (2, 'UniOCR', 'ocr', 'PDF · 이미지 · 인식 결과 확인', '문서 페이지와 선택 내용을 유지합니다.'),
        ):
            card = QFrame(); card.setObjectName('homeCard'); cl = QVBoxLayout(card)
            cl.setContentsMargins(24, 24, 24, 22); cl.setSpacing(13)
            mark = QLabel(); mark.setPixmap(emblem(icon, size=30).pixmap(30, 30)); cl.addWidget(mark)
            cl.addWidget(text(title, 'heading')); cl.addWidget(text(summary, 'muted', True))
            cl.addWidget(text(note, 'muted', True)); cl.addSpacing(10)
            open_button = button('작업 공간 열기  →', lambda checked=False, i=index: self.open_module.emit(i), 'primary')
            cl.addWidget(open_button, 0, Qt.AlignmentFlag.AlignLeft)
            self.modules.append(card)
        layout.addWidget(self.cards)
        line = QFrame(); line.setObjectName('homeNote'); nl = QVBoxLayout(line); nl.setContentsMargins(18, 14, 18, 14)
        nl.addWidget(text('하나의 모듈, 하나의 탭', 'section'))
        nl.addWidget(text('다시 열기를 눌러도 기존 탭으로 이동합니다. 탭을 닫는 버튼은 두지 않습니다.', 'muted', True))
        layout.addWidget(line)
        layout.addStretch()
        layout.addWidget(text('1차 디자인 시제품 · 실제 모듈과 업무 자료는 연결하지 않았습니다.', 'muted', True))
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(scroll(content))
        self.columns = 0

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cols = 2 if self.width() >= 850 else 1
        if cols != self.columns:
            self.columns = cols
            for i, card in enumerate(self.modules):
                self.grid.removeWidget(card); self.grid.addWidget(card, i//cols, i%cols)
            self.grid.setColumnStretch(0, 1); self.grid.setColumnStretch(1, int(cols == 2))


class ShipmentRow(QWidget):
    def __init__(self, sample):
        super().__init__(); self.sample = sample
        layout = QVBoxLayout(self); layout.setContentsMargins(12, 9, 10, 9); layout.setSpacing(4)
        self.name = text(sample['name'], 'rowName'); self.name.setToolTip(sample['name'])
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.name)
        self.when = text(sample['arrival'], 'rowSecondary')
        self.when.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred); self.when.setToolTip(sample['arrival'])
        layout.addWidget(self.when)
        self.reason = text(sample['reason'], 'rowReason')
        self.reason.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred); self.reason.setToolTip(sample['reason'])
        layout.addWidget(self.reason)


class StateDelegate(QStyledItemDelegate):
    """Paint synthetic status colors even when the row is selected."""
    theme = 'dark'

    def paint(self, painter, option, index):
        t = THEMES[self.theme]; kind = index.data(Qt.ItemDataRole.UserRole)
        bg = t['yellow'] if kind == 'warning' else t['done'] if kind == 'done' else t['bg']
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save(); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(bg)); painter.setPen(QPen(QColor(t['accent'] if selected else t['line']), 2 if selected else 1))
        painter.drawRoundedRect(QRectF(option.rect).adjusted(2, 2, -2, -2), 6, 6); painter.restore()


class Shipping(QWidget):
    def __init__(self):
        super().__init__(); self.setObjectName('modulePage')
        outer = QVBoxLayout(self); outer.setContentsMargins(20, 16, 20, 12); outer.setSpacing(10)
        head = QHBoxLayout(); head.addWidget(text('출고도우미', 'heading')); head.addStretch()
        head.addWidget(placeholder('통합 조회')); head.addWidget(placeholder('+ 출고 등록')); outer.addLayout(head)
        day = QHBoxLayout()
        day.addWidget(placeholder('‹')); day.addWidget(text('2026. 11. 12 (목)', 'section')); day.addWidget(placeholder('›'))
        day.addWidget(placeholder('오늘')); day.addStretch(); outer.addLayout(day)
        self.dashboard = QWidget(); self.grid = QGridLayout(self.dashboard); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(6)
        self.card_widgets = []
        for caption, count in (('배차 준비', 2), ('배송 확인', 1), ('증빙 미해결', 1), ('일정 확인', 1), ('전표 마감', 1), ('전체 출고', 5)):
            card = QFrame(); card.setObjectName('stat'); cl = QVBoxLayout(card); cl.setContentsMargins(12, 7, 10, 7); cl.setSpacing(2)
            cl.addWidget(text(caption, 'muted')); cl.addWidget(text(f'{count}건', 'statValue')); self.card_widgets.append(card)
        outer.addWidget(self.dashboard); self.columns = 0
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 6, 0); ll.setSpacing(8)
        lh = QHBoxLayout(); lh.addWidget(text('출고 목록', 'section')); lh.addStretch(); lh.addWidget(text('5건', 'muted')); ll.addLayout(lh)
        self.list = QListWidget(); self.list.setObjectName('shipments'); self.list.setSpacing(4)
        self.row_delegate = StateDelegate(self.list); self.list.setItemDelegate(self.row_delegate)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows = []
        for sample in SAMPLES:
            item = QListWidgetItem(); item.setSizeHint(QSize(160, 85)); item.setToolTip(sample['name']+'\n'+sample['reason'])
            self.list.addItem(item); row = ShipmentRow(sample); self.rows.append(row); self.list.setItemWidget(item, row)
        ll.addWidget(self.list, 1); left.setMinimumWidth(180); self.splitter.addWidget(left)
        self.detail_content = QWidget(); dl = QVBoxLayout(self.detail_content); dl.setContentsMargins(12, 0, 12, 12); dl.setSpacing(10)
        self.customer = text('', 'customer', True); dl.addWidget(self.customer)
        self.detail_hint = text('', 'muted', True); dl.addWidget(self.detail_hint)
        self.warning = text('증빙 확인 필요 · 인수증 미첨부', 'proofWarning', True); dl.addWidget(self.warning)
        details = QWidget(); fields = QGridLayout(details); fields.setContentsMargins(0, 4, 0, 4); fields.setHorizontalSpacing(16); fields.setVerticalSpacing(8)
        for i, (caption, value) in enumerate((('상차 예정', '11/12 · 09:00'), ('하차 예정', '11/12 · 11:00'), ('상차지', '충북 음성 · 가상 상차장'), ('하차지', '경기 가상시 · 합성 창고'), ('운송', '용차 · 1톤 카고'), ('도착 요청', '11:00까지'))):
            cell = QWidget(); cell_l = QVBoxLayout(cell); cell_l.setContentsMargins(0, 0, 0, 0); cell_l.setSpacing(3)
            cell_l.addWidget(text(caption, 'muted')); cell_l.addWidget(text(value, '', True)); fields.addWidget(cell, i//2, i%2)
        fields.setColumnStretch(0, 1); fields.setColumnStretch(1, 1); dl.addWidget(details)
        dl.addWidget(text('품목 및 수량', 'section'))
        self.items = QTableWidget(2, 4); self.items.setHorizontalHeaderLabels(['품목', '규격', '수량', '단위'])
        self.items.verticalHeader().hide(); self.items.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.items.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.items.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        for i, values in enumerate((('합성 종이컵', '6.5온스', '40', '박스'), ('합성 뚜껑', '92mm', '8', '박스'))):
            for j, value in enumerate(values): self.items.setItem(i, j, QTableWidgetItem(value))
        self.items.setFixedHeight(94); dl.addWidget(self.items)
        dl.addWidget(text('특이사항', 'section'))
        dl.addWidget(text('하차 전 연락 부탁드립니다. 파레트 적재 상태를 확인하고 인수증을 받아 주세요.', 'special', True))
        dl.addWidget(text('업무 체크리스트', 'section')); self.checks = []
        for i, caption in enumerate(('출고요청서 공유', '물품 및 수량 확인', '배차 접수', '영수증 처리', '전표 마감')):
            check = QCheckBox(caption); check.setChecked(i < 3); check.setMinimumHeight(28); dl.addWidget(check); self.checks.append(check)
        more = QToolButton(); more.setText('메모 · 변경 이력 · 원본 요청서'); more.setCheckable(True); more.setArrowType(Qt.ArrowType.RightArrow)
        more.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon); dl.addWidget(more)
        self.memo = QPlainTextEdit(); self.memo.setPlaceholderText('합성 메모를 입력해 탭 전환 후 유지되는지 확인하세요.'); self.memo.setFixedHeight(80)
        self.memo.hide(); more.toggled.connect(self.memo.setVisible)
        more.toggled.connect(lambda on: more.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow))
        self.more = more; dl.addWidget(self.memo); dl.addStretch()
        self.detail = scroll(self.detail_content); self.detail.setMinimumWidth(270); self.splitter.addWidget(self.detail)
        self.splitter.setChildrenCollapsible(False); self.splitter.setSizes([420, 630]); outer.addWidget(self.splitter, 1)
        self.list.currentRowChanged.connect(self.show_sample); self.list.setCurrentRow(1)

    def show_sample(self, row):
        if row < 0: return
        sample = SAMPLES[row]; self.customer.setText(sample['name']); self.detail_hint.setText(sample['arrival'])
        self.warning.setVisible(sample['kind'] == 'warning')

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cols = 6 if self.width() >= 1000 else 3
        if cols != self.columns:
            self.columns = cols
            for i, card in enumerate(self.card_widgets):
                card.setFixedHeight(56 if cols == 6 else 48)
                card.layout().setContentsMargins(12, 3, 10, 3); card.layout().setSpacing(0)
                self.grid.removeWidget(card); self.grid.addWidget(card, i//cols, i%cols)
            for i in range(6): self.grid.setColumnStretch(i, int(i < cols))

    def theme_rows(self, theme):
        t = THEMES[theme]
        self.row_delegate.theme = theme
        for i, row in enumerate(self.rows):
            kind = row.sample['kind']; item = self.list.item(i)
            bg = t['yellow'] if kind == 'warning' else t['done'] if kind == 'done' else t['bg']
            fg = t['yellow_text'] if kind == 'warning' else t['done_text'] if kind == 'done' else t['text']
            row.setStyleSheet(f'QWidget {{background: transparent; color:{fg};}} QLabel#rowName {{font-weight:600;}}')
            item.setBackground(QColor(bg))
            item.setData(Qt.ItemDataRole.UserRole, kind)
        self.list.viewport().update()


class DocumentView(QGraphicsView):
    def __init__(self):
        super().__init__(); scene = QGraphicsScene(self); self.setScene(scene)
        pix = QPixmap(760, 980); pix.fill(QColor('#FFFFFF')); p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(QColor('#202735'))
        p.setFont(QFont('Malgun Gothic', 24, QFont.Weight.Bold)); p.drawText(60, 95, '출고요청서 · 합성 자료')
        p.setFont(QFont('Malgun Gothic', 13)); p.drawText(60, 155, '요청일  2026-11-12'); p.drawText(60, 195, '거래처  한빛패키지')
        p.setPen(QPen(QColor('#CCD3DF'), 1))
        for y in (250, 300, 360, 420): p.drawLine(60, y, 700, y)
        for x in (60, 380, 560, 700): p.drawLine(x, 250, x, 420)
        p.setPen(QColor('#202735'))
        for x, value in ((80, '품목'), (400, '규격'), (580, '수량')): p.drawText(x, 282, value)
        p.fillRect(QRectF(76, 315, 175, 34), QColor('#DCE8FF'))
        for x, y, value in ((80, 340, '합성 종이컵'), (400, 340, '6.5온스'), (580, 340, '40박스'), (80, 400, '합성 뚜껑'), (400, 400, '92mm'), (580, 400, '8박스')): p.drawText(x, y, value)
        p.drawText(60, 490, '상차일: 11/12 09:00'); p.drawText(60, 535, '하차일: 11/12 11:00'); p.drawText(60, 600, '특이사항: 하차 전 연락 부탁드립니다.')
        p.setPen(QColor('#7B8494')); p.drawText(60, 900, 'UI 시제품용 문서 · 실제 OCR을 수행하지 않았습니다.')
        p.end(); scene.addPixmap(pix); scene.setSceneRect(0, 0, 760, 980)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter); self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.factor = 100

    def fit(self):
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.factor == 100: self.fit()

    def zoom(self, value):
        self.factor = value; self.resetTransform(); self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self.scale(value/100, value/100)


class OCR(QWidget):
    def __init__(self):
        super().__init__(); self.setObjectName('modulePage')
        layout = QVBoxLayout(self); layout.setContentsMargins(20, 16, 20, 12); layout.setSpacing(9)
        head = QHBoxLayout(); head.addWidget(text('유니 OCR', 'heading')); head.addStretch(); head.addWidget(text('로컬 OCR 화면 · 합성 결과', 'muted')); layout.addLayout(head)
        tools = QHBoxLayout()
        for caption in ('파일 열기', '화면 캡처', '다시 인식', '영역 재인식', '90° 회전'): tools.addWidget(placeholder(caption))
        tools.addStretch(); layout.addLayout(tools)
        nav = QHBoxLayout(); nav.addWidget(text('합성 요청서.pdf', 'section')); nav.addStretch()
        self.pages = QComboBox(); self.pages.addItems(['1 / 3쪽', '2 / 3쪽', '3 / 3쪽']); self.pages.setAccessibleName('시제품 문서 페이지')
        nav.addWidget(self.pages); self.zoom = QSlider(Qt.Orientation.Horizontal); self.zoom.setRange(60, 180); self.zoom.setValue(100)
        self.zoom.setFixedWidth(110); self.zoom.setAccessibleName('시제품 확대율'); self.zoom_text = text('100%', 'muted'); nav.addWidget(self.zoom); nav.addWidget(self.zoom_text)
        layout.addLayout(nav)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.documents = QListWidget(); self.documents.addItems(['합성 요청서.pdf', '합성 명세서.png']); self.documents.setCurrentRow(0); self.documents.setMinimumWidth(130)
        self.view = DocumentView(); self.view.setMinimumWidth(230); self.splitter.addWidget(self.documents); self.splitter.addWidget(self.view)
        self.splitter.setChildrenCollapsible(False); self.splitter.setSizes([200, 860]); layout.addWidget(self.splitter, 1)
        self.zoom.valueChanged.connect(lambda n: (self.view.zoom(n), self.zoom_text.setText(f'{n}%')))
        ph = QHBoxLayout(); ph.addWidget(text('선택한 글자 미리보기', 'section')); ph.addStretch(); ph.addWidget(placeholder('선택 복사')); layout.addLayout(ph)
        self.preview = QPlainTextEdit('합성 종이컵 6.5온스 40박스'); self.preview.setReadOnly(True); self.preview.setFixedHeight(60)
        layout.addWidget(self.preview)
        layout.addWidget(text('원문 선택·복사와 OCR 도구의 배치를 재현했습니다. 실제 문서 열기·캡처·OCR은 연결 전입니다.', 'muted', True))


class Workspace(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('업무돌이 · 통합 작업 공간 — UI 시제품 01')
        self.setWindowIcon(emblem('home')); self.resize(1280, 860); self.setMinimumSize(640, 480)
        self.theme = 'dark'
        central = QWidget(); outer = QVBoxLayout(central); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        self.top = QFrame(); self.top.setObjectName('tabStrip'); tl = QHBoxLayout(self.top); tl.setContentsMargins(16, 6, 14, 0); tl.setSpacing(18)
        brand = text('업무돌이', 'brand'); tl.addWidget(brand)
        self.tabs = ModuleTabs(); self.tabs.setAccessibleName('모듈 탭'); self.tabs.setExpanding(False); self.tabs.setDrawBase(False)
        self.tabs.setTabsClosable(False); self.tabs.setMovable(False)
        for key, caption in (('home', '홈'), ('shipping', '출고도우미'), ('ocr', 'UniOCR')): self.tabs.addTab(emblem(key), caption)
        tl.addWidget(self.tabs); tl.addStretch()
        self.theme_choice = QComboBox(); self.theme_choice.addItem('다크', 'dark'); self.theme_choice.addItem('라이트', 'light')
        self.theme_choice.setAccessibleName('시제품 테마'); self.theme_choice.setFixedWidth(80)
        self.theme_choice.setToolTip('시제품에만 적용됩니다. 제품이나 Windows 테마 설정을 저장하지 않습니다.')
        tl.addWidget(self.theme_choice); outer.addWidget(self.top)
        self.stack = QStackedWidget(); self.home = Home(); self.shipping = Shipping(); self.ocr = OCR()
        for page in (self.home, self.shipping, self.ocr): self.stack.addWidget(page)
        self.home.open_module.connect(self.tabs.setCurrentIndex); self.tabs.currentChanged.connect(self.select)
        outer.addWidget(self.stack, 1)
        footer = QFrame(); footer.setObjectName('footer'); fl = QHBoxLayout(footer); fl.setContentsMargins(16, 6, 16, 6)
        self.state = text('홈 · 준비', 'muted'); fl.addWidget(self.state); fl.addStretch()
        self.version = text('합성 자료 · 연결 없음  |  0.2.10 / 3.46 기준', 'muted'); fl.addWidget(self.version)
        outer.addWidget(footer); self.footer = footer; self.setCentralWidget(central)
        self.ocr.pages.currentIndexChanged.connect(lambda _: self.select(self.tabs.currentIndex()))
        self.theme_choice.currentIndexChanged.connect(lambda _: self.set_theme(self.theme_choice.currentData()))
        for index in range(3):
            QShortcut(QKeySequence(f'Ctrl+{index+1}'), self, activated=lambda i=index: self.tabs.setCurrentIndex(i))
        self.set_theme('dark'); self.select(0)

    def select(self, index):
        self.stack.setCurrentIndex(index)
        self.state.setText(('홈 · 준비', '출고도우미 · 합성 출고 5건', f'UniOCR · 합성 문서 {self.ocr.pages.currentIndex()+1} / 3쪽')[index])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'version'):
            self.version.setText('합성 · 미연결 | UI 01' if self.width() < 820 else '합성 자료 · 연결 없음  |  0.2.10 / 3.46 기준')

    def set_theme(self, name):
        self.theme = name; t = THEMES[name]
        palette = QPalette()
        for role, value in ((QPalette.ColorRole.Window, t['bg']), (QPalette.ColorRole.WindowText, t['text']),
                            (QPalette.ColorRole.Base, t['bg']), (QPalette.ColorRole.AlternateBase, t['bar']),
                            (QPalette.ColorRole.Text, t['text']), (QPalette.ColorRole.Button, t['surface']),
                            (QPalette.ColorRole.ButtonText, t['text']), (QPalette.ColorRole.Highlight, t['accent']),
                            (QPalette.ColorRole.HighlightedText, t['ink']), (QPalette.ColorRole.ToolTipBase, t['surface']),
                            (QPalette.ColorRole.ToolTipText, t['text'])): palette.setColor(role, QColor(value))
        QApplication.instance().setPalette(palette)
        self.setStyleSheet(f'''
            QWidget {{color:{t['text']}; font-family:'Malgun Gothic'; font-size:13px;}}
            QMainWindow, QStackedWidget, QScrollArea, QWidget#modulePage {{background:{t['bg']};}}
            QLabel {{background:transparent;}}
            QFrame#tabStrip, QFrame#footer {{background:{t['bar']};}}
            QFrame#footer {{border-top:1px solid {t['line']};}}
            QLabel#brand {{font-size:17px;font-weight:700; padding-right:8px;}}
            QLabel#hero {{font-size:30px;font-weight:700;}}
            QLabel#heading {{font-size:23px;font-weight:700;}}
            QLabel#customer {{font-size:30px;font-weight:700;}}
            QLabel#section, QLabel#rowName {{font-weight:600;}}
            QLabel#muted, QLabel#eyebrow {{color:{t['muted']};font-size:12px;}}
            QLabel#eyebrow {{color:{t['accent']};}}
            QLabel#statValue {{font-size:21px;font-weight:600;}}
            QFrame#stat, QFrame#homeCard {{background:{t['surface']};border:1px solid {t['line']};border-radius:8px;}}
            QFrame#homeNote {{background:{t['bar']};border-radius:8px;}}
            QTabBar::tab {{background:{t['bar']};color:{t['muted']};border:1px solid transparent;border-bottom:none;border-top-left-radius:7px;border-top-right-radius:7px;padding:0 10px;}}
            QTabBar::tab:selected {{background:{t['bg']};color:{t['text']};border-top:2px solid {t['accent']};}}
            QTabBar::tab:hover:!selected {{background:{t['hover']};}}
            QPushButton, QComboBox, QToolButton {{background:{t['surface']};border:1px solid {t['line']};border-radius:5px;padding:6px 10px;min-height:18px;}}
            QPushButton:hover, QToolButton:hover {{background:{t['hover']};border-color:{t['accent']};}}
            QPushButton#primary {{background:{t['accent']};color:{t['ink']};border-color:{t['accent']};font-weight:600;padding:9px 14px;}}
            QPushButton:disabled {{color:{t['muted']};background:{t['bar']};}}
            QComboBox::drop-down {{border:0;width:18px;}}
            QComboBox QAbstractItemView {{background:{t['surface']};color:{t['text']};selection-background-color:{t['accent']};selection-color:{t['ink']};}}
            QListWidget {{background:{t['bg']};border:0;outline:0;}}
            QListWidget::item {{border:1px solid {t['line']};border-radius:6px;}}
            QListWidget::item:selected {{border:2px solid {t['accent']};background:{t['hover']};color:{t['text']};}}
            QPlainTextEdit, QTableWidget {{background:{t['surface']};border:1px solid {t['line']};border-radius:5px;selection-background-color:{t['accent']};selection-color:{t['ink']};}}
            QTableWidget {{gridline-color:{t['line']};}}
            QHeaderView::section {{background:{t['bar']};color:{t['muted']};border:0;padding:5px;font-size:12px;}}
            QGraphicsView {{border:1px solid {t['line']};background:{t['bar']};border-radius:5px;}}
            QScrollArea {{border:0;}}
            QScrollBar:vertical {{background:{t['bg']};width:9px;margin:0;}}
            QScrollBar::handle:vertical {{background:{t['line']};min-height:28px;border-radius:4px;}}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height:0;}}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{background:transparent;}}
            QSplitter::handle {{background:{t['line']};width:1px;}}
            QCheckBox {{spacing:8px;}}
            QCheckBox::indicator {{width:16px;height:16px;}}
            QLabel#proofWarning {{color:{t['yellow_text']};background:{t['yellow']};padding:9px;border-radius:5px;}}
            QLabel#special {{background:{t['bar']};padding:10px;border-radius:5px;}}
            QSlider::groove:horizontal {{height:4px;background:{t['line']};}}
            QSlider::handle:horizontal {{width:12px;margin:-4px 0;background:{t['accent']};border-radius:6px;}}
            QToolTip {{background:{t['surface']};color:{t['text']};border:1px solid {t['line']};}}
        ''')
        self.shipping.theme_rows(name)


def main():
    parser = argparse.ArgumentParser(description='업무돌이 통합 UI 시제품 · 제품 미연결')
    parser.add_argument('--capture', type=Path, help='새 폴더에 합성 화면과 검증 결과 저장')
    parser.add_argument('--theme', choices=THEMES, default='dark')
    parser.add_argument('--page', choices=('home', 'shipping', 'ocr'), default='home')
    args = parser.parse_args()
    app = QApplication(sys.argv[:1]); app.setStyle('Fusion'); app.setFont(QFont('Malgun Gothic', 10))
    app.setApplicationName('업무돌이 UI 시제품 01')
    window = Workspace(); window.theme_choice.setCurrentIndex(0 if args.theme == 'dark' else 1)
    available = app.primaryScreen().availableGeometry()
    window.resize(max(640, min(1280, available.width()-40)), max(480, min(860, available.height()-60)))
    window.tabs.setCurrentIndex(('home', 'shipping', 'ocr').index(args.page)); window.show()
    if args.capture:
        from capture import capture
        QTimer.singleShot(200, lambda: capture(app, window, args.capture))
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
