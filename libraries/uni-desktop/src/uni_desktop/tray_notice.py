"""Non-activating tray notice with an application-controlled five-second lifetime."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QGuiApplication,QCursor,QFont
from PySide6.QtWidgets import QFrame,QVBoxLayout,QHBoxLayout,QLabel,QPushButton


class TrayNotice(QFrame):
    DURATION_MS=5000

    def __init__(self,tray_geometry, *, registered=True, product_name='유니 OCR', font_family='Malgun Gothic'):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
                         Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(product_name+' · 트레이 안내')
        font = QFont(self.font())
        font.setFamily(font_family)
        self.setFont(font)
        self.setStyleSheet('QFrame {background:#172554; border-radius:10px;} QLabel {color:white;} QPushButton {color:white; border:0; padding:2px 6px;}')
        layout=QVBoxLayout(self)
        layout.setContentsMargins(16,12,16,14)
        header=QHBoxLayout()
        title=QLabel(product_name+' · 트레이에서 실행 중')
        # These controls have their own Qt stylesheet. Assign the supplied font
        # explicitly; Qt's stylesheet font resolution can mask parent inheritance.
        title.setFont(font)
        title.setStyleSheet('font-weight:700;')
        header.addWidget(title)
        header.addStretch()
        close=QPushButton('×')
        close.setFont(font)
        close.setAccessibleName('안내 닫기')
        close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close.clicked.connect(self.close)
        header.addWidget(close)
        layout.addLayout(header)
        detail='설정한 단축키로 화면을 캡처할 수 있어요.' if registered else '캡처 단축키를 등록하지 못했어요. 다시 열기 후 설정에서 다른 키를 선택해 주세요.'
        self.message=QLabel(detail+'\n아이콘 우클릭 → 다시 열기 / 완전 종료\n이 안내는 한 번만 표시되고 5초 후 닫힙니다.')
        text=self.message
        text.setFont(font)
        text.setWordWrap(True)
        layout.addWidget(text)
        self.setFixedWidth(360)
        self.adjustSize()
        point=tray_geometry.center() if not tray_geometry.isEmpty() else QCursor.pos()
        screen=QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
        area=screen.availableGeometry()
        self.move(max(area.left(),area.right()-self.width()-15),max(area.top(),area.bottom()-self.height()-15))
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(self.DURATION_MS)
        self.timer.timeout.connect(self.close)

    def show_notice(self):
        self.show()
        self.timer.start()

    def closeEvent(self,event):
        self.timer.stop()
        super().closeEvent(event)
