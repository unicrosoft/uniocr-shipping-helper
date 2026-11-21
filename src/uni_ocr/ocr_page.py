"""Actual UniOCR page UI; commands are injected, no app/window/store import."""
from typing import Protocol
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,
    QSpinBox,QCheckBox,QSplitter,QSizePolicy)
from ui_layout import ElidingLabel, ToolPanel
from document_list import DocumentList
from preview_text import PreviewText
from ocr_view import PageView


class OCRCommands(Protocol):
    current_page: int
    def begin_capture(self, *args, **kwargs): ...
    def cancel_job(self, *args, **kwargs): ...
    def clear_clipboard(self, *args, **kwargs): ...
    def copy_preview_selection(self, *args, **kwargs): ...
    def copy_selection(self, *args, **kwargs): ...
    def copy_text(self, *args, **kwargs): ...
    def forget_file_states(self, *args, **kwargs): ...
    def go(self, *args, **kwargs): ...
    def navigate_review(self, *args, **kwargs): ...
    def open_dialog(self, *args, **kwargs): ...
    def open_list_file(self, *args, **kwargs): ...
    def open_settings(self, *args, **kwargs): ...
    def refresh_mode_hint(self, *args, **kwargs): ...
    def rotate_current(self, *args, **kwargs): ...
    def set_numeric_compare_mode(self, *args, **kwargs): ...
    def set_region_mode(self, *args, **kwargs): ...
    def start(self, *args, **kwargs): ...
    def undo_region(self, *args, **kwargs): ...
    def selection_changed(self, *args, **kwargs): ...
    def start_region(self, *args, **kwargs): ...
    def update_review_navigation(self, *args, **kwargs): ...


