"""AJ/KPP navigation and explicit confirmations; no business persistence."""
from PySide6.QtCore import Signal,QSignalBlocker,Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTabBar,QStackedWidget
from uni_ui.design import label,apply_design,Prompt
from .pages import AJList,KPPPage
from .editor import AJEditor

SCREENS={'N08':'AJ 전표 목록','N09':'AJ 전표 등록','N10':'KPP 관리'}
UNSAVED_TITLE='저장하지 않은 변경 사항'
UNSAVED_BODY='변경 내용을 저장한 뒤 이동할까요?\n계속 편집하거나 ×로 닫으면 입력 내용이 그대로 유지됩니다.'
UNSAVED_ACTIONS=(('계속 편집','continue'),('저장하고 이동','save'))
SAVE_TITLE='AJ 파레트 전표 저장'
SAVE_BODY='입력한 정보로 AJ 파레트 전표를 저장하시겠습니까?\n전표 저장은 실제 출고 확정이 아닙니다.'
SAVE_ACTIONS=(('취소','cancel'),('저장','save'))
FAIL_BODY='시연용 저장 오류가 발생했습니다. 오류 원인은 확인되지 않았습니다.\n입력 내용을 유지했으며 다른 화면으로 이동하지 않았습니다.'


class PalletWorkspace(QWidget):
    screen_changed=Signal(str)

    def __init__(self,ports,parent=None):
        super().__init__(parent);self.ports=ports;self.current_screen='N08';self.editor=None;self.editor_index=None;self.dialog=None
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        layout=QVBoxLayout(self);layout.setContentsMargins(32,32,32,24);layout.setSpacing(24)
        self.title=label(SCREENS['N08'],'title');layout.addWidget(self.title)
        layout.addWidget(label('AJ·KPP UI 단독 검토 · 합성 자료 · 저장은 실행 중 메모리 시연이며 종료 후 유지되지 않습니다.','muted'))
        self.tabs=QTabBar();self.tabs.setExpanding(False);self.tabs.setDrawBase(False)
        for caption in ('AJ 전표','KPP 잔량·이동'):self.tabs.addTab(caption)
        layout.addWidget(self.tabs);self.stack=QStackedWidget();layout.addWidget(self.stack,1)
        self.aj=AJList(ports);self.kpp=KPPPage(ports)
        self.stack.addWidget(self.aj);self.stack.addWidget(self.kpp)
        self.notice=label('입력·선택은 현재 시연에만 적용합니다. 실제 출고·수량·마감은 변경하지 않습니다.','muted');layout.addWidget(self.notice)
        self.aj.edit_requested.connect(self.open_editor);self.aj.review_requested.connect(self.review)
        for page in (self.aj,self.kpp):page.demo_requested.connect(self.show_demo)
        self.tabs.currentChanged.connect(lambda index:self.show_screen('N08' if index==0 else 'N10'))
        apply_design(self)

    @property
    def dirty(self):return self.editor is not None and self.editor.dirty

    def sync_tab(self):
        with QSignalBlocker(self.tabs):self.tabs.setCurrentIndex(1 if self.current_screen=='N10' else 0)

    def request_leave(self,action):
        if self.dialog is not None:return False
        if not self.dirty:action();return True
        self.prompt(UNSAVED_TITLE,UNSAVED_BODY,UNSAVED_ACTIONS,
            lambda choice:self.request_save(action) if choice=='save' else None)
        return False

    def show_screen(self,code):
        if code not in SCREENS:raise ValueError('Unknown pallet UI screen')
        if self.dialog is not None:self.sync_tab();return False
        if self.dirty:
            self.sync_tab();return self.request_leave(lambda:self.show_screen(code))
        self.remove_editor();self.current_screen=code;self.title.setText(SCREENS[code]);self.sync_tab()
        self.stack.setCurrentWidget(self.kpp if code=='N10' else self.aj)
        if code=='N09':self.open_editor(True)
        else:self.screen_changed.emit(code)
        return True

    def remove_editor(self):
        if self.editor is not None:
            old=self.editor;self.editor=None;self.stack.removeWidget(old);old.hide();old.deleteLater()

    def open_editor(self,is_new):
        if self.dialog is not None:return
        if self.dirty:self.request_leave(lambda:self.open_editor(is_new));return
        index=None if is_new else self.aj.selected
        if not is_new and index is None:return
        values=self.ports.editor_values(index)
        self.remove_editor();self.editor_index=index;self.editor=AJEditor(values)
        self.editor.save_requested.connect(self.request_save)
        self.editor.cancel_requested.connect(lambda:self.request_leave(lambda:self.show_screen('N08')))
        self.editor.demo_requested.connect(self.show_demo)
        self.stack.addWidget(self.editor);self.stack.setCurrentWidget(self.editor)
        self.current_screen='N09';self.title.setText('AJ 전표 등록' if is_new else 'AJ 전표 수정');self.sync_tab();self.screen_changed.emit('N09')

    def request_save(self,after=None):
        if self.editor is None or self.dialog is not None:return False
        missing=self.editor.validate()
        if missing:
            text=(missing[0]+' 항목이 입력되지 않아 저장할 수 없습니다.' if len(missing)==1 else '필수 항목이 입력되지 않아 저장할 수 없습니다.\n누락 항목: '+', '.join(missing))
            def focus(*_):
                if self.editor is not None:self.editor.inputs[missing[0]].setFocus()
            self.prompt('저장할 수 없습니다',text+'\n입력 내용은 유지했습니다.',callback=focus);return False
        self.prompt(SAVE_TITLE,SAVE_BODY,SAVE_ACTIONS,lambda choice:self.commit(after) if choice=='save' else None)
        return True

    def commit(self,after=None):
        editor=self.editor
        if editor is None:return False
        try:index=self.ports.save_aj(self.editor_index,editor.values())
        except Exception:
            self.prompt('저장 실패',FAIL_BODY);return False
        editor.accept_saved();self.aj.reload(index);self.remove_editor();self.show_screen('N08')
        if after is not None:after()
        return True

    def review(self):
        index=self.aj.selected
        if index is None or self.dialog is not None:return
        def confirm(choice):
            if choice!='confirm':return
            try:self.ports.confirm_quantity(index)
            except Exception:self.prompt('저장 실패',FAIL_BODY);return
            self.aj.reload(index)
        self.prompt('문서 수량 검수 시연','선택 전표의 기재 수량을 확인했나요?\n검수 상태만 시제품 안에서 바뀌며 실제 출고·마감 완료는 처리하지 않습니다.',(('취소','cancel'),('확인','confirm')),confirm)

    def show_demo(self,title,body):
        self.prompt(title,body+'\n\n이 시제품 안에서만 확인하는 예시입니다. 실제 업무 처리는 하지 않습니다.')

    def prompt(self,title,body,actions=(('닫기','close'),),callback=None):
        if self.dialog is not None:return
        dialog=Prompt(self,title,body,actions);self.dialog=dialog
        def finished(*_):
            choice=dialog.choice;self.dialog=None;dialog.deleteLater()
            if callback is not None:callback(choice)
        dialog.finished.connect(finished);dialog.open()
