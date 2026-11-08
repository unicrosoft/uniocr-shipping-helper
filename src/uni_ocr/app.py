import os
os.environ['QT_LOGGING_RULES'] = '*.debug=false;qt.qpa.*=false'
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QRectF, QPointF, Signal, Slot, QObject, QThread, QTimer
from PySide6.QtGui import (QImage, QPixmap, QPen, QColor, QBrush, QPolygonF,
                          QKeySequence, QShortcut, QPainter)
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QPushButton, QLabel, QFileDialog, QGraphicsView, QGraphicsScene,
    QSpinBox, QPlainTextEdit, QDialog, QDialogButtonBox, QCheckBox, QKeySequenceEdit, QMessageBox, QSplitter, QSizePolicy)
from core import Document, DocumentError, LocalOCR, selection_text, install_offline_guard, needs_review, rotate_page
from region import recognize_region, merge_region
from region_comparison import RegionComparison
from numeric_correction import propose_numeric_correction
from screen_capture import MemoryDocument, CaptureSession, GlobalCaptureHotkey
from hotkey_settings import HotkeySettings, SettingsError, hotkey_spec, DEFAULT_CAPTURE_SHORTCUT
from tray_controller import SystemTrayController, application_icon
from windows_startup import WindowsStartup, StartupError, STARTUP_FLAG
from single_instance import SingleInstance, InstanceError
from clipboard_image import image_from_clipboard, ClipboardImageError
from clipboard_output import protected_mime, capture_qimage
from file_drop import document_paths_from_mime, FileDropError
from document_list import DocumentList, path_key
from session_state import DocumentSnapshot, FileViewState, PageSnapshot, FileSessionState
from ui_layout import ElidingLabel, ToolPanel
from preview_text import PreviewText


@dataclass(frozen=True)
class OCRJob:
    path: str | None
    index: int
    enhance: bool = False
    region: tuple | None = None
    existing: tuple = ()
    rotation: int = 0
    cached_words: tuple | None = None
    image: object = None
    image_name: str | None = None
    restore_file: bool = False
    keep_current: bool = False
    restore_page: bool = False


class Worker(QObject):
    done = Signal(object)
    failed = Signal(str)
    stage = Signal(str)
    region_done = Signal(object)

    def __init__(self):
        super().__init__()
        self.document = None
        self.ocr = None
        self.cancelled = threading.Event()
        self.page_image = None
        self.page_index = None
        self.source_image = None
        self.document_key = None
        self.sessions = {}
        self.pages = {}

    @Slot(object)
    def process(self, request):
        path,index,enhance,region,existing = request.path,request.index,request.enhance,request.region,request.existing
        candidate = None
        new_document = path is not None or request.image is not None
        try:
            self.stage.emit('파일을 읽고 있습니다…')
            saved = self.sessions.get(path_key(path)) if request.restore_file else None
            if request.restore_page:
                if new_document or region is not None:
                    raise DocumentError('페이지를 복원하지 못했습니다. 현재 작업은 유지됩니다.')
                saved = self.pages.get(index)
            if request.restore_file:
                if saved is None or saved.page_index != index or request.cached_words is None:
                    raise DocumentError('메모리 결과를 복원하지 못했습니다. 현재 문서는 유지됩니다. 파일 열기 버튼으로 다시 열어 주세요.')
                candidate = saved.document
            elif request.restore_page:
                if saved is None or saved.page_index != index or request.cached_words is None:
                    raise DocumentError('페이지 메모리를 복원하지 못했습니다. 현재 작업은 유지됩니다.')
                candidate = self.document
            else:
                candidate = MemoryDocument(request.image,name=request.image_name) if request.image is not None else (Document(path) if path else self.document)
            if candidate is None:
                raise DocumentError('먼저 파일을 열어 주세요.')
            if region is not None:
                if path or self.page_image is None or index != self.page_index:
                    raise DocumentError('현재 페이지를 다시 연 뒤 영역을 지정해 주세요.')
                image = self.page_image
            elif saved is not None:
                raw, image = saved.source_image, saved.page_image
            else:
                raw = self.source_image if not new_document and index == self.page_index else candidate.render(index)
                image = rotate_page(raw,request.rotation)
            if self.cancelled.is_set():
                raise DocumentError('작업을 취소했습니다. 원본은 변경되지 않았습니다.')
            if self.ocr is None and request.cached_words is None:
                self.stage.emit('로컬 OCR 모델을 준비하고 있습니다…')
                self.ocr = LocalOCR()
            if region is not None:
                self.stage.emit('지정한 영역을 보정해 다시 인식하고 있습니다…')
                result = recognize_region(image, existing, region, self.ocr)
                if self.cancelled.is_set():
                    raise DocumentError('작업을 취소했습니다. 기존 인식 결과는 유지됩니다.')
                self.region_done.emit(result)
                return
            self.stage.emit('메모리에 보관한 결과를 복원하고 있습니다…' if request.restore_file or request.restore_page else ('흐린 글자의 대비를 보정해 인식하고 있습니다…' if enhance else '한국어·영어를 인식하고 있습니다…'))
            words = list(request.cached_words) if request.cached_words is not None else self.ocr.recognize(image, enhance=enhance)
            if self.cancelled.is_set():
                raise DocumentError('작업을 취소했습니다. 원본은 변경되지 않았습니다.')
            data = image.tobytes('raw', 'RGB')
            qimage = QImage(data, image.width, image.height, image.width * 3, QImage.Format.Format_RGB888).copy()
            if qimage.isNull():
                raise DocumentError('화면 이미지를 준비할 메모리가 부족합니다. 현재 문서와 인식 결과는 유지됩니다.')
            if self.cancelled.is_set():
                raise DocumentError('작업을 취소했습니다. 기존 인식 결과는 유지됩니다.')
            next_pages = dict(saved.pages) if request.restore_file else {}
            if new_document:
                previous = self.document
                if previous and request.keep_current and self.document_key is not None:
                    self.sessions[self.document_key] = DocumentSnapshot(previous, self.source_image, self.page_image, self.page_index, dict(self.pages))
                key = path_key(path) if path is not None else None
                replaced = self.sessions.pop(key, None)
                if replaced is not None and replaced.document is not candidate:
                    replaced.document.close()
                if previous and not request.keep_current:
                    previous.close()
                elif previous and self.document_key is None:
                    previous.close()
                self.document, self.document_key = candidate, key
                self.pages = next_pages
            elif index != self.page_index and self.page_index is not None:
                self.pages[self.page_index] = PageSnapshot(self.source_image, self.page_image, self.page_index)
            self.pages.pop(index, None)
            self.page_image, self.page_index = image, index
            self.source_image = raw
            self.done.emit((qimage, words, str(candidate.path), candidate.count, index, enhance,request.rotation))
        except Exception as exc:
            if new_document and not request.restore_file and candidate is not None and candidate is not self.document:
                candidate.close()
            message = str(exc) if isinstance(exc, DocumentError) else '처리하지 못했습니다. 파일 접근 권한과 메모리를 확인한 뒤 다시 시도해 주세요. 원본은 변경되지 않았습니다.'
            self.failed.emit(message)

    @Slot()
    def shutdown(self):
        self.forget_documents(list(self.sessions))
        self.pages.clear()
        if self.document:
            self.document.close()
        self.thread().quit()

    @Slot(object)
    def forget_documents(self, paths):
        for path in paths:
            if path_key(path) == self.document_key:
                self.pages.clear()
            saved = self.sessions.pop(path_key(path), None)
            if saved is not None and saved.document is not self.document:
                saved.document.close()


