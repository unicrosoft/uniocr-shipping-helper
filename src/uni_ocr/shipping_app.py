"""3.0 shell: reuse the complete OCR window and lifecycle, with isolated shipping storage."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QStackedWidget, QMessageBox, QFileDialog, QDialog, QApplication

from app import MainWindow
from shipping_controller import ShippingController
from shipping_store import ShippingStore, ShippingError, default_database_path
from shipping_ui import ShippingWorkspace, plain_label
from product_version import DISPLAY_NAME,VERSION


class ShippingWindow(ShippingController, MainWindow):
    product_name = DISPLAY_NAME

    def __init__(self, settings_store=None, *, store=None, database_path=None, enable_tray=True, startup_manager=None):
        super().__init__(settings_store, enable_tray=enable_tray, startup_manager=startup_manager)
        self.setWindowTitle(DISPLAY_NAME+' · 일력 업무형')
        self.setMinimumSize(640, 480)
        self.store = store
        self.database_path = database_path
        self.workspace = None
        self.request_dialog=None
        self.archive_dialog=None
        self.dictionary_dialog=None
        self.exit_after_request=False
        self.ocr_page = self.takeCentralWidget()
        self.register_current_button=QPushButton('이 요청서를 출고로 등록')
        self.register_current_button.clicked.connect(self.register_current_request)
        self.tool_panel.add_group('요청서 연결',self.register_current_button)
        shell = QWidget()
        shell.setObjectName('shippingShell')
        shell.setStyleSheet('QWidget#shippingShell {background:white;} QPushButton:checked {background:#f1f2f3;color:#34373c;border:1px solid #e0e2e5;border-radius:7px;} QPushButton#shellNav {border:0;background:transparent;padding:4px 7px;color:#777d84;} QPushButton#shellNav:checked {color:#25282c;font-weight:600;}')
        layout = QVBoxLayout(shell)
        layout.setContentsMargins(10, 8, 10, 4)
        navigation = QHBoxLayout()
        self.navigation_layout=navigation
        brand_box=QWidget();brand_layout=QVBoxLayout(brand_box);brand_layout.setContentsMargins(0,0,0,0);brand_layout.setSpacing(1)
        brand=plain_label('출고도우미');brand.setStyleSheet('font-size:21px;font-weight:700;color:#25282c;')
        brand_layout.addWidget(brand)
        subtitle=plain_label(VERSION+' · 로컬 업무');subtitle.setStyleSheet('font-size:11px;color:#95999f;')
        brand_layout.addWidget(subtitle);navigation.addWidget(brand_box)
        self.shipping_button = QPushButton('일력')
        self.search_button = QPushButton('통합 조회')
        self.ocr_button = QPushButton('UniOCR')
        self.ocr_button.setToolTip('기존 문서 OCR·화면 캡처·원문 선택 및 복사')
        for control in (self.shipping_button,self.search_button,self.ocr_button):control.setObjectName('shellNav')
        self.ocr_button.clicked.connect(lambda: self.show_page(1))
        # If storage could not open, no workspace navigation exists yet.
        self.shipping_button.clicked.connect(lambda: self.show_page(0) if self.workspace is None else None)
        navigation.addWidget(self.shipping_button)
        navigation.addWidget(self.search_button)
        navigation.addWidget(self.ocr_button)
        navigation.addStretch()
        self.shipping_settings_button=QPushButton('설정')
        self.shipping_settings_button.clicked.connect(self.open_settings)
        navigation.addWidget(self.shipping_settings_button)
        local_badge=plain_label('로컬');local_badge.setStyleSheet('font-size:11px;color:#666c73;background:#f4f4f5;padding:3px 7px;border-radius:8px;')
        local_badge.setToolTip('문서·OCR·출고 자료를 이 PC에서 처리합니다.');navigation.addWidget(local_badge,0,Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(navigation)
        self.pages = QStackedWidget()
        self.shipping_page = QWidget()
        self.shipping_layout = QVBoxLayout(self.shipping_page)
        self.shipping_layout.setContentsMargins(0, 0, 0, 0)
        self.pages.addWidget(self.shipping_page)
        self.pages.addWidget(self.ocr_page)
        layout.addWidget(self.pages)
        self.setCentralWidget(shell)
        # Text editing in shipping must keep native Ctrl+C/Ctrl+V/Ctrl+O/Esc semantics.
        # Scope the existing OCR shortcuts to the intact OCR page and its descendants.
        for shortcut in self.shortcuts:
            shortcut.setParent(self.ocr_page)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.initialize_shipping()
        for control in (self.shipping_button,self.search_button,self.ocr_button):control.setCheckable(True)
        self.show_page(0)
        self.update_controls()

    def initialize_shipping(self):
        self.storage_error_button=None
        try:
            if self.store is None:
                self.store = ShippingStore(self.database_path)
            from shipping_sort_settings import SortSettings
            self.workspace = ShippingWorkspace(self.store, self.shipping_page,sort_settings=SortSettings(self.settings_store.path))
            self.navigation_layout.removeWidget(self.shipping_button);self.navigation_layout.removeWidget(self.search_button)
            previous=getattr(self,'inquiry_navigation',None)
            if previous is not None:self.navigation_layout.removeWidget(previous);previous.hide();previous.deleteLater()
            self.inquiry_navigation=self.workspace.inquiry_navigation
            self.navigation_layout.insertWidget(1,self.inquiry_navigation,1)
            if self.store.migration_backup is not None:
                self.workspace.notice.setText('배송·수령 완료 기록을 위한 저장 형식을 준비했습니다. 기존 내용은 보존했습니다. 이전 버전용 백업: '+str(self.store.migration_backup))
            while self.shipping_layout.count():
                item = self.shipping_layout.takeAt(0)
                if item.widget(): item.widget().deleteLater()
            self.shipping_layout.addWidget(self.workspace)
            self.workspace.mode_changed.connect(lambda _:self.update_navigation())
            self.workspace.request_requested.connect(self.open_request_files)
            self.workspace.source_requested.connect(self.open_request_archive)
            self.workspace.review_requested.connect(self.review_registered_request)
            self.workspace.dictionary_requested.connect(self.open_dictionary)
            self.workspace.storage_requested.connect(self.show_storage)
            self.search_button.setEnabled(True)
        except ShippingError as exc:
            self.search_button.setEnabled(False)
            message = plain_label(str(exc) + '\n출고 데이터를 초기화하지 않았습니다. 문서 OCR은 계속 사용할 수 있습니다.')
            self.shipping_layout.addWidget(message)
            retry = QPushButton('출고 데이터 다시 열기')
            retry.clicked.connect(self.retry_shipping)
            self.shipping_layout.addWidget(retry)
            self.storage_error_button=QPushButton('저장 위치 확인')
            self.storage_error_button.clicked.connect(self.show_storage)
            self.shipping_layout.addWidget(self.storage_error_button)

    def retry_shipping(self):
        while self.shipping_layout.count():
            item = self.shipping_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.initialize_shipping()
        self.update_controls()

    def show_page(self, index):
        self.pages.setCurrentIndex(index)
        if index==0 and self.workspace is not None:self.workspace.show_daily()
        self.update_navigation()

    def show_search(self):
        if self.workspace is not None:
            self.pages.setCurrentIndex(0)
            self.workspace.show_search()
            self.update_navigation()

    def update_navigation(self):
        shipping=self.pages.currentIndex()==0
        searching=shipping and self.workspace is not None and self.workspace.mode=='search'
        if self.workspace is not None:
            self.workspace.inquiry_group.setExclusive(False)
            for key,control in self.workspace.inquiry_buttons.items():
                control.setChecked(shipping and key==(self.workspace.inquiry.view if searching else 'day'))
            self.workspace.inquiry_group.setExclusive(True)
        self.ocr_button.setChecked(not shipping)



    def start(self, *args, **kwargs):
        if hasattr(self, 'pages'):
            self.show_page(1)
        return super().start(*args, **kwargs)

    def dropEvent(self, event):
        super().dropEvent(event)
        if event.isAccepted():
            self.show_page(1)

    def capture_completed(self, image, message):
        super().capture_completed(image, message)
        if (image is None and not self.closing and self.pages.currentIndex() == 0
                and self.workspace is not None and message):
            self.workspace.notice.setText(message)

    def request_exit(self):
        if self.workspace is not None and getattr(self.workspace,'closing_dialog',None) is not None:
            self.workspace.closing_dialog.reject()
            if self.workspace.closing_dialog.isVisible():return
        if self.workspace is not None and getattr(self.workspace,'proof_dialog',None) is not None:
            self.workspace.proof_dialog.reject()
            if self.workspace.proof_dialog.isVisible():return
        if self.workspace is not None and getattr(self.workspace,'jl_dialog',None) is not None:
            self.workspace.jl_dialog.reject()
            if self.workspace.jl_dialog.isVisible():return
        if self.workspace is not None and self.workspace.rules_editor is not None:
            self.workspace.rules_editor.reject()
            if self.workspace.rules_editor.isVisible():return
        if self.workspace is not None and getattr(self.workspace,'task_confirmation',None) is not None:
            self.workspace.task_confirmation.reject()
        if self.workspace is not None and self.workspace.trash_dialog is not None:self.workspace.trash_dialog.reject()
        if self.workspace is not None and self.workspace.dispatch_editor is not None:
            self.workspace.dispatch_editor.reject()
            if self.workspace.dispatch_editor.isVisible():return
        if self.dictionary_dialog is not None:
            self.dictionary_dialog.reject()
            if self.dictionary_dialog.isVisible():return
        if self.request_dialog is not None:
            from request_review import RecognitionDialog
            if isinstance(self.request_dialog,RecognitionDialog) and self.request_dialog.running:
                self.exit_after_request=True
                self.request_dialog.cancel()
                return
            self.request_dialog.reject()
            if self.request_dialog.isVisible():return
        if self.archive_dialog is not None:self.archive_dialog.reject()
        if self.workspace is not None and self.workspace.editor is not None:
            self.workspace.editor.reject()
            if self.workspace.editor.isVisible():
                return
        super().request_exit()

    def closeEvent(self, event):
        workspace=getattr(self,'workspace',None)
        if workspace is not None and getattr(workspace,'closing_dialog',None) is not None:
            workspace.closing_dialog.reject()
            if workspace.closing_dialog.isVisible():event.ignore();return
        if workspace is not None and getattr(workspace,'proof_dialog',None) is not None:
            workspace.proof_dialog.reject()
            if workspace.proof_dialog.isVisible():event.ignore();return
        if workspace is not None and getattr(workspace,'jl_dialog',None) is not None:
            workspace.jl_dialog.reject()
            if workspace.jl_dialog.isVisible():event.ignore();return
        if workspace is not None and workspace.rules_editor is not None:
            workspace.rules_editor.reject()
            if workspace.rules_editor.isVisible():event.ignore();return
        dialog=getattr(self,'request_dialog',None)
        if dialog is not None and getattr(dialog,'running',False) and (self.exit_requested or not self.tray.available):
            self.exit_after_request=True
            dialog.cancel()
            event.ignore()
            return
        super().closeEvent(event)
        if event.isAccepted() and hasattr(self, 'store') and self.store is not None:
            self.store.close()

    def open_settings(self):
        super().open_settings()
        dialog=self.settings_dialog
        if dialog is None or self.workspace is None or getattr(dialog,'dispatch_rules_button',None) is not None:return
        dialog.dispatch_rules_button=QPushButton('배차 권장 규칙…',dialog)
        dialog.dispatch_rules_button.clicked.connect(lambda:self.workspace.open_dispatch_rules(dialog))
        dialog.layout().insertWidget(dialog.layout().count()-1,dialog.dispatch_rules_button)

    def update_controls(self):
        super().update_controls()
        if hasattr(self,'register_current_button'):
            self.register_current_button.setEnabled(self.store is not None and self.path is not None and not self.busy and not self.closing)