class OCRPage(QWidget):
    """Same page can be composed in a standalone window or a menu host.

    The owner supplies commands and owns recognition jobs/window lifecycle.
    No external services are started by constructing this QWidget.
    """
    CONTROL_NAMES = ('settings_button', 'tool_panel', 'open_button', 'capture_button', 'previous', 'page_spin', 'page_label', 'next', 'retry', 'view', 'zoom_out', 'zoom_in', 'fit_button', 'zoom_label', 'file_label', 'review_toggle', 'enhance_button', 'region_button', 'numeric_button', 'undo_button', 'rotate_button', 'rotation_label', 'review_previous', 'review_next', 'review_position_label', 'review_summary', 'hint', 'documents', 'document_splitter', 'preview', 'status', 'cancel', 'copy_button')

    def __init__(self, commands: OCRCommands, parent=None):
        super().__init__(parent)
        self.commands = commands
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 8)
        layout.setSpacing(5)
        header = QHBoxLayout()
        title = QLabel('유니 OCR')
        self.title_label = title
        title.setStyleSheet('font-size: 23px; font-weight: 700; color: #172554;')
        header.addWidget(title)
        header.addStretch()
        privacy = QLabel('● 로컬 처리 · 문서 외부 전송 없음')
        self.privacy_label = privacy
        privacy.setStyleSheet('color: #147d55;')
        header.addWidget(privacy)
        self.settings_button=QPushButton('설정')
        self.settings_button.clicked.connect(commands.open_settings)
        header.addWidget(self.settings_button)
        layout.addLayout(header)
        self.tool_panel = ToolPanel()
        self.open_button = QPushButton('파일 열기…')
        self.open_button.clicked.connect(commands.open_dialog)
        self.capture_button = QPushButton('화면 캡처')
        self.capture_button.clicked.connect(commands.begin_capture)
        self.previous = QPushButton('◀ 이전')
        self.previous.clicked.connect(lambda: commands.go(commands.current_page - 1))
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, 1)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.setAccessibleName('PDF 페이지 번호')
        self.page_spin.valueChanged.connect(lambda value: commands.go(value - 1))
        self.page_label = QLabel('/ 0쪽')
        self.next = QPushButton('다음 ▶')
        self.next.clicked.connect(lambda: commands.go(commands.current_page + 1))
        self.retry = QPushButton('다시 인식')
        self.retry.setToolTip('보정하지 않은 기본 방식으로 현재 페이지를 다시 인식합니다.')
        self.retry.clicked.connect(lambda: commands.start(None, commands.current_page))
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
        self.enhance_button.clicked.connect(lambda: commands.start(None, commands.current_page, enhance=True))
        self.region_button = QPushButton('영역 지정 재인식')
        self.region_button.setCheckable(True)
        self.region_button.toggled.connect(commands.set_region_mode)
        self.numeric_button = QPushButton('숫자 혼동 문자 비교')
        self.numeric_button.setCheckable(True)
        self.numeric_button.setToolTip('번호·금액·전화번호·일반형 차량번호만 드래그하세요. O/o→0, I/l/L→1, S/s→5, B/b→8, Z/z→2 후보와 판단 근거를 비교하고 별도로 복사합니다. 영문 코드에는 사용하지 마세요.')
        self.numeric_button.toggled.connect(commands.set_numeric_compare_mode)
        self.undo_button = QPushButton('영역 결과 되돌리기')
        self.undo_button.clicked.connect(commands.undo_region)
        self.rotate_button = QPushButton('↻ 90° 회전')
        self.rotate_button.setToolTip('현재 페이지만 시계 방향으로 돌려 다시 읽습니다. 원본은 저장하지 않습니다. 현재 페이지에서 이전 방향으로 돌아가면 그 방향의 인식·영역 결과를 복원합니다.')
        self.rotate_button.clicked.connect(commands.rotate_current)
        self.rotation_label = QLabel('0°')
        self.review_previous = QPushButton('◀ 이전 단어')
        self.review_previous.clicked.connect(lambda: commands.navigate_review(-1))
        self.review_next = QPushButton('다음 단어 ▶')
        self.review_next.clicked.connect(lambda: commands.navigate_review(1))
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
        self.tool_panel.verticalScrollBar().rangeChanged.connect(lambda low, high: commands.refresh_mode_hint())
        layout.addWidget(self.hint)
        self.documents = DocumentList()
        self.documents.open_requested.connect(commands.open_list_file)
        self.documents.paths_removed.connect(commands.forget_file_states)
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
        self.preview = PreviewText(commands.copy_text, commands.copy_selection)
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
        self.cancel.clicked.connect(commands.cancel_job)
        self.cancel.hide()
        preview_header.addWidget(self.cancel)
        self.copy_button = QPushButton('선택 복사')
        self.copy_button.clicked.connect(commands.copy_preview_selection)
        self.copy_button.setEnabled(False)
        preview_header.addWidget(self.copy_button)
        clear = QPushButton('클립보드 비우기')
        clear.clicked.connect(commands.clear_clipboard)
        preview_header.addWidget(clear)
        layout.addLayout(preview_header)
        layout.addWidget(self.preview)
        layout.addWidget(self.status)

        self.view.copy_requested.connect(commands.copy_text)
        self.view.selection_changed.connect(commands.selection_changed)
        self.view.region_selected.connect(commands.start_region)
        self.view.review_changed.connect(commands.update_review_navigation)

    def apply_workspace_theme(self, theme):
        """Optional presentation only; no image/word/selection rebuild."""
        if self.property('commonOCRDesign'):
            self.apply_common_design();return
        from PySide6.QtGui import QColor
        from uni_ui.theme import ocr_window_style, controls_style
        self.setPalette(theme.palette())
        self.tool_panel.content.setObjectName('ocrToolContent')
        self.open_button.setObjectName('workspacePrimary')
        self.setStyleSheet(ocr_window_style(theme.controls) + controls_style(theme.controls) + theme.content_style() +
            f'QFrame#toolGroup {{background:{theme.surface};border-color:{theme.border};}} '
            f'QLabel#toolGroupTitle {{color:{theme.muted};}} '
            f'QWidget#ocrToolContent {{background:{theme.background};}} '
            f'QPlainTextEdit, QListWidget, QSpinBox {{background:{theme.surface};color:{theme.text};'
            f'selection-background-color:{theme.accent};selection-color:#10244B;}} '
            f'QListWidget::item:selected {{background:{theme.bar};color:{theme.text};}} '
            f'QSpinBox:disabled {{color:{theme.muted};background:{theme.bar};}}')
        self.preview.setPalette(theme.palette())
        # The compact 36px preview must still fit one full line and the
        # QTextDocument margins; large editor padding would clip original text.
        self.preview.setStyleSheet('padding:2px 6px;')
        self.documents.list.setPalette(theme.palette())
        self.tool_panel.viewport().setPalette(theme.palette())
        self.title_label.setStyleSheet(f'font-size:25px;font-weight:700;color:{theme.text};')
        self.privacy_label.setStyleSheet('color:#84D7B1;' if theme.name == 'dark' else 'color:#147d55;')
        self.view.setBackgroundBrush(QColor(theme.bar))

    def apply_common_design(self):
        from ocr_review_design import apply_page
        apply_page(self)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.property('commonOCRDesign'):
            from ocr_review_design import fit_page
            fit_page(self)

    def expose_legacy_controls(self, controller):
        """Compatibility bridge for existing controllers/tests, not another UI copy."""
        for name in self.CONTROL_NAMES:
            setattr(controller, name, getattr(self, name))
