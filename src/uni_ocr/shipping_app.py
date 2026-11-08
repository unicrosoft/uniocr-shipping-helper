"""3.0 shell: reuse the complete OCR window and lifecycle, with isolated shipping storage."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QStackedWidget, QMessageBox, QFileDialog, QDialog, QApplication

from app import MainWindow
from shipping_store import ShippingStore, ShippingError, default_database_path
from shipping_ui import ShippingWorkspace, plain_label
from product_version import DISPLAY_NAME,VERSION


class ShippingWindow(MainWindow):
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
        brand_box=QWidget();brand_layout=QVBoxLayout(brand_box);brand_layout.setContentsMargins(0,0,0,0);brand_layout.setSpacing(1)
        brand=plain_label('출고도우미');brand.setStyleSheet('font-size:21px;font-weight:700;color:#25282c;')
        brand_layout.addWidget(brand)
        subtitle=plain_label(VERSION+' · 로컬 업무');subtitle.setStyleSheet('font-size:11px;color:#95999f;')
        brand_layout.addWidget(subtitle);navigation.addWidget(brand_box)
        self.shipping_button = QPushButton('일력')
        self.search_button = QPushButton('통합 검색')
        self.ocr_button = QPushButton('UniOCR')
        self.ocr_button.setToolTip('기존 문서 OCR·화면 캡처·원문 선택 및 복사')
        for control in (self.shipping_button,self.search_button,self.ocr_button):control.setObjectName('shellNav')
        self.shipping_button.clicked.connect(lambda: self.show_page(0))
        self.search_button.clicked.connect(self.show_search)
        self.ocr_button.clicked.connect(lambda: self.show_page(1))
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
            if self.store.migration_backup is not None:
                self.workspace.notice.setText('배차 요청·확정 정보 저장을 준비했습니다. 기존 내용은 보존했습니다. 이전 버전용 백업: '+str(self.store.migration_backup))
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
        self.shipping_button.setChecked(shipping and not searching)
        self.search_button.setChecked(searching)
        self.ocr_button.setChecked(not shipping)

    def show_storage(self):
        try:
            path = self.store.path if self.store else (self.database_path or default_database_path())
            QMessageBox.information(self, '출고 데이터 보관',
                '이 PC의 로컬 저장 위치:\n' + str(path) + '\n\n출고·품목·체크리스트·메모·변경 이력을 보관합니다. '
                '검수 후 등록한 요청서 원본과 OCR 결과도 같은 DB에 보관합니다. 도구 메뉴의 백업·백업 복원을 사용하세요.')
        except ShippingError as exc:
            QMessageBox.warning(self, '저장 위치 확인', str(exc))

    def prepare_native_copy(self):
        # A newer input-field Copy supersedes pending OCR/capture writes, even if native copy succeeds.
        self.copy_generation+=1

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

    def can_import_request(self):
        return (self.store is not None and not self.busy and not self.closing and self.request_dialog is None
                and self.archive_dialog is None and self.dictionary_dialog is None and QApplication.activeModalWidget() is None)

    def open_dictionary(self):
        if self.store is None or self.dictionary_dialog is not None or self.closing or QApplication.activeModalWidget() is not None:return
        from dictionary_ui import DictionaryManager
        dialog=DictionaryManager(self.store,self)
        self.dictionary_dialog=dialog
        try:dialog.exec()
        finally:self.dictionary_dialog=None;dialog.deleteLater()

    def open_request_files(self):
        if not self.can_import_request():return
        paths,_=QFileDialog.getOpenFileNames(self,'OCR로 접수할 요청서 선택','', '요청서 (*.pdf *.png *.jpg *.jpeg)')
        if paths:
            from request_document import SourceInput
            self.import_requests(tuple(SourceInput(path=path) for path in paths))

    def register_current_request(self):
        if not self.can_import_request():return
        from request_document import current_inputs,RequestError
        try:inputs=current_inputs(self)
        except RequestError as exc:self.status.setText(str(exc));return
        self.import_requests(inputs)

    def import_requests(self, inputs):
        if not self.can_import_request():return
        from request_review import RecognitionDialog,RequestReview
        recognition=RecognitionDialog(inputs,self)
        self.request_dialog=recognition
        try:accepted=recognition.exec()==QDialog.DialogCode.Accepted
        finally:
            self.request_dialog=None
            recognition.deleteLater()
        if self.exit_after_request:
            self.exit_after_request=False
            self.request_exit()
            return
        if not accepted:
            message=recognition.message or '요청서 등록을 취소했습니다. 기존 출고와 OCR은 유지됩니다.'
            self.status.setText(message)
            if self.workspace:self.workspace.notice.setText(message)
            return
        from request_kind import packet_kind
        mode=packet_kind(recognition.packet)
        if mode!='request':
            try:
                if mode=='manual':
                    review=RequestReview(self.store,recognition.packet,self)
                    review.intro.setText('발주서입니다. 출고로 자동 접수하지 않았습니다. 원문을 보며 필요한 내용을 직접 입력하고 등록하세요.')
                else:
                    from request_review import AttachmentPreview
                    review=AttachmentPreview(recognition.packet,self)
            except (ShippingError,MemoryError,ValueError,TypeError):
                self.workspace.notice.setText('문서 확인 창을 열지 못했습니다. 출고로 등록하지 않았으며 기존 자료는 유지합니다. 다시 시도해 주세요.')
                return
            self.run_request_review(review)
            return
        from request_split import classify_many,registration_evidence
        registrations=()
        try:
            drafts=classify_many(recognition.packet,self.store.dictionary_entries())
            registrations=tuple((draft.record,registration_evidence(recognition.packet,draft)) for draft in drafts)
            companies=self.choose_companies(tuple(draft.record for draft in drafts))
            if companies is None:
                self.workspace.notice.setText('출고 회사 선택을 취소했습니다. 출고를 등록하지 않았으며 기존 자료는 유지합니다.');return
            for draft,company in zip(drafts,companies):draft.record.shipping_company=company
            if len(registrations)>1:saved=self.store.register_requests(registrations,automatic=True)
            else:saved=(self.store.register_request(*registrations[0],automatic=True),)
        except (ShippingError,MemoryError,ValueError,TypeError) as exc:
            # Keep recognized pages in the existing auxiliary form for retry/cancel.
            try:
                if len(registrations)!=1:
                    from request_batch import BatchRetry
                    review=BatchRetry(self,recognition.packet,registrations,str(exc) if isinstance(exc,ShippingError) else '접수 저장에 실패했습니다.')
                else:
                    review=RequestReview(self.store,recognition.packet,self,automatic=True)
                    review.shipping_company.setCurrentIndex(review.shipping_company.findData(registrations[0][0].shipping_company))
            except (ShippingError,MemoryError,ValueError,TypeError):
                self.workspace.notice.setText('요청서를 접수하지 못했습니다. 기존 자료는 유지됩니다. 저장 공간과 요청서를 확인한 뒤 다시 시도해 주세요.')
                return
            if len(registrations)==1:
                review.error.setText(str(exc) if isinstance(exc,ShippingError) else '접수 저장에 실패했습니다. 기존 자료는 유지됩니다.')
                review.save_button.setText('접수 저장 다시 시도')
                review.intro.setText('자동 접수 저장에 실패했습니다. 인식한 내용은 이 창에 유지됩니다. 다시 저장하거나 취소할 수 있습니다.')
        else:
            self.reveal_intakes(saved)
            return
        self.run_request_review(review)

    def choose_companies(self,records):
        from jl_ui import CompanySelection
        dialog=CompanySelection(records,self);self.request_dialog=dialog
        try:return dialog.selected if dialog.exec()==QDialog.DialogCode.Accepted else None
        finally:self.request_dialog=None;dialog.deleteLater()

    def run_request_review(self,review):
        self.request_dialog=review
        try:
            if review.exec()==QDialog.DialogCode.Accepted and review.saved is not None:
                self.reveal_intakes(review.saved if isinstance(review.saved,tuple) else (review.saved,))
        finally:
            self.request_dialog=None
            review.deleteLater()

    def reveal_intakes(self,records):
        self.reveal_intake(records[0])
        if len(records)>1:
            self.workspace.notice.setText(f'표의 출고 {len(records)}건을 각각 미검토로 접수했습니다. 합계 행은 제외했고 원본은 각 건에 보관했습니다. 연도 없는 일정은 원문과 대조해 주세요.')

    def reveal_intake(self,record):
        self.show_page(0)
        try:
            filtered=self.workspace.focus_registered(record)
            self.workspace.notice.setText('요청서와 OCR을 저장했습니다. 미검토 항목은 나중에 수정하고 체크리스트는 지금 관리할 수 있습니다.'+
                (' 등록 건을 표시하려고 배차 준비 필터를 해제했습니다.' if filtered else ''))
        except ShippingError as exc:self.workspace.notice.setText(str(exc)+' 저장한 출고는 통합 검색의 전체 기간에서 찾을 수 있습니다.')

    def review_registered_request(self,identifier):
        if not self.can_import_request():return
        from request_review import RequestReview
        try:
            archive=self.store.request_evidence(identifier)
            if archive is None:return
            review=RequestReview(self.store,archive['packet'],self,record=self.store.get(identifier),archive=archive)
        except (ShippingError,ValueError,TypeError,MemoryError):
            self.workspace.notice.setText('요청서 검토 창을 열지 못했습니다. 기존 자료는 유지됩니다. 원본 요청서나 정상 백업을 확인해 주세요.')
            return
        self.request_dialog=review
        try:
            if review.exec()==QDialog.DialogCode.Accepted:
                self.show_page(0)
                self.workspace.focus_registered(review.saved)
                self.workspace.notice.setText('검토 내용을 저장했습니다. 일력에서 업무를 계속 관리하세요. 원본과 최초 자동 분류는 보존했습니다.')
        except ShippingError as exc:self.workspace.notice.setText(str(exc))
        finally:self.request_dialog=None;review.deleteLater()

    def open_request_archive(self, identifier):
        if self.store is None or self.archive_dialog is not None or self.request_dialog is not None:return
        from request_review import ArchiveViewer
        try:
            archive=self.store.request_evidence(identifier)
            if archive is None:return
            viewer=ArchiveViewer(archive,self)
        except ShippingError as exc:
            self.workspace.notice.setText(str(exc));return
        self.archive_dialog=viewer
        try:viewer.exec()
        finally:
            self.archive_dialog=None
            viewer.deleteLater()