class PageView(QGraphicsView):
    copy_requested = Signal(str)
    selection_changed = Signal(int)
    zoom_changed = Signal(int)
    region_selected = Signal(object)
    review_changed = Signal()

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QColor('#e7ebf1'))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.words = []
        self.polygons = []
        self.selected = set()
        self.overlays = []
        self.origin = None
        self.rubber = None
        self.dragged = False
        self.region_mode = False
        self.show_uncertain = True
        self.review_marks = []
        self.review_indices = ()
        self.review_position = None
        self.review_highlight = None
        self.setAccessibleName('원본 문서. 단어 더블클릭으로 복사, 드래그로 여러 단어 선택')

    def set_page(self, image, words):
        self.scene().clear()
        self.review_highlight = None
        self.rubber = None
        self.origin = None
        self.words, self.selected, self.overlays, self.review_marks = words, set(), [], []
        self.polygons = [QPolygonF([QPointF(*p) for p in w.polygon]) for w in words]
        self.rebuild_review_navigation()
        self.scene().addPixmap(QPixmap.fromImage(image))
        self.scene().setSceneRect(QRectF(0, 0, image.width(), image.height()))
        self.refresh_review_marks()
        self.fit_page()
        self.selection_changed.emit(0)

    def select(self, indices):
        for item in self.overlays:
            self.scene().removeItem(item)
        self.overlays = []
        self.selected = set(indices)
        for i in sorted(self.selected):
            item = self.scene().addPolygon(self.polygons[i], QPen(QColor('#2563eb'), 1), QBrush(QColor(37, 99, 235, 60)))
            item.setZValue(1)
            self.overlays.append(item)
        self.selection_changed.emit(len(self.selected))

    def selected_text(self):
        return selection_text([self.words[i] for i in self.selected])

    def replace_words(self, words):
        self.select([])
        self.words = list(words)
        self.polygons = [QPolygonF([QPointF(*p) for p in w.polygon]) for w in words]
        self.rebuild_review_navigation()
        self.refresh_review_marks()
        self.selection_changed.emit(0)

    def refresh_review_marks(self):
        for item in self.review_marks:
            self.scene().removeItem(item)
        self.review_marks = []
        if not self.show_uncertain:
            return
        pen = QPen(QColor('#b56b00'),1.5,Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        for word,polygon in zip(self.words,self.polygons):
            if needs_review(word):
                item=self.scene().addPolygon(polygon,pen,QBrush(Qt.BrushStyle.NoBrush))
                item.setZValue(0.5)
                detail = '신뢰도 정보 없음' if word.confidence is None else f'OCR 최소 글자 신뢰도 {word.confidence*100:.0f}/100'
                item.setToolTip(f'원본 확인 권장 · {detail}\n정답 확률이 아닌 참고 표시입니다. 표시가 없는 단어도 틀릴 수 있습니다.')
                self.review_marks.append(item)

    def rebuild_review_navigation(self):
        # Rebuild only when OCR words change, never on each navigation click.
        self.review_indices = tuple(sorted((i for i,w in enumerate(self.words) if needs_review(w)),
                                           key=lambda i: (self.words[i].line, self.words[i].order)))
        self.restore_review_position(None)

    def restore_review_position(self, position):
        # Restoring a page must keep its saved scroll/zoom and copy selection.
        if self.review_highlight is not None:
            self.scene().removeItem(self.review_highlight)
            self.review_highlight = None
        self.review_position = position if type(position) is int and 0 <= position < len(self.review_indices) else None
        if self.review_position is not None:
            index = self.review_indices[self.review_position]
            pen = QPen(QColor('#d97706'), 3, Qt.PenStyle.SolidLine)
            pen.setCosmetic(True)
            self.review_highlight = self.scene().addPolygon(self.polygons[index], pen, QBrush(QColor(245,158,11,35)))
            self.review_highlight.setZValue(3)
            self.review_highlight.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.review_highlight.setToolTip('현재 검토 위치 · 주황 실선\n복사 선택과 별개입니다. 이 단어를 더블클릭하면 원본을 복사합니다.')
        self.review_changed.emit()

    def navigate_review(self, direction):
        if direction not in (-1, 1):
            raise ValueError('Review direction must be -1 or 1')
        if not self.review_indices:
            return None
        position = (0 if direction == 1 else len(self.review_indices)-1) if self.review_position is None else self.review_position+direction
        if not 0 <= position < len(self.review_indices):
            return None
        self.restore_review_position(position)
        index = self.review_indices[position]
        self.centerOn(self.polygons[index].boundingRect().center())
        return index

    def set_uncertain_visible(self, visible):
        self.show_uncertain = visible
        self.refresh_review_marks()

    def set_region_mode(self, enabled):
        self.region_mode = enabled
        self.origin = None
        if self.rubber is not None:
            self.scene().removeItem(self.rubber)
            self.rubber = None
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)

    def word_at(self, position):
        for index, polygon in enumerate(self.polygons):
            if polygon.containsPoint(position, Qt.FillRule.OddEvenFill):
                return index
        return None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = None
            if self.region_mode:
                event.accept()
                return
            index = self.word_at(self.mapToScene(event.position().toPoint()))
            if index is not None:
                self.select([index])
                self.copy_requested.emit(self.words[index].text)
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.position().toPoint()
            self.dragged = False
            self.setFocus()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            if (event.position().toPoint() - self.origin).manhattanLength() < QApplication.startDragDistance() and not self.dragged:
                return
            self.dragged = True
            rect = QRectF(self.mapToScene(self.origin), self.mapToScene(event.position().toPoint())).normalized()
            if self.rubber is None:
                self.rubber = self.scene().addRect(rect, QPen(QColor('#2563eb')), QBrush(QColor(37, 99, 235, 20)))
                self.rubber.setZValue(2)
            else:
                self.rubber.setRect(rect)
            selection = QPolygonF(rect)
            if not self.region_mode:
                self.select([i for i, polygon in enumerate(self.polygons) if polygon.intersects(selection)])
            event.accept()
        else:
            if self.region_mode:
                self.viewport().setCursor(Qt.CursorShape.CrossCursor)
                event.accept()
                return
            index = self.word_at(self.mapToScene(event.position().toPoint()))
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor if index is not None else Qt.CursorShape.ArrowCursor)
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            region = None
            if self.region_mode and self.origin is not None and self.dragged:
                region = QRectF(self.mapToScene(self.origin), self.mapToScene(event.position().toPoint())).normalized().intersected(self.sceneRect())
            if self.origin is not None and not self.dragged and not self.region_mode:
                index = self.word_at(self.mapToScene(event.position().toPoint()))
                self.select([] if index is None else [index])
            self.origin = None
            if self.rubber is not None:
                self.scene().removeItem(self.rubber)
                self.rubber = None
            if region is not None:
                self.region_selected.emit((region.left(), region.top(), region.right(), region.bottom()))
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def fit_page(self):
        if not self.scene().sceneRect().isEmpty():
            self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self.zoom_changed.emit(round(self.transform().m11() * 100))

    def zoom(self, factor):
        current = self.transform().m11()
        target = min(5.0, max(0.1, current * factor))
        self.scale(target / current, target / current)
        self.zoom_changed.emit(round(target * 100))

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom(1.2 if event.angleDelta().y() > 0 else 1 / 1.2)
            event.accept()
        else:
            super().wheelEvent(event)


