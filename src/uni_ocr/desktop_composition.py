"""Explicit assembly, outside the menu and shared libraries.

All repositories and preference locations are supplied by the caller. This layer
neither discovers a user's DB nor changes its format. Pages borrow the repository.
"""
from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import QApplication, QPushButton, QStackedWidget, QToolBar
import _uni_ui_library
from uni_ui.pages import Page, PageSpec
from uni_ui.window import ModuleWindow, WindowEvents
from ocr_runtime import OCRController


class DesktopComposition:
    def __init__(self, *, store=None, settings_store, startup_manager=None,
                 mode='menu', enable_tray=True, journal_path=None, calendar_path=None):
        if mode not in ('menu', 'ocr', 'shipping'):
            raise ValueError('Unknown module mode')
        if mode != 'ocr' and store is None:
            raise ValueError('Shipping repository must be explicitly supplied')
        self.mode = mode
        self.store = store  # Borrowed; the entry point closes its owned DB after shutdown.
        self.shipping = None
        self.journal = None
        self.journal_store = None
        self.journal_path = journal_path
        self.reference = None
        self.reference_hub = None
        self.catalog = None
        self.pallets = None
        self.sales = None
        self.calendar = None
        self.calendar_store = None
        self.calendar_path = calendar_path
        self.drafts = None
        self._exit_prepared = False
        if mode == 'menu':
            from workdori_app import WorkdoriWindow
            self.host = WorkdoriWindow((
                PageSpec('shipping', '출고도우미', self.shipping_page),
                PageSpec('ocr', 'UniOCR', self.ocr_page),
                PageSpec('journal', '업무일지', self.journal_page),
                PageSpec('calendar', '달력', self.calendar_page),
                PageSpec('reference', '기준정보', self.reference_page),
                PageSpec('pallets', 'AJ·KPP', self.pallet_page),
                PageSpec('sales', '판매 실적', self.sales_page),
            ))
        else:
            self.host = ModuleWindow()
            self.host.product_name = '유니 OCR' if mode == 'ocr' else '출고도우미'
        self.previous_quit_mode = QApplication.instance().quitOnLastWindowClosed()
        self.ocr = OCRController(self.host, settings_store, enable_tray=enable_tray,
                                 startup_manager=startup_manager)
        self.backups = None
        try:
            if mode == 'menu':
                from workspace_backup.ui import CommonBackups
                self.backups = CommonBackups(self)
            self.install_pages()
        except Exception:
            self.abort_initialization()
            raise

    def install_pages(self):
        mode = self.mode
        self.host.setWindowTitle(self.host.product_name + ' · 로컬 업무')
        self.host.events = WindowEvents(self.ocr.update_chrome_size, self.handle_close,
            self.ocr.dragEnterEvent, self.ocr.dragMoveEvent, self.ocr.dropEvent)
        self.host.reopen_window = self.ocr.reopen_window
        self.host.request_exit = self.request_exit
        self.ocr.exit_gate = self.prepare_exit
        self.ocr.page_requested.connect(self.reveal_ocr)
        if mode == 'menu':
            self.host.fit_workspace()
            self.backup_button = QPushButton('백업·복원')
            self.backup_button.setAccessibleName('업무돌이 공통 백업·복원')
            self.backup_button.clicked.connect(self.backups.show)
            self.host.footer.layout().insertWidget(1, self.backup_button)
            self.draft_button = QPushButton('임시 작성 목록')
            self.draft_button.setAccessibleName('모든 업무 임시 작성 목록')
            self.draft_button.clicked.connect(self.show_drafts)
            self.host.footer.layout().insertWidget(1,self.draft_button)
            self.backups.changed.connect(self.backup_status_changed)
            self.host.theme_gate = self.may_change_theme
            self.host.theme_changed.connect(self.apply_workspace_theme)
            self.host.menu.current_changed.connect(self.menu_selected)
            self.host.version.setText('업무돌이 ' + (QApplication.instance().applicationVersion() or '개발본') + ' · 로컬')
            self.host.menu.select('shipping')
        elif mode == 'ocr':
            self.host.setCentralWidget(self.ocr.ocr_page)
        else:
            self.stack = QStackedWidget()
            self.stack.addWidget(self.shipping_page().widget)
            self.stack.addWidget(self.ocr.ocr_page)
            self.host.setCentralWidget(self.stack)
            navigation = QToolBar('업무 이동', self.host)
            navigation.setMovable(False)
            navigation.addAction('출고도우미', self.reveal_shipping)
            navigation.addAction('UniOCR', self.reveal_ocr)
            self.host.addToolBar(navigation)
        if mode != 'ocr':
            # An explicit module-to-module link; no business commands in PageMenu.
            self.register_current = QPushButton('이 요청서를 출고로 등록')
            self.register_current.clicked.connect(self.register_current_request)
            self.ocr.tool_panel.add_group('요청서 연결', self.register_current)

    def abort_initialization(self):
        """A failed page factory cannot leave a hidden worker or global hotkey."""
        self.host.events = WindowEvents(close=lambda event: event.accept())
        self.ocr.closing = True
        self.ocr.capture_hotkey.close()
        self.ocr.tray.close()
        self.ocr.worker.cancelled.set()
        if self.backups is not None:self.backups.shutdown()
        self.ocr.stop_worker.emit()
        # No user jobs can have started during page assembly. Use the ordinary
        # worker shutdown, never terminate a thread or close the borrowed DB.
        while self.ocr.thread.isRunning():
            QApplication.processEvents()
            QThread.msleep(5)
        self.host.hide()
        self.host.deleteLater()
        QApplication.instance().setQuitOnLastWindowClosed(self.previous_quit_mode)

    def backup_status_changed(self):
        self.backup_button.setToolTip(self.backups.status)
        self.backup_button.setText('백업 확인 필요' if self.backups.last_failed else '백업·복원')
        if self.backups.last_failed and self.shipping is not None:
            self.shipping.workspace.notice.setText(self.backups.status)

    def ocr_page(self):
        if self.mode == 'menu':
            self.ocr.ocr_page.apply_workspace_theme(self.host.workspace_theme)
            self.ocr.ocr_page.apply_common_design()
        return Page(self.ocr.ocr_page, self.ocr.may_leave)

    def shipping_page(self):
        if self.shipping is None:
            from shipping_page import ShippingPage
            from shipping_ports import ShippingPorts
            from request_document import current_inputs
            self.shipping = ShippingPage(self.store, settings_path=self.ocr.settings_store.path,
                backup_factory=(lambda *_: self.backups) if self.backups is not None else None,drafts_requested=self.show_drafts,
                ports=ShippingPorts(clipboard=self.ocr,
                    current_request=lambda: current_inputs(self.ocr),
                    ocr_busy=lambda: self.ocr.busy, is_closing=lambda: self.ocr.closing,
                    reveal=self.reveal_shipping, request_exit=self.request_exit))
            if self.mode == 'menu':
                self.shipping.apply_workspace_theme(self.host.workspace_theme)
        return Page(self.shipping, self.shipping.may_leave)

    def show_drafts(self):
        if self.mode=='ocr':return
        if self.drafts is None:
            from work_draft_manager import DraftManager
            options={}
            if self.mode=='menu':
                options=dict(journal_owner=self.backups.paths['journal'],calendar_owner=self.backups.paths['calendar'],
                    journal_page=lambda:self.journal_page().widget,calendar_page=lambda:self.calendar_page().widget,
                    navigate=self.host.menu.select)
            self.drafts=DraftManager(self.host,self.store,refresh=self.refresh_draft_views,settings_path=self.ocr.settings_store.path,**options)
        self.drafts.show()

    def refresh_draft_views(self,item):
        if item.kind=='shipment' and self.shipping is not None:self.shipping.workspace.refresh()
        elif item.kind in ('kpp','aj') and self.pallets is not None:self.pallets.reload()
        elif item.family in ('reference','catalog') or item.kind in ('place_form','price_form'):
            if self.reference is not None:self.reference.reload()
            if self.catalog is not None:self.catalog.reload()
            self.refresh_reference_choices()

    def reference_page(self):
        if self.reference is None:
            from reference_ui import ReferencePage
            self.reference = ReferencePage(self.store)
            self.reference.changed.connect(self.refresh_reference_choices)
            from catalog_ui import CatalogPage, ReferenceHub
            self.catalog = CatalogPage(self.store)
            self.reference_hub = ReferenceHub(self.reference, self.catalog)
        return Page(self.reference_hub, self.reference_hub.may_leave)

    def refresh_reference_choices(self):
        # Do not rebuild an editor or replace an in-progress selection.
        if self.sales is not None:self.sales.refresh_companies()
        if self.shipping is not None:
            controls=self.shipping.workspace.inquiry
            if hasattr(controls,'refresh_companies'):controls.refresh_companies()

    def pallet_page(self):
        if self.pallets is None:
            from pallet_ui import PalletPage
            self.pallets=PalletPage(self.store)
        else:self.pallets.reload()
        return Page(self.pallets,self.pallets.may_leave)

    def may_change_theme(self):
        return (QApplication.activeModalWidget() is None and self.ocr.may_leave()
                and (self.shipping is None or self.shipping.may_leave())
                and (self.sales is None or self.sales.may_leave())
                and (self.calendar is None or self.calendar.may_leave()))

    def sales_page(self):
        if self.sales is None:
            from sales_ui import SalesPage
            self.sales=SalesPage(self.store)
        else:self.sales.reload()
        return Page(self.sales,self.sales.may_leave)

    def journal_page(self):
        if self.journal is None:
            from work_journal.store import JournalStore, default_path
            from work_journal.page import JournalPage
            store = JournalStore(self.journal_path if self.journal_path is not None else default_path())
            try:
                page = JournalPage(store)
                page.apply_workspace_theme(self.host.workspace_theme)
                page.apply_common_design()
            except Exception:
                store.close()
                raise
            self.journal_store = store
            self.journal = page
        # Switching tabs keeps drafts in the same widget; only final exit asks.
        return Page(self.journal)

    def close_journal(self):
        if self.journal_store is not None:
            self.journal_store.close()

    def calendar_page(self):
        if self.calendar is None:
            from work_calendar.store import CalendarStore, default_path
            from work_calendar.page import CalendarPage
            store = CalendarStore(self.calendar_path if self.calendar_path is not None else default_path())
            try:
                page = CalendarPage(store)
                page.apply_workspace_theme(self.host.workspace_theme)
                page.apply_common_design()
            except Exception:
                store.close()
                raise
            self.calendar_store, self.calendar = store, page
        return Page(self.calendar, self.calendar.may_leave)

    def close_calendar(self):
        if self.calendar_store is not None:
            self.calendar_store.close()

    def apply_workspace_theme(self, theme):
        self.ocr.ocr_page.apply_workspace_theme(theme)
        if self.shipping is not None:
            self.shipping.apply_workspace_theme(theme)
        if self.journal is not None:
            self.journal.apply_workspace_theme(theme)
        if self.calendar is not None:
            self.calendar.apply_workspace_theme(theme)

    def menu_selected(self, key):
        if key == 'ocr':
            QTimer.singleShot(0, self.ocr.update_chrome_size)

    def reveal_ocr(self):
        if self.mode == 'menu':
            self.host.menu.select('ocr')
        elif self.mode == 'shipping':
            if self.shipping.may_leave():
                self.stack.setCurrentWidget(self.ocr.ocr_page)

    def reveal_shipping(self):
        if self.mode == 'menu':
            self.host.menu.select('shipping')
        elif self.mode == 'shipping' and self.ocr.may_leave():
            self.stack.setCurrentWidget(self.shipping)

    def register_current_request(self):
        self.shipping_page().widget.register_current_request()

    def attach_instance(self, guard):
        guard.attach(self.host)
        self.ocr.instance_guard = guard

    def start(self, *, startup=False):
        self.ocr.start_application(startup=startup)

    def request_exit(self):
        self.ocr.request_exit()

    def prepare_exit(self):
        if self._exit_prepared:
            return True
        if self.drafts is not None and not self.drafts.may_leave():return False
        if self.backups is not None and self.backups.capture_dialog is not None:
            self.backups.stop.set()
            return False  # The cancellable capture must finish before repositories close.
        # Ask before stopping existing shipping workers or backup services.
        if self.reference_hub is not None and not self.reference_hub.may_leave():
            return False
        if self.pallets is not None and not self.pallets.may_leave():
            return False
        if self.sales is not None and not self.sales.may_leave():
            return False
        if self.calendar is not None and not self.calendar.prepare_close():
            return False
        if self.journal is not None and not self.journal.prepare_close():
            return False
        if self.shipping is not None and not self.shipping.prepare_close():
            return False
        self._exit_prepared = True
        return True

    def handle_close(self, event):
        final = (self.ocr.exit_requested or not self.ocr.tray.available
                 or QApplication.instance().isSavingSession())
        if final and not self.prepare_exit():
            event.ignore()
            return
        self.ocr.handle_close(event)
        if event.isAccepted() and self.shipping is not None:
            self.shipping._closing = True
