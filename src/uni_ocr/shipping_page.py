"""Real shipping page/controller, with no OCR MainWindow inheritance or menu import."""
from PySide6.QtCore import Signal, QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QMainWindow
from clipboard_output import TextClipboardMixin
from shipping_controller import ShippingController
from shipping_ports import ShippingPorts, WorkspacePorts
from shipping_ui import ShippingWorkspace
from shipping_sort_settings import SortSettings
from shipping_store import ShippingStore


class ShippingPage(ShippingController, TextClipboardMixin, QWidget):
    _copy_status = Signal(str)

    def __init__(self, store: ShippingStore, *, settings_path, ports=None, parent=None, backup_factory=None,drafts_requested=None):
        super().__init__(parent)
        self.store = store  # Borrowed repository. Opening/closing belongs to composition.
        self.ports = ports or ShippingPorts()
        self._closing = False
        self._copy_generation = 0
        self.request_dialog = None
        self.archive_dialog = None
        self.dictionary_dialog = None
        self.exit_after_request = False
        self.workspace = ShippingWorkspace(store, self, sort_settings=SortSettings(settings_path),
            ports=WorkspacePorts(self, lambda: self.closing, self.ports.reveal), navigation_external=False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.workspace)
        self.status = self.workspace.notice
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.workspace.request_requested.connect(self.open_request_files)
        self.workspace.source_requested.connect(self.open_request_archive)
        self.workspace.review_requested.connect(self.review_registered_request)
        self.workspace.dictionary_requested.connect(self.open_dictionary)
        self.workspace.storage_requested.connect(self.show_storage)
        from backup_ui import BackupController
        self.backups=(backup_factory(self,settings_path) if backup_factory is not None else BackupController(self,settings_path))
        self.workspace.tools_menu.addSeparator()
        self.workspace.tools_menu.addAction('공통 백업·복원' if backup_factory is not None else '일일 백업·복원',self.backups.show)
        self.drafts=None
        self.workspace.tools_menu.addAction('임시 작성 목록',drafts_requested or self.show_drafts)

    def show_drafts(self):
        from work_draft_manager import DraftManager
        if self.drafts is None:self.drafts=DraftManager(self,self.store,refresh=lambda _:self.workspace.refresh(),settings_path=self.workspace.sort_settings.storage.path)
        self.drafts.show()

    @property
    def busy(self):
        return self.ports.ocr_busy()

    def apply_workspace_theme(self, theme):
        """An opt-in page palette; never refresh/query/save business data."""
        from shipping_design import apply_shipping_design
        apply_shipping_design(self.workspace)

    @property
    def closing(self):
        return self._closing or self.ports.is_closing()

    @property
    def copy_generation(self):
        return (self.ports.clipboard.copy_generation if self.ports.clipboard is not None
                else self._copy_generation)

    @copy_generation.setter
    def copy_generation(self, value):
        if self.ports.clipboard is not None:
            self.ports.clipboard.copy_generation = value
        else:
            self._copy_generation = value

    @property
    def copy_pending_generation(self):
        return (getattr(self.ports.clipboard,'copy_pending_generation',None) if self.ports.clipboard is not None
                else getattr(self,'_copy_pending_generation',None))

    @copy_pending_generation.setter
    def copy_pending_generation(self,value):
        if self.ports.clipboard is not None:self.ports.clipboard.copy_pending_generation=value
        else:self._copy_pending_generation=value

    @property
    def copy_status(self):
        return self.ports.clipboard.copy_status if self.ports.clipboard is not None else self._copy_status

    def copy_text(self, text):
        if self.ports.clipboard is not None:
            return self.ports.clipboard.copy_text(text)
        return TextClipboardMixin.copy_text(self, text)

    def current_request_inputs(self):
        from request_document import RequestError
        if self.ports.current_request is None:
            raise RequestError('연결된 OCR 문서가 없습니다. 요청서 파일로 등록해 주세요.')
        return self.ports.current_request()

    def show_page(self, index):
        if index != 0:
            raise ValueError('Shipping page does not control another module')
        self.ports.reveal()
        self.workspace.show_daily()

    def request_exit(self):
        if self.ports.request_exit is not None:
            self.ports.request_exit()
        else:
            self.window().close()

    def may_leave(self):
        return not any(dialog is not None for dialog in self._dialogs())

    def _dialogs(self):
        return (self.workspace.inquiry.active_dialog,getattr(getattr(self,'backups',None),'dialog',None),self.request_dialog, self.archive_dialog, self.dictionary_dialog,
                *(getattr(self.workspace, name, None) for name in
                  ('proof_dialog', 'jl_dialog', 'closing_dialog', 'rules_editor', 'task_confirmation',
                   'trash_dialog', 'dispatch_editor', 'editor')))

    def prepare_close(self):
        """Respect existing unsaved-input prompts and ordinary OCR cancellation."""
        if self.drafts is not None and not self.drafts.may_leave():return False
        if self.request_dialog is not None and getattr(self.request_dialog, 'running', False):
            self.exit_after_request = True
            self.request_dialog.cancel()
            return False
        for dialog in self._dialogs():
            if dialog is None:
                continue
            dialog.reject()
            if dialog.isVisible():
                return False
        self.backups.shutdown()
        return True


class ShippingModuleWindow(QMainWindow):
    """Standalone module harness; the same page can be supplied to PageMenu.

    The supplied repository is borrowed and never implicitly opened or closed.
    Application services (tray/capture/instance) are supplied by a launcher.
    """
    def __init__(self, store, *, settings_path, ports=None):
        super().__init__()
        self.setWindowTitle('출고도우미 · 모듈 단독 실행')
        self.resize(1120, 820)
        self.page = ShippingPage(store, settings_path=settings_path, ports=ports, parent=self)
        self.setCentralWidget(self.page)

    def closeEvent(self, event):
        if not self.page.prepare_close():
            event.ignore()
            return
        self.page._closing = True
        event.accept()