class MainWindow(QMainWindow):
    request = Signal(object)
    stop_worker = Signal()
    copy_status = Signal(str)
    forget_documents = Signal(object)

    def __init__(self,settings_store=None, *, enable_tray=True, startup_manager=None):
        super().__init__()
        self.settings_store=settings_store if settings_store is not None else HotkeySettings()
        self.capture_sequence,self.settings_warning=self.settings_store.load()
        self.settings_dialog=None
        self.startup_manager=startup_manager if startup_manager is not None else WindowsStartup(sys.executable if getattr(sys,'frozen',False) else None)
        self.setWindowTitle('유니 OCR 2.0 RC2 · 오프라인 문서 복사')
        self.setWindowIcon(application_icon())
        self.exit_requested=False
        self.instance_guard=None
        self.setMinimumSize(600, 420)
        available = self.screen().availableGeometry()
        self.resize(min(1120, available.width() - 24), min(820, available.height() - 48))
        self.setAcceptDrops(True)
        self.busy = False
        self.closing = False
        self.current_page = 0
        self.page_count = 0
        self.path = None
        self.copy_generation = 0
        self.capture_clipboard_generation = None
        self.capture_clipboard_note = ''
        self.region_dialog = None
        self.region_undo = None
        self.rotation = 0
        self.page_rotations = {}
        self.orientation_states = {}
        self.original_words = ()
        self.orientation_originals = {}
        self.pending_restore = None
        self.pending_rotation = False
        self.pending_new_file = False
        self.pending_file_restore = None
        self.file_states = {}
        self.page_states = {}
        self.pending_file_pages = None
        self.pending_page_restore = False
        self.current_enhanced = False
        self.numeric_compare_mode = False
        self.numeric_dialog = None
        self.capture_session = None
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(12, 10, 12, 8)
        layout.setSpacing(5)
        header = QHBoxLayout()
        title = QLabel('유니 OCR')
        title.setStyleSheet('font-size: 23px; font-weight: 700; color: #172554;')
        header.addWidget(title)
        header.addStretch()
        privacy = QLabel('● 로컬 처리 · 문서 외부 전송 없음')
        privacy.setStyleSheet('color: #147d55;')
        header.addWidget(privacy)
        self.settings_button=QPushButton('설정')
        self.settings_button.clicked.connect(self.open_settings)
        header.addWidget(self.settings_button)
        layout.addLayout(header)
        self.tool_panel = ToolPanel()
        self.open_button = QPushButton('파일 열기…')
        self.open_button.clicked.connect(self.open_dialog)
        self.capture_button = QPushButton('화면 캡처')
        self.capture_button.clicked.connect(self.begin_capture)
        self.previous = QPushButton('◀ 이전')
        self.previous.clicked.connect(lambda: self.go(self.current_page - 1))
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, 1)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.setAccessibleName('PDF 페이지 번호')
        self.page_spin.valueChanged.connect(lambda value: self.go(value - 1))
        self.page_label = QLabel('/ 0쪽')
        self.next = QPushButton('다음 ▶')
        self.next.clicked.connect(lambda: self.go(self.current_page + 1))
        self.retry = QPushButton('다시 인식')
        self.retry.setToolTip('보정하지 않은 기본 방식으로 현재 페이지를 다시 인식합니다.')
        self.retry.clicked.connect(lambda: self.start(None, self.current_page))
        self.view = PageView()
        # Let the main window receive file URLs instead of the graphics scene.
        self.view.setAcceptDrops(False)
        self.view.viewport().setAcceptDrops(False)
        self.view.setMouseTracking(True)
        self.zoom_out = QPushButton('−')
        self.zoom_out.clicked.connect(lambda: self.view.zoom(1 / 1.2))
        self.zoom_out.setAccessibleName('축소 (Ctrl+-)')
        self.zoom_in = QPushButton('+')
        self.zoom_in.clicked.connect(lambda: self.view.zoom(1.2))
        self.zoom_in.setAccessibleName('확대 (Ctrl++)')
        self.fit_button = QPushButton('화면에 맞춤')
        self.fit_button.clicked.connect(self.view.fit_page)
        self.zoom_label = QLabel('100%')
        self.view.zoom_changed.connect(lambda value: self.zoom_label.setText(f'{value}%'))
        self.file_label = ElidingLabel('PDF · JPG · PNG 파일을 열거나 이 창으로 끌어 놓으세요.')
        self.file_label.setTextFormat(Qt.TextFormat.PlainText)
        document_bar = QHBoxLayout()
        document_bar.addWidget(self.file_label, 1)
        self.review_toggle = QCheckBox('불확실 단어 표시')
        self.review_toggle.setChecked(True)
        self.review_toggle.setToolTip('최소 글자 신뢰도 85/100 미만 또는 신뢰도 정보가 없는 단어를 주황 점선으로 표시합니다. 정답 확률이 아닙니다.')
        self.review_toggle.toggled.connect(self.view.set_uncertain_visible)
        self.enhance_button = QPushButton('흐린 글자 보정')
        self.enhance_button.setToolTip('현재 페이지만 대비를 높여 다시 인식합니다. 원본은 바꾸지 않습니다. 결과가 나쁘면 다시 인식을 눌러 기본 방식으로 돌아갈 수 있습니다.')
        self.enhance_button.clicked.connect(lambda: self.start(None, self.current_page, enhance=True))
        self.region_button = QPushButton('영역 지정 재인식')
        self.region_button.setCheckable(True)
        self.region_button.toggled.connect(self.set_region_mode)
        self.numeric_button = QPushButton('숫자 혼동 문자 비교')
        self.numeric_button.setCheckable(True)
        self.numeric_button.setToolTip('번호·금액·전화번호·일반형 차량번호만 드래그하세요. O/o→0, I/l/L→1, S/s→5, B/b→8, Z/z→2 후보와 판단 근거를 비교하고 별도로 복사합니다. 영문 코드에는 사용하지 마세요.')
        self.numeric_button.toggled.connect(self.set_numeric_compare_mode)
        self.undo_button = QPushButton('영역 결과 되돌리기')
        self.undo_button.clicked.connect(self.undo_region)
        self.rotate_button = QPushButton('↻ 90° 회전')
        self.rotate_button.setToolTip('현재 페이지만 시계 방향으로 돌려 다시 읽습니다. 원본은 저장하지 않습니다. 현재 페이지에서 이전 방향으로 돌아가면 그 방향의 인식·영역 결과를 복원합니다.')
        self.rotate_button.clicked.connect(self.rotate_current)
        self.rotation_label = QLabel('0°')
        self.review_previous = QPushButton('◀ 이전 단어')
        self.review_previous.clicked.connect(lambda: self.navigate_review(-1))
        self.review_next = QPushButton('다음 단어 ▶')
        self.review_next.clicked.connect(lambda: self.navigate_review(1))
        self.review_position_label = QLabel('— / 0')
        self.review_position_label.setAccessibleName('현재 페이지 확인 권장 단어 검토 위치')
        for button in (self.review_previous, self.review_next):
            button.setToolTip('현재 페이지의 확인 권장 단어로 이동합니다. 주황 실선만 이동하며 기존 파란색 선택·클립보드는 바꾸지 않습니다. 첫/마지막 단어에서 멈춥니다.')
        self.tool_panel.add_group('열기', self.open_button, self.capture_button)
        self.tool_panel.add_group('PDF 페이지', self.previous, self.page_spin, self.page_label, self.next)
        self.tool_panel.add_group('보기', self.zoom_out, self.zoom_in, self.fit_button, self.zoom_label)
        self.tool_panel.add_group('다시 읽기', self.retry, self.enhance_button)
        self.tool_panel.add_group('영역 재인식', self.region_button, self.undo_button)
        self.tool_panel.add_group('숫자 비교', self.numeric_button)
        self.tool_panel.add_group('회전·검토', self.rotate_button, self.rotation_label, self.review_toggle)
        self.tool_panel.add_group('확인 권장 단어', self.review_previous, self.review_next, self.review_position_label)
        layout.addWidget(self.tool_panel)
        self.review_summary = QLabel('확인 권장 0개')
        document_bar.addWidget(self.review_summary)
        layout.addLayout(document_bar)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setToolTip('Ctrl+O: 파일 열기 · Ctrl+V: 이미지 붙여넣기 · 더블클릭 / Ctrl+C: 원본 복사 · Ctrl+0: 화면에 맞춤 · Ctrl+휠 / Ctrl++ / Ctrl+-: 확대·축소 · Esc: 영역 지정 취소 / 선택 해제\n주황 점선은 원본 확인 권장 표시입니다.')
        self.refresh_mode_hint()
        self.tool_panel.verticalScrollBar().rangeChanged.connect(lambda low, high: self.refresh_mode_hint())
        layout.addWidget(self.hint)
        self.documents = DocumentList()
        self.documents.open_requested.connect(self.open_list_file)
        self.documents.paths_removed.connect(self.forget_file_states)
        self.document_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.document_splitter.addWidget(self.documents)
        self.document_splitter.addWidget(self.view)
        self.document_splitter.setCollapsible(0, False)
        self.document_splitter.setCollapsible(1, False)
        self.document_splitter.setStretchFactor(0, 0)
        self.document_splitter.setStretchFactor(1, 1)
        self.document_splitter.setSizes([210, 850])
        layout.addWidget(self.document_splitter, 1)
        preview_header = QHBoxLayout()
        preview_header.addWidget(QLabel('선택한 글자 미리보기'))
        preview_header.addStretch()
        self.preview = PreviewText(self.copy_text, self.copy_selection)
        self.preview.setReadOnly(True)
        self.preview.setAcceptDrops(False)
        self.preview.viewport().setAcceptDrops(False)
        self.preview.setFixedHeight(60)
        self.preview.setPlaceholderText('원본 위의 단어를 선택하면 복사할 내용이 여기에 표시됩니다.')
        self.preview.setToolTip('필요한 글자만 드래그한 뒤 Ctrl+C, 우클릭 복사 또는 선택 복사를 누르세요.')
        self.preview.setAccessibleName('선택한 글자 미리보기')
        self.status = QLabel('PDF·이미지 파일을 끌어 놓으세요. 여러 파일은 목록에서 골라 열 수 있습니다. Ctrl+V 이미지도 지원합니다.')
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status.setMinimumWidth(0)
        self.cancel = QPushButton('인식 취소')
        self.cancel.clicked.connect(self.cancel_job)
        self.cancel.hide()
        preview_header.addWidget(self.cancel)
        self.copy_button = QPushButton('선택 복사')
        self.copy_button.clicked.connect(self.copy_preview_selection)
        self.copy_button.setEnabled(False)
        preview_header.addWidget(self.copy_button)
        clear = QPushButton('클립보드 비우기')
        clear.clicked.connect(self.clear_clipboard)
        preview_header.addWidget(clear)
        layout.addLayout(preview_header)
        layout.addWidget(self.preview)
        layout.addWidget(self.status)
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.restore_status)
        self.view.copy_requested.connect(self.copy_text)
        self.view.selection_changed.connect(self.selection_changed)
        self.view.region_selected.connect(self.start_region)
        self.view.review_changed.connect(self.update_review_navigation)
        self.shortcuts = []
        for keys, action in [('Ctrl+O', self.open_dialog), ('Ctrl+C', self.copy_selection), ('Ctrl+V', self.paste_image),
                             ('Ctrl+0', self.view.fit_page), ('Ctrl++', lambda: self.view.zoom(1.2)),
                             ('Ctrl+-', lambda: self.view.zoom(1 / 1.2)),
                             ('Escape', self.escape_selection)]:
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(action)
            self.shortcuts.append(shortcut)
        self.worker = Worker()
        self.thread = QThread(self)
        self.worker.moveToThread(self.thread)
        self.request.connect(self.worker.process)
        self.forget_documents.connect(self.worker.forget_documents)
        self.stop_worker.connect(self.worker.shutdown)
        self.worker.done.connect(self.loaded)
        self.worker.failed.connect(self.failed)
        self.worker.region_done.connect(self.region_loaded)
        self.worker.stage.connect(lambda message: self.status.setText(message) if not self.closing and not self.worker.cancelled.is_set() else None)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.finish_close)
        self.thread.start()
        try:
            self.validate_capture_shortcut(self.capture_sequence)
        except ValueError:
            self.capture_sequence=DEFAULT_CAPTURE_SHORTCUT
            self.settings_warning='저장된 단축키가 기존 기능과 겹쳐 기본 Ctrl+F2를 사용합니다. 설정에서 다른 조합을 선택해 주세요.'
        self.capture_hotkey = GlobalCaptureHotkey(self.begin_capture,self.capture_sequence)
        self.tray=SystemTrayController(self,enabled=enable_tray)
        if self.tray.available:
            QApplication.instance().setQuitOnLastWindowClosed(False)
        self.update_capture_shortcut_hint()
        if not self.capture_hotkey.registered:
            self.status.setText(f'{self.capture_sequence} 전역 단축키를 등록하지 못했습니다. 화면 캡처 버튼을 사용하거나 설정에서 다른 단축키를 선택하세요.')
        elif self.settings_warning:
            self.status.setText(self.settings_warning)
        self.update_controls()
        self.setStyleSheet('QMainWindow {background:#f7f9fc;} QPushButton {padding:5px 8px;} QSpinBox {padding:4px;} QLabel {font-family:"Malgun Gothic";} QFrame#toolGroup {background:white; border:1px solid #dce3ed; border-radius:5px;} QLabel#toolGroupTitle {color:#526176; font-weight:600;}')
        self.update_chrome_size()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'tool_panel') and hasattr(self, 'preview'):
            self.update_chrome_size()

    def update_chrome_size(self):
        self.tool_panel.set_height_budget(max(64, min(220, self.height() * 18 // 100)))
        self.preview.setFixedHeight(max(36, min(66, self.height() // 13)))

    def refresh_mode_hint(self):
        if self.numeric_compare_mode:
            text = '숫자 비교 모드 · 숫자 영역만 드래그 · Ctrl+C: 원본 복사 · Esc: 취소'
        elif self.view.region_mode:
            text = '영역 재인식 모드 · 드래그로 범위 지정 · Esc: 취소'
        else:
            text = '원본 선택 모드 · 더블클릭 / Ctrl+C: 원본 복사'
        if self.tool_panel.verticalScrollBar().maximum() > 0:
            text += ' · 도구 ↕ 스크롤'
        self.hint.setText(text)

    def can_navigate_review(self):
        return self.path is not None and not (self.busy or self.closing or self.capture_session is not None
            or self.settings_dialog is not None or self.numeric_dialog is not None
            or self.region_dialog is not None or self.view.region_mode)

    def update_review_navigation(self):
        total = len(self.view.review_indices)
        position = self.view.review_position
        allowed = self.can_navigate_review() and total > 0
        self.review_previous.setEnabled(allowed and (position is None or position > 0))
        self.review_next.setEnabled(allowed and (position is None or position+1 < total))
        self.review_position_label.setText(f'{position+1 if position is not None else "—"} / {total}')
        metrics = self.review_position_label.fontMetrics()
        self.review_position_label.setMinimumWidth(max(metrics.horizontalAdvance(f'— / {total}'),
                                                      metrics.horizontalAdvance(f'{total} / {total}')) + 2)

    def navigate_review(self, direction):
        if not self.can_navigate_review():
            return
        index = self.view.navigate_review(direction)
        if index is not None:
            self.toast_timer.stop()
            self.status.setText(f'확인 권장 {self.view.review_position+1}/{len(self.view.review_indices)} · 주황 실선: 검토 위치 · 파란색: 복사 선택. 이 단어를 더블클릭하면 원본을 복사합니다.')

    def validate_capture_shortcut(self,sequence):
        spec=hotkey_spec(sequence)
        if any(hotkey_spec(shortcut.key()).signature==spec.signature for shortcut in self.shortcuts):
            raise ValueError('이 단축키는 UniOCR의 복사·파일 열기·확대/축소·취소 기능에서 사용 중입니다. 기존 기능을 유지하려면 다른 조합을 선택해 주세요.')
        return spec

    def update_capture_shortcut_hint(self):
        state='다른 프로그램에서도 화면 캡처' if self.capture_hotkey.registered else '등록 실패 · 설정에서 변경하거나 이 버튼으로 캡처하세요'
        self.capture_button.setToolTip(f'{self.capture_sequence} · {state}')
        if hasattr(self,'tray'):
            self.tray.update_shortcut(self.capture_sequence,self.capture_hotkey.registered)

    def open_settings(self):
        if (self.busy or self.closing or self.capture_session is not None
                or self.region_dialog is not None or self.numeric_dialog is not None):
            return
        if self.settings_dialog is not None:
            self.settings_dialog.raise_()
            self.settings_dialog.activateWindow()
            return
        dialog=QDialog(self)
        self.settings_dialog=dialog
        dialog.setWindowTitle('설정')
        dialog.resize(520,240)
        layout=QVBoxLayout(dialog)
        layout.addWidget(QLabel('화면 캡처 전역 단축키'))
        help_text=QLabel('입력 칸을 선택하고 원하는 키 조합을 누르세요. 다른 프로그램을 사용 중일 때도 동작합니다. 저장하면 바로 적용됩니다.')
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        self.shortcut_editor=QKeySequenceEdit(QKeySequence(self.capture_sequence))
        self.shortcut_editor.setMaximumSequenceLength(1)
        self.shortcut_editor.setClearButtonEnabled(True)
        self.shortcut_editor.setAccessibleName('화면 캡처 전역 단축키')
        layout.addWidget(self.shortcut_editor)
        self.shortcut_default_button=QPushButton('기본값 (Ctrl+F2)')
        self.shortcut_default_button.clicked.connect(lambda:self.shortcut_editor.setKeySequence(QKeySequence(DEFAULT_CAPTURE_SHORTCUT)))
        layout.addWidget(self.shortcut_default_button)
        self.startup_checkbox=QCheckBox('Windows 시작 시 자동 실행 (로그인 시)')
        self.startup_state=None
        startup_warning=''
        try:
            self.startup_state=self.startup_manager.load()
            self.startup_checkbox.setChecked(self.startup_state.enabled)
        except StartupError as exc:
            self.startup_checkbox.setEnabled(False)
            startup_warning=str(exc)
        if not self.startup_manager.can_enable:
            self.startup_checkbox.setEnabled(False)
            startup_warning='자동 실행은 배포 EXE에서 설정할 수 있습니다.'
        layout.addWidget(self.startup_checkbox)
        startup_help=QLabel('켜면 Windows 로그인 시 창 없이 트레이에서 시작합니다. EXE를 옮긴 경우 여기서 다시 저장해 주세요.')
        startup_help.setWordWrap(True)
        layout.addWidget(startup_help)
        self.shortcut_notice=QLabel(self.settings_warning or ('현재 단축키가 다른 프로그램에서 사용 중일 수 있습니다. 다른 조합을 선택하세요.' if not self.capture_hotkey.registered else ''))
        if startup_warning:
            self.shortcut_notice.setText(startup_warning)
        self.shortcut_notice.setWordWrap(True)
        layout.addWidget(self.shortcut_notice)
        buttons=QDialogButtonBox()
        self.shortcut_save_button=buttons.addButton('저장',QDialogButtonBox.ButtonRole.AcceptRole)
        cancel=buttons.addButton('취소',QDialogButtonBox.ButtonRole.RejectRole)
        self.shortcut_save_button.clicked.connect(self.save_capture_shortcut)
        cancel.clicked.connect(dialog.reject)
        layout.addWidget(buttons)
        def finished(result):
            self.settings_dialog=None
            self.update_controls()
            dialog.deleteLater()
        dialog.finished.connect(finished)
        dialog.open()
        self.update_controls()

    def save_capture_shortcut(self):
        if self.settings_dialog is None:
            return
        candidate=None
        startup_change=None
        try:
            spec=self.validate_capture_shortcut(self.shortcut_editor.keySequence())
            previous=self.capture_hotkey
            # Keep the original binding live until BOTH registration and saving
            # succeed. Equivalent native chords reuse the current registration.
            reuse=previous.registered and previous.spec.signature==spec.signature
            if not reuse:
                candidate=GlobalCaptureHotkey(self.begin_capture,spec.sequence)
                if not candidate.registered:
                    raise ValueError('이 단축키를 등록하지 못했습니다. 다른 프로그램에서 사용 중이거나 Windows가 예약한 조합일 수 있습니다. 다른 조합을 선택해 주세요. 기존 단축키는 유지됩니다.')
            if self.startup_checkbox.isEnabled():
                startup_change=self.startup_manager.apply(self.startup_checkbox.isChecked(),self.startup_state)
            self.settings_store.save(spec.sequence)
        except (ValueError,SettingsError,StartupError) as exc:
            if candidate is not None:
                candidate.close()
            message=str(exc)
            if startup_change is not None:
                try:
                    self.startup_manager.rollback(startup_change)
                except StartupError as rollback_error:
                    message+=' 자동 실행 설정을 원래대로 되돌리지 못했습니다. '+str(rollback_error)
            self.shortcut_notice.setText(message)
            return
        if candidate is not None:
            self.capture_hotkey=candidate
            previous.close()
        self.capture_sequence=spec.sequence
        self.settings_warning=''
        self.update_capture_shortcut_hint()
        self.settings_dialog.accept()
        self.status.setText(f'설정을 저장했습니다. 화면 캡처 단축키: {self.capture_sequence} · 다음 실행에도 유지됩니다.')

    def begin_capture(self):
        if self.region_dialog is not None and not self.isVisible() and not self.closing:
            self.reopen_window()
            return
        if (self.busy or self.closing or self.capture_session is not None
                or self.region_dialog is not None or self.numeric_dialog is not None or self.settings_dialog is not None
                or QApplication.activeModalWidget() is not None):
            return
        try:
            session=CaptureSession(self)
        except Exception:
            self.status.setText('화면 캡처를 준비하지 못했습니다. 기존 작업은 유지됩니다.')
            return
        self.capture_session=session
        self.tray.dismiss_notice()
        self.capture_window_state=self.windowState() & ~Qt.WindowState.WindowMinimized
        session.completed.connect(self.capture_completed)
        self.toast_timer.stop()
        self.update_controls()
        self.hide()
        # Let the desktop compositor finish hiding our window before the snapshot.
        QTimer.singleShot(200,session.begin)

    def capture_completed(self,image,message):
        self.capture_session=None
        if self.closing:
            return
        self.setWindowState(self.capture_window_state)
        self.show()
        self.raise_()
        self.activateWindow()
        self.update_controls()
        if image is None:
            self.status.setText(message)
        else:
            self.start(None,0,image=image)
            self.copy_capture_image(image)

    def capture_copy_suffix(self):
        return (' · '+self.capture_clipboard_note
                if self.capture_clipboard_generation==self.copy_generation and self.capture_clipboard_note else '')

    def capture_copy_notice(self, message, generation):
        if self.closing or generation!=self.copy_generation or generation!=self.capture_clipboard_generation:
            return
        old=self.capture_copy_suffix()
        status=self.status.text()
        if old and status.endswith(old):status=status[:-len(old)]
        self.capture_clipboard_note=message
        self.status.setText(status+self.capture_copy_suffix())
        self.copy_status.emit(message)

    def copy_capture_image(self, image):
        self.copy_generation+=1
        generation=self.copy_generation
        self.capture_clipboard_generation=generation
        self.capture_clipboard_note=''
        try:
            qimage=capture_qimage(image)
        except Exception:
            self.capture_copy_notice('캡처 이미지 복사에 실패했습니다. OCR 결과는 별도로 확인하고 다시 캡처해 주세요.',generation)
            return
        self.capture_copy_notice('캡처 이미지 복사 중…',generation)
        self._write_capture_clipboard(qimage,generation,0)

    def _write_capture_clipboard(self, image, generation, attempt):
        if self.closing or generation!=self.copy_generation or generation!=self.capture_clipboard_generation:
            return
        copied=False
        try:
            clipboard=QApplication.clipboard()
            data=protected_mime()
            data.setImageData(image)
            clipboard.setMimeData(data)
            actual=clipboard.image().convertToFormat(QImage.Format.Format_RGB888)
            actual.setDevicePixelRatio(1)
            copied=not actual.isNull() and actual==image
        except Exception:
            pass
        if copied:
            self.capture_copy_notice(f'✓ 캡처 이미지 복사 완료 ({image.width()}×{image.height()})',generation)
        elif attempt<3:
            QTimer.singleShot(40,lambda:self._write_capture_clipboard(image,generation,attempt+1))
        else:
            self.capture_copy_notice('캡처 이미지 복사에 실패했습니다. OCR 결과는 별도로 확인하고 다시 캡처해 주세요.',generation)

    def paste_image(self):
        if self.closing or not self.isVisible():
            return
        if (self.capture_session is not None or self.settings_dialog is not None
                or self.region_dialog is not None or self.numeric_dialog is not None
                or QApplication.activeModalWidget() is not None):
            return
        if self.busy:
            self.status.setText('인식 작업이 끝난 뒤 이미지를 붙여 넣어 주세요. 현재 작업은 유지됩니다.')
            return
        try:
            image=image_from_clipboard(QApplication.clipboard())
        except ClipboardImageError as exc:
            self.toast_timer.stop()
            self.status.setText(str(exc))
            return
        except Exception:
            self.toast_timer.stop()
            self.status.setText('클립보드 이미지를 가져오지 못했습니다. 다시 복사한 뒤 시도해 주세요. 기존 작업은 유지됩니다.')
            return
        self.start(None,0,image=image,image_name='클립보드 이미지 (메모리)')

    def selection_changed(self, count):
        self.copy_button.setEnabled(count > 0)
        self.preview.setPlainText(self.view.selected_text())
        count_review=sum(needs_review(w) for w in self.view.words)
        selected_review=sum(needs_review(self.view.words[i]) for i in self.view.selected)
        self.review_summary.setText(f'확인 권장 {count_review}개 · 선택 중 {selected_review}개')

    def set_region_mode(self, enabled):
        if enabled:
            self.numeric_button.blockSignals(True)
            self.numeric_button.setChecked(False)
            self.numeric_button.blockSignals(False)
            self.numeric_compare_mode = False
        self.view.set_region_mode(enabled)
        self.refresh_mode_hint()
        self.update_review_navigation()
        if enabled:
            self.status.setText('재인식할 부분을 드래그하세요. 기존 단어를 자르지 않도록 영역을 넓혀 처리하고, 결과를 확인한 뒤 적용합니다. Esc로 취소합니다.')

    def set_numeric_compare_mode(self, enabled):
        if enabled:
            self.region_button.blockSignals(True)
            self.region_button.setChecked(False)
            self.region_button.blockSignals(False)
        self.numeric_compare_mode = enabled
        self.view.set_region_mode(enabled)
        self.refresh_mode_hint()
        self.update_review_navigation()
        if enabled:
            self.status.setText('숫자 문맥의 번호·금액·전화번호·차량번호만 드래그하세요. 영문 코드는 제외하세요. 원본 OCR 결과는 유지됩니다. Esc로 취소합니다.')

    def leave_region_mode(self):
        self.region_button.setChecked(False)
        self.numeric_button.setChecked(False)
        self.numeric_compare_mode = False
        self.view.set_region_mode(False)
        self.refresh_mode_hint()
        self.update_review_navigation()

    def escape_selection(self):
        if self.region_button.isChecked() or self.numeric_button.isChecked():
            self.leave_region_mode()
            self.status.setText('영역 지정을 취소했습니다. 기존 인식 결과는 유지됩니다.')
        else:
            self.view.select([])

    def restore_status(self):
        if not self.busy:
            self.status.setText(f'{len(self.view.words)}개 단어 인식 · {len(self.view.selected)}개 선택' if self.path else '파일을 열어 주세요.')

    def copy_text(self, text):
        if not text:
            return
        self.copy_generation += 1
        self._write_clipboard(text, self.copy_generation, 0)

    def _write_clipboard(self, text, generation, attempt):
        if generation != self.copy_generation or self.closing:
            return
        clipboard = QApplication.clipboard()
        data = protected_mime()
        data.setText(text)
        clipboard.setMimeData(data)
        if clipboard.text() == text:
            self.status.setText(f'✓ 복사했습니다 ({len(text)}자)')
            self.copy_status.emit(self.status.text())
        elif attempt < 3:
            # Windows may briefly hold the clipboard while another consumer
            # processes a previous change. Retry without blocking the UI.
            self.status.setText('클립보드에 복사하고 있습니다…')
            QTimer.singleShot(40, lambda: self._write_clipboard(text, generation, attempt + 1))
            return
        else:
            self.status.setText('클립보드 복사에 실패했습니다. 다시 시도해 주세요.')
            self.copy_status.emit(self.status.text())
        self.toast_timer.start(2500)

    def copy_selection(self):
        self.copy_text(self.view.selected_text())

    def copy_preview_selection(self):
        self.copy_text(self.preview.selected_text() or self.view.selected_text())

    def clear_clipboard(self):
        self.copy_generation += 1
        QApplication.clipboard().clear()
        self.status.setText('클립보드를 비웠습니다. Windows 클립보드 기록·동기화에 남은 항목은 Windows에서 별도로 지워 주세요.')
        self.toast_timer.stop()

    def update_controls(self):
        self.documents.setEnabled(not (self.busy or self.closing or self.capture_session is not None
                                      or self.region_dialog is not None or self.numeric_dialog is not None
                                      or self.settings_dialog is not None))
        self.settings_button.setEnabled(not self.busy and self.capture_session is None and self.region_dialog is None and self.numeric_dialog is None)
        self.open_button.setEnabled(not self.busy and self.capture_session is None and self.settings_dialog is None)
        self.capture_button.setEnabled(not self.busy and self.capture_session is None and self.region_dialog is None and self.numeric_dialog is None and self.settings_dialog is None)
        self.previous.setEnabled(not self.busy and self.current_page > 0)
        self.next.setEnabled(not self.busy and self.current_page + 1 < self.page_count)
        self.page_spin.setEnabled(not self.busy and self.page_count > 1)
        self.retry.setEnabled(not self.busy and self.path is not None)
        self.enhance_button.setEnabled(not self.busy and self.path is not None)
        self.region_button.setEnabled(not self.busy and self.path is not None)
        self.numeric_button.setEnabled(not self.busy and self.path is not None)
        self.undo_button.setEnabled(not self.busy and self.region_undo is not None)
        self.rotate_button.setEnabled(not self.busy and self.path is not None)
        self.cancel.setVisible(self.busy)
        self.update_review_navigation()

    def open_dialog(self):
        if self.busy or self.capture_session is not None or self.settings_dialog is not None:
            return
        path, _ = QFileDialog.getOpenFileName(self, '문서 열기', '', '문서 (*.pdf *.jpg *.jpeg *.png)')
        if path:
            self.start(path, 0)

    def go(self, index):
        if not self.busy and self.path and index != self.current_page and 0 <= index < self.page_count:
            saved = self.page_states.get(index)
            self.start(None, index, file_restore=saved, page_restore=saved is not None)

    def start(self, path, index, enhance=False, rotation=None, image=None, image_name=None, file_restore=None, page_restore=False, file_pages=None):
        if self.busy or self.capture_session is not None or self.region_dialog is not None or self.numeric_dialog is not None or self.settings_dialog is not None:
            return
        if path is not None:
            self.documents.add_paths([path])
        keep_current = path_key(self.path) in self.documents.items
        try:
            if (path is not None or image is not None) and keep_current:
                self.file_states[path_key(self.path)] = FileSessionState(FileViewState.capture(self), dict(self.page_states))
            elif path is None and image is None and self.path and index != self.current_page:
                self.page_states[self.current_page] = FileViewState.capture(self)
        except MemoryError:
            self.toast_timer.stop()
            self.page_spin.blockSignals(True)
            self.page_spin.setValue(self.current_page + 1)
            self.page_spin.blockSignals(False)
            self.status.setText('복원용 메모리가 부족합니다. 목록에서 필요 없는 파일을 제거한 뒤 다시 시도해 주세요. 현재 작업은 유지됩니다.')
            return
        self.pending_file_restore = file_restore
        self.capture_clipboard_generation = None
        self.capture_clipboard_note = ''
        self.pending_file_pages = file_pages
        self.pending_page_restore = page_restore
        self.leave_region_mode()
        self.pending_rotation = rotation is not None
        self.pending_new_file = path is not None or image is not None
        self.pending_restore = None
        angle = 0 if self.pending_new_file else self.page_rotations.get(index,0)
        if file_restore is not None:
            angle = file_restore.rotation
            enhance = file_restore.enhanced
        if rotation is not None:
            angle=rotation
            self.orientation_states[self.rotation]=(tuple(self.view.words),self.region_undo,tuple(self.view.selected))
            self.orientation_originals[self.rotation] = self.original_words
            self.pending_restore=self.orientation_states.get(angle)
        self.busy = True
        self.worker.cancelled.clear()
        self.toast_timer.stop()
        self.status.setText('메모리 결과를 복원하고 있습니다…' if file_restore is not None else '문서를 읽고 인식하고 있습니다… 첫 실행에는 모델 준비 시간이 필요합니다.')
        self.update_controls()
        cached = self.pending_restore[0] if self.pending_restore is not None else None
        if file_restore is not None:
            cached = file_restore.words
        self.request.emit(OCRJob(path,index,enhance,rotation=angle,cached_words=cached,image=image,image_name=image_name,
                                restore_file=file_restore is not None and not page_restore,keep_current=keep_current,
                                restore_page=page_restore))

    def rotate_current(self):
        if not self.busy and self.path and self.region_dialog is None:
            self.start(None,self.current_page,rotation=(self.rotation+1)%4)

    def start_region(self, bounds):
        if self.numeric_compare_mode:
            self.compare_numeric_region(bounds)
            return
        if self.busy or not self.path or self.region_dialog is not None:
            return
        self.region_button.setChecked(False)
        self.busy = True
        self.worker.cancelled.clear()
        self.toast_timer.stop()
        self.status.setText('지정한 영역을 다시 인식하고 있습니다…')
        self.update_controls()
        self.request.emit(OCRJob(None,self.current_page,True,bounds,tuple(self.view.words),self.rotation))

    def compare_numeric_region(self, bounds):
        if self.busy or not self.path or self.region_dialog is not None or self.numeric_dialog is not None:
            return
        self.leave_region_mode()
        rect=QRectF(QPointF(bounds[0],bounds[1]),QPointF(bounds[2],bounds[3])).normalized().intersected(self.view.sceneRect())
        area=QPolygonF(rect)
        indices=[i for i,p in enumerate(self.view.polygons) if p.intersects(area)]
        if not indices:
            self.status.setText('이 영역에는 인식된 단어가 없습니다. 필요하면 먼저 영역 재인식을 사용하세요.')
            return
        if any(not rect.contains(self.view.polygons[i].boundingRect()) for i in indices):
            self.status.setText('단어가 경계에 걸려 있습니다. 숫자 전체가 들어가도록 영역을 조금 넓혀 주세요. 원본은 유지됩니다.')
            return
        original=selection_text([self.view.words[i] for i in indices])
        proposal=propose_numeric_correction(original,numeric_context=True)
        dialog=QDialog(self)
        dialog.setWindowTitle('숫자 영역 원본·보정본 비교')
        dialog.resize(620,410)
        layout=QVBoxLayout(dialog)
        note=QLabel('숫자 문맥으로 지정한 영역에서만 O/o→0, I/l/L→1, S/s→5, B/b→8, Z/z→2 후보를 만듭니다. 전화·차량번호 형식을 먼저 확인하고 4글자 묶음을 보조로 판별합니다. 기존 단어와 더블클릭·Ctrl+C 복사는 원본 그대로입니다.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.numeric_original=QPlainTextEdit(proposal.original)
        self.numeric_corrected=QPlainTextEdit(proposal.corrected)
        for title,editor in [('원본 OCR 결과',self.numeric_original),('숫자 혼동 문자 보정 후보',self.numeric_corrected)]:
            layout.addWidget(QLabel(title))
            editor.setReadOnly(True)
            editor.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
            editor.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            layout.addWidget(editor)
        message=QLabel(proposal.reason)
        message.setWordWrap(True)
        layout.addWidget(message)
        self.numeric_copy_notice=QLabel('')
        self.numeric_copy_notice.setWordWrap(True)
        self.copy_status.connect(self.numeric_copy_notice.setText)
        layout.addWidget(self.numeric_copy_notice)
        buttons=QHBoxLayout()
        self.numeric_copy_original=QPushButton('원본 OCR 결과 복사')
        self.numeric_copy_corrected=QPushButton('보정본 복사')
        self.numeric_copy_corrected.setEnabled(proposal.changes>0)
        def copy_variant(value,label):
            self.copy_text(value)
            message.setText(label+' 복사를 요청했습니다. '+proposal.reason)
        self.numeric_copy_original.clicked.connect(lambda:copy_variant(proposal.original,'원본'))
        self.numeric_copy_corrected.clicked.connect(lambda:copy_variant(proposal.corrected,'보정본'))
        dialog.original_copy_shortcut=QShortcut(QKeySequence('Ctrl+C'),dialog)
        dialog.original_copy_shortcut.activated.connect(lambda:copy_variant(proposal.original,'원본'))
        buttons.addWidget(self.numeric_copy_original)
        buttons.addWidget(self.numeric_copy_corrected)
        close=QPushButton('닫기')
        close.clicked.connect(dialog.reject)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.numeric_dialog=dialog
        def finished(_):
            self.numeric_dialog=None
            self.update_controls()
            dialog.deleteLater()
        dialog.finished.connect(finished)
        dialog.open()
        self.update_controls()

    @Slot(object)
    def region_loaded(self, result):
        self.busy = False
        if self.closing:
            self.stop_worker.emit()
            return
        if self.worker.cancelled.is_set():
            self.status.setText('영역 인식을 취소했습니다. 기존 결과는 유지됩니다.')
            self.update_controls()
            return
        self.update_controls()
        if not result.words:
            self.status.setText('이 영역에서 글자를 읽지 못했습니다. 기존 결과는 유지됩니다. 글자 전체가 들어가도록 영역을 넓혀 다시 시도해 주세요.')
            return
        dialog = RegionComparison(self, tuple(self.view.words), self.original_words, result)
        self.region_dialog = dialog
        self.update_controls()
        def finished(code):
            self.region_dialog = None
            if code == QDialog.DialogCode.Accepted and not self.closing:
                self.region_undo = list(self.view.words)
                merged = merge_region(self.view.words, result)
                self.view.replace_words(merged)
                # Select just the reviewed results for preview and protected copying.
                positions = {(w.text, w.polygon) for w in result.words}
                self.view.select([i for i,w in enumerate(merged) if (w.text,w.polygon) in positions])
                self.status.setText('영역 인식 결과를 적용했습니다. 결과가 좋지 않으면 영역 결과 되돌리기를 누르세요.')
            elif not self.closing:
                self.status.setText('영역 결과 적용을 취소했습니다. 기존 결과는 유지됩니다.')
            self.update_controls()
            dialog.deleteLater()
        dialog.finished.connect(finished)
        if self.isVisible() or not self.tray.available:
            dialog.open()
        else:
            self.status.setText('영역 인식이 끝났습니다. 다시 열기에서 결과를 확인한 뒤 적용하거나 취소하세요.')

    def undo_region(self):
        if self.busy or self.region_undo is None or self.region_dialog is not None:
            return
        self.view.replace_words(self.region_undo)
        self.region_undo = None
        self.status.setText('직전 영역 재인식 적용을 되돌렸습니다.')
        self.update_controls()

    @Slot(object)
    def loaded(self, payload):
        self.busy = False
        if self.closing:
            self.stop_worker.emit()
            return
        image, words, path, count, index, enhanced, rotation = payload
        if self.path != path or self.pending_rotation is False:
            self.orientation_states = {}
            self.orientation_originals = {}
        if self.pending_new_file or self.path != path:
            self.page_rotations = {}
        self.path, self.page_count, self.current_page = path, count, index
        self.rotation = rotation
        self.current_enhanced = enhanced
        self.page_rotations[index] = rotation
        self.rotation_label.setText(f'{rotation*90}°')
        self.region_undo = self.pending_restore[1] if self.pending_restore is not None else None
        restored = self.pending_restore is not None
        self.original_words = self.orientation_originals.get(rotation, tuple(words)) if restored else tuple(words)
        self.view.set_page(image, words)
        if self.pending_restore is not None:
            self.view.select(self.pending_restore[2])
        file_restore = self.pending_file_restore
        if self.pending_new_file:
            self.page_states = dict(self.pending_file_pages or {})
        if file_restore is not None:
            if not self.pending_page_restore:
                self.page_rotations = dict(file_restore.page_rotations)
            self.orientation_states = dict(file_restore.orientations)
            self.original_words = file_restore.original_words
            self.orientation_originals = dict(file_restore.orientation_originals)
            self.region_undo = None if file_restore.undo is None else list(file_restore.undo)
            # Changing the scale can show scrollbars and post a viewport resize.
            # Apply the saved scroll position after Qt settles that geometry.
            self.view.setTransform(file_restore.transform)
        if self.pending_new_file:
            self.file_states.pop(path_key(path), None)
        self.page_states.pop(index, None)
        self.pending_file_restore = None
        self.pending_file_pages = None
        self.pending_page_restore = False
        self.pending_restore = None
        self.file_label.setText(Path(path).name)
        self.file_label.setToolTip(path)
        self.documents.set_active_path(path)
        self.page_spin.blockSignals(True)
        self.page_spin.setRange(1, count)
        self.page_spin.setValue(index + 1)
        self.page_spin.blockSignals(False)
        self.page_label.setText(f'/ {count}쪽')
        mode = '메모리 결과 복원 · ' if file_restore is not None else ('이전 방향 결과 복원 · ' if restored else ('흐린 글자 보정 · ' if enhanced else ''))
        self.status.setText(f'{mode}{len(words)}개 단어 인식 · 더블클릭하거나 드래그해 복사하세요.' if words else f'{mode}인식된 글자가 없습니다. 다른 페이지를 확인하거나 더 선명한 이미지를 열어 주세요.')
        self.status.setText(self.status.text()+self.capture_copy_suffix())
        if file_restore is not None:
            self.busy = True
        self.update_controls()
        if file_restore is not None:
            self.cancel.setEnabled(False)
            QTimer.singleShot(0, lambda: self.finish_file_restore(file_restore))

    def finish_file_restore(self, saved):
        if self.closing:
            self.busy = False
            self.stop_worker.emit()
            return
        saved.restore_view(self.view)
        self.busy = False
        self.cancel.setEnabled(True)
        self.update_controls()

    @Slot(str)
    def failed(self, message):
        self.busy = False
        if self.closing:
            self.stop_worker.emit()
            return
        self.page_spin.blockSignals(True)
        self.page_spin.setValue(self.current_page + 1)
        self.page_spin.blockSignals(False)
        self.status.setText(message+self.capture_copy_suffix())
        self.pending_file_restore = None
        self.pending_file_pages = None
        self.pending_page_restore = False
        self.documents.set_active_path(self.path, select=False)
        self.update_controls()

    def cancel_job(self):
        self.worker.cancelled.set()
        self.status.setText('취소 요청됨 · 현재 인식 계산이 끝나면 결과를 버립니다. 원본은 변경되지 않습니다.')

    def can_open_list_file(self):
        return not (self.busy or self.closing or not self.isVisible()
                    or self.capture_session is not None or self.settings_dialog is not None
                    or self.region_dialog is not None or self.numeric_dialog is not None
                    or QApplication.activeModalWidget() is not None)

    def open_list_file(self, path):
        if not self.can_open_list_file():
            return
        if path_key(path) == path_key(self.path):
            self.documents.set_active_path(self.path)
            self.view.setFocus()
            return
        session = self.file_states.get(path_key(path))
        saved = session.view if session is not None else None
        self.start(path, saved.page if saved is not None else 0, file_restore=saved,
                   file_pages=session.pages if session is not None else None)

    def forget_file_states(self, paths):
        for path in paths:
            self.file_states.pop(path_key(path), None)
            if path_key(path) == path_key(self.path):
                self.page_states.clear()
        self.forget_documents.emit(paths)

    def file_drop_paths(self, event, *, report=False):
        event.ignore()
        if not self.can_open_list_file():
            return None
        if not event.possibleActions() & Qt.DropAction.CopyAction:
            return None
        try:
            return document_paths_from_mime(event.mimeData())
        except FileDropError as exc:
            if report:
                self.toast_timer.stop()
                self.status.setText(str(exc))
            return None

    def dragEnterEvent(self, event):
        if self.file_drop_paths(event) is not None:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        paths = self.file_drop_paths(event, report=True)
        if paths is not None:
            added = self.documents.add_paths(paths)
            if len(paths) == 1:
                self.start(paths[0], 0)
            else:
                self.toast_timer.stop()
                self.status.setText(f'파일 목록에 {added}개 추가 · 총 {len(self.documents.items)}개. 목록에서 열 파일을 고르세요. 현재 문서는 유지됩니다.')
            # Opening is read-only. Never signal a move to the file manager.
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def start_application(self, *, startup=False):
        if startup and self.tray.available:
            self.hide()
            self.tray.notify_background()
        else:
            self.show()

    def reopen_window(self):
        if self.closing or self.exit_requested:
            return
        if self.capture_session is not None:
            return
        self.tray.dismiss_notice()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

        for dialog in (self.settings_dialog,self.numeric_dialog,self.region_dialog):
            if dialog is not None:
                if not dialog.isVisible():
                    dialog.open()
                dialog.raise_()
                dialog.activateWindow()
                break

    def request_exit(self):
        if self.exit_requested:
            return
        self.exit_requested=True
        if self.instance_guard is not None:
            self.instance_guard.stop_accepting()
        self.close()

    def closeEvent(self, event):
        if self.tray.available and not self.exit_requested and not self.closing and not QApplication.instance().isSavingSession():
            # A window close is intentionally reversible. Keep OCR and the
            # registered hotkey alive, including an in-flight recognition job.
            for dialog in (self.settings_dialog,self.numeric_dialog,self.region_dialog):
                if dialog is not None:
                    dialog.reject()
            self.hide()
            self.tray.notify_background()
            event.ignore()
            return
        if self.instance_guard is not None:
            self.instance_guard.stop_accepting()
        self.capture_hotkey.close()
        if not self.thread.isRunning():
            self.tray.close()
            event.accept()
            if self.tray.available:
                QApplication.instance().quit()
            return
        self.closing = True
        self.file_states.clear()
        self.page_states.clear()
        self.pending_file_restore = None
        self.pending_file_pages = None
        self.tray.preparing_exit()
        if self.settings_dialog is not None:
            self.settings_dialog.reject()
        if self.capture_session is not None:
            self.capture_session.finish(None,'')
        if self.numeric_dialog is not None:
            self.numeric_dialog.reject()
        if self.region_dialog is not None:
            self.region_dialog.reject()
        self.centralWidget().setEnabled(False)
        self.status.setText('작업을 정리하고 종료하고 있습니다…')
        self.worker.cancelled.set()
        if not self.busy:
            self.stop_worker.emit()
        event.ignore()

    def finish_close(self):
        self.close()


def run_application(application, *, startup=False, namespace='Main', window_factory=None, observer=None, show_errors=True):
    guard=None
    window=None
    connected=False
    try:
        guard=SingleInstance(namespace)
        if not guard.enter(startup=startup):
            return 0
        window=window_factory() if window_factory is not None else MainWindow()
        guard.attach(window)
        application.aboutToQuit.connect(guard.stop_accepting)
        connected=True
        if observer is not None:
            observer(window,guard)
        window.start_application(startup=startup)
        return application.exec()
    except Exception as exc:
        if window is not None:
            window.request_exit()
            # Keep the lock until the worker has completed its ordinary shutdown.
            while window.thread.isRunning():
                application.processEvents()
                QThread.msleep(10)
        if not isinstance(exc,InstanceError) or not show_errors:
            raise
        if not startup:
            QMessageBox.warning(None,'유니 OCR',str(exc))
        return 1
    finally:
        if guard is not None:
            if connected:
                application.aboutToQuit.disconnect(guard.stop_accepting)
            guard.close()


def main():
    install_offline_guard()
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-proofs','--verify-proofs-reopen'):
        from proof_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-proofs' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-footer','--verify-footer-reopen'):
        from footer_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-footer' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-jl','--verify-jl-reopen'):
        from jl_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-jl' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=='--verify-editor-focus':
        from editor_focus_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-regional','--verify-regional-reopen'):
        from regional_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-regional' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=='--verify-instance-settings':
        from instance_settings_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-sorting','--verify-sorting-reopen'):
        from sorting_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-sorting' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-review-layout','--verify-review-layout-reopen'):
        from review_layout_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-review-layout' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-editor','--verify-editor-reopen'):
        from editor_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-editor' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=='--verify-date-basis':
        from date_basis_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=='--verify-date-sample':
        from date_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-visit','--verify-visit-reopen'):
        from visit_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-visit' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-information','--verify-information-reopen'):
        from information_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-information' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=='--verify-local-samples':
        from sample_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=='--verify-shipping-preview':
        from shipping_preview_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=='--verify-ocr-liveness':
        from ocr_liveness_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-destination-dictionary','--verify-destination-dictionary-reopen'):
        from destination_dictionary_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-destination-dictionary' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-destination','--verify-destination-reopen'):
        from destination_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-destination' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-row-focus','--verify-row-focus-reopen'):
        from focus_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-row-focus' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-rows','--verify-rows-reopen'):
        from row_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-rows' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-classification','--verify-classification-reopen'):
        from classification_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-classification' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-daily','--verify-daily-reopen'):
        from daily_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-daily' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-filter','--verify-filter-reopen'):
        from filter_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-filter' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-calendar','--verify-calendar-reopen'):
        from calendar_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-calendar' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-dispatch','--verify-dispatch-reopen'):
        from dispatch_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-dispatch' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-dictionary','--verify-dictionary-reopen'):
        from dictionary_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-dictionary' else reopen)(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-request','--verify-request-reopen'):
        from request_verification import run,reopen
        sys.exit((run if sys.argv[1]=='--verify-request' else reopen)(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--verify-shipping':
        from shipping_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--verify-layout':
        from layout_verification import run
        sys.exit(run(sys.argv[2]))
    if len(sys.argv) in (4,5) and sys.argv[1] == '--verify-instance':
        from instance_verification import instance_probe
        sys.exit(instance_probe(sys.argv[2],startup=STARTUP_FLAG in sys.argv[4:],launch_id=sys.argv[3]))
    if len(sys.argv) in (3,4) and sys.argv[1] == '--verify-startup':
        from startup_verification import startup_probe
        sys.exit(startup_probe(sys.argv[2],startup=STARTUP_FLAG in sys.argv[3:]))
    if len(sys.argv) == 3 and sys.argv[1] == '--verify-tray':
        from tray_verification import tray_probe
        sys.exit(tray_probe(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--verify-shortcut':
        from shortcut_verification import restart_probe
        sys.exit(restart_probe(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--capture-fixture':
        from capture_verification import fixture_main
        sys.exit(fixture_main(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--verify':
        from verification import run
        sys.exit(run(sys.argv[2]))
    application = QApplication(sys.argv)
    application.setApplicationName('유니 OCR')
    from product_version import DISPLAY_NAME,VERSION
    application.setApplicationDisplayName(DISPLAY_NAME)
    application.setApplicationVersion(VERSION)
    from shipping_app import ShippingWindow
    sys.exit(run_application(application,startup=STARTUP_FLAG in sys.argv[1:],window_factory=ShippingWindow))


if __name__ == '__main__':
    main()
