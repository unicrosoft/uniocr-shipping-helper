"""Reference UI controller. It requests saves, but owns no DB or policies."""
from PySide6.QtCore import Signal, QSignalBlocker, Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QTabBar, QStackedWidget
from uni_ui.design import label, apply_design, Prompt
from .pages import ReferenceList
from .editor import ReferenceEditor

SCREENS = {'N16':('customers','거래처 관리'), 'N17':('products','제품 관리'),
           'N18':('prices','거래처별 단가'), 'N19':('companies','우리 업체'),
           'N20':('customers','거래처 등록'), 'N21':('products','제품 편집')}
UNSAVED_TITLE = '저장하지 않은 변경 사항'
UNSAVED_BODY = '변경 내용을 저장한 뒤 이동할까요?\n계속 편집하거나 ×로 닫으면 입력 내용이 그대로 유지됩니다.'
UNSAVED_ACTIONS = (('계속 편집','continue'),('저장하고 이동','save'))


class ReferenceWorkspace(QWidget):
    screen_changed = Signal(str)

    def __init__(self, ports, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        self.ports = ports; self.current_screen = 'N16'
        self.editor = None; self.editor_index = None; self.dialog = None
        self.editor_return = 'N16'
        self.categories = ('customers','products','prices','companies')
        layout = QVBoxLayout(self); layout.setContentsMargins(32,32,32,24); layout.setSpacing(24)
        self.title = label('거래처 관리','title'); layout.addWidget(self.title)
        layout.addWidget(label('기준정보 UI 단독 검토 · 합성 자료 · 저장은 실행 중 메모리 시연이며 종료 후 유지되지 않습니다.','muted'))
        self.tabs = QTabBar(); self.tabs.setExpanding(False); self.tabs.setDrawBase(False)
        for caption in ('거래처','제품','거래처별 단가','우리 업체'):self.tabs.addTab(caption)
        layout.addWidget(self.tabs)
        self.stack = QStackedWidget(); layout.addWidget(self.stack,1)
        self.pages = {}
        for category in self.categories:
            page = ReferenceList(category,ports)
            page.edit_requested.connect(self.open_editor)
            page.demo_requested.connect(self.show_demo)
            self.pages[category] = page; self.stack.addWidget(page)
        self.notice = label('입력·선택은 현재 시연에만 적용합니다. 실제 출고·수량·마감·회사 설정은 변경하지 않습니다.','muted')
        layout.addWidget(self.notice)
        self.tabs.currentChanged.connect(lambda index:self.show_screen(('N16','N17','N18','N19')[index]))
        apply_design(self)

    @property
    def dirty(self):
        return self.editor is not None and self.editor.dirty

    def request_leave(self, action):
        if self.dialog is not None:return False
        if not self.dirty:action(); return True
        self.prompt(UNSAVED_TITLE,UNSAVED_BODY,UNSAVED_ACTIONS,
                    lambda choice:self.save(action) if choice == 'save' else None)
        return False

    def _sync_tab(self):
        category = SCREENS[self.current_screen][0]
        with QSignalBlocker(self.tabs):self.tabs.setCurrentIndex(self.categories.index(category))

    def show_screen(self, code):
        if code not in SCREENS:raise ValueError('Unknown reference preview screen')
        if self.dialog is not None:self._sync_tab(); return False
        if self.dirty:
            self._sync_tab(); return self.request_leave(lambda:self.show_screen(code))
        self._remove_editor()
        category,title = SCREENS[code]
        self.current_screen = code; self.title.setText(title); self._sync_tab()
        self.stack.setCurrentWidget(self.pages[category])
        if code in ('N20','N21'):
            kind = '거래처 등록' if code == 'N20' else '제품 수정'
            self._build_editor(kind)
            self.title.setText(title)
        self.screen_changed.emit(code); return True

    def open_editor(self, kind):
        if kind not in ('거래처 등록','거래처 수정','장소 등록','제품 등록','제품 수정'):
            raise ValueError('Unknown reference form')
        if self.dialog is not None:return
        if self.dirty:self.request_leave(lambda:self.open_editor(kind)); return
        self._remove_editor()
        category = 'products' if kind.startswith('제품') else 'customers'
        self.editor_return = 'N17' if category == 'products' else 'N16'
        self.current_screen = 'N21' if category == 'products' else 'N20'
        self._sync_tab(); self._build_editor(kind)
        self.title.setText(kind); self.screen_changed.emit(self.current_screen)

    def _build_editor(self, kind):
        category = 'products' if kind.startswith('제품') else 'customers'
        self.editor_return = 'N17' if category == 'products' else 'N16'
        self.editor_index = self.pages[category].selected
        if kind.endswith('등록') and kind != '장소 등록':self.editor_index = None
        if self.editor_index is None and kind.endswith('수정'):
            self.stack.setCurrentWidget(self.pages[category]); return
        self.editor = ReferenceEditor(kind,self.ports.editor_values(kind,self.editor_index))
        self.editor.save_requested.connect(self.save)
        self.editor.cancel_requested.connect(lambda:self.request_leave(self.return_editor))
        self.stack.addWidget(self.editor); self.stack.setCurrentWidget(self.editor)

    def _remove_editor(self):
        if self.editor is not None:
            old = self.editor; self.editor = None
            self.stack.removeWidget(old); old.deleteLater()

    def return_editor(self):
        self.show_screen(self.editor_return)

    def save(self, after=None):
        if self.editor is None or self.dialog is not None:return False
        editor = self.editor
        try:self.ports.save(editor.kind,self.editor_index,editor.values())
        except Exception:
            self.prompt('저장 실패','시연용 저장 오류가 발생했습니다. 오류 원인은 확인되지 않았습니다.\n입력 내용을 유지했으며 다른 화면으로 이동하지 않았습니다.',(('닫기','close'),))
            return False
        editor.accept_saved()
        category = 'products' if editor.kind.startswith('제품') else 'customers'
        self.pages[category].reload()
        if after is not None:after()
        else:self.return_editor()
        return True

    def show_demo(self, title, body):
        self.prompt(title,body+'\n\n이 시제품 안에서만 확인하는 예시입니다. 실제 업무 처리는 하지 않습니다.',(('닫기','close'),))

    def prompt(self, title, body, actions, callback=None):
        if self.dialog is not None:return
        dialog = Prompt(self,title,body,actions); self.dialog = dialog
        def finished(*_):
            choice = dialog.choice; self.dialog = None; dialog.deleteLater()
            if callback is not None:callback(choice)
        dialog.finished.connect(finished); dialog.open()
