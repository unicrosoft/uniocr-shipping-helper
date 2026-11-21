"""Existing preview messages only. No settings, Windows or backup service calls."""
from PySide6.QtCore import Qt,Signal,QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTabWidget
from uni_ui.design import apply_design,label,Prompt
from .views import GeneralView,UserView,BackupView

SCREENS={'N26':'일반 설정','N27':'사용자 정보','N28':'백업 및 복원'}
DEMO_SUFFIX='\n\n이 시제품 안에서만 확인하는 예시입니다. 실제 업무 처리는 하지 않습니다.'
RESTORE_BODY='출고·업무일지·달력을 선택한 보관본으로 되돌리는 확인창입니다.\n현재 자료의 복원 전 보관과 무결성 확인이 필요합니다.\n이 시제품에서는 실제 파일을 읽거나 복원하지 않습니다.'


class SettingsPreviewWorkspace(QWidget):
    screen_changed=Signal(str)

    def __init__(self,values):
        super().__init__();self.values=values;self.dialog=None;self.current_code='N26'
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        layout=QVBoxLayout(self);layout.setContentsMargins(32,32,32,24);layout.setSpacing(24)
        self.heading=label('일반 설정','title');layout.addWidget(self.heading)
        layout.addWidget(label('N26~N28 UI 단독 검토 · 합성 자료 · 실제 설정·Windows 등록·백업 파일은 연결하지 않았습니다.','muted'))
        self.tabs=QTabWidget();self.general=GeneralView(values);self.user=UserView(values);self.backup=BackupView(values)
        for title,view in zip(('일반 설정','사용자 정보','백업·복원'),(self.general,self.user,self.backup)):self.tabs.addTab(view,title)
        layout.addWidget(self.tabs,1);self.tabs.currentChanged.connect(self.changed)
        self.general.save.clicked.connect(lambda:self.general.notice.setText('시제품 내부 반영 · 실제 설정은 변경하지 않았습니다.'))
        self.user.cancel.clicked.connect(lambda:self.demo('입력 유지','이 시제품의 사용자 정보 입력만 확인합니다.'))
        self.user.save.clicked.connect(lambda:self.demo('사용자 정보 저장 시연','합성 사용자 정보의 저장 안내입니다. 실제 설정 파일에는 쓰지 않습니다.'))
        self.backup.create.clicked.connect(lambda:self.backup.notice.setText('백업 결과 표시 예시 · 실제 파일 생성 없음'))
        self.backup.check.clicked.connect(self.check_backup);self.backup.restore.clicked.connect(self.confirm_restore)
        apply_design(self)

    def changed(self,index):
        if self.dialog is not None:
            with QSignalBlocker(self.tabs):self.tabs.setCurrentIndex(tuple(SCREENS).index(self.current_code))
            return
        self.current_code=tuple(SCREENS)[index];self.heading.setText(SCREENS[self.current_code]);self.screen_changed.emit(self.current_code)

    def show_screen(self,code):
        if code not in SCREENS:raise ValueError('Unknown settings preview screen')
        if self.dialog is not None:return False
        self.tabs.setCurrentIndex(tuple(SCREENS).index(code));return True

    def prompt(self,title,body,actions=(('닫기','close'),),callback=None):
        if self.dialog is not None:return
        d=Prompt(self,title,body,actions);self.dialog=d
        def finished(*_):
            choice=d.choice;self.dialog=None;d.deleteLater()
            if callback is not None:callback(choice)
        d.finished.connect(finished);d.open();return d

    def demo(self,title,body):return self.prompt(title,body+DEMO_SUFFIX)

    def check_backup(self):
        scene=self.backup.selected_scene()
        if scene is None:return
        self.demo('무결성 검사 시연','정상 검사 결과의 표시 예시입니다. 실제 백업 파일을 읽지 않았습니다.' if scene.check_ok else '손상된 보관본의 오류 표시 예시입니다. 복원하지 않습니다.')

    def confirm_restore(self):
        scene=self.backup.selected_scene()
        if scene is None:return
        if not scene.check_ok:self.demo('복원 불가 예시','선택한 합성 보관본은 손상 예시입니다.');return
        self.prompt('통합 복원 확인 · 시연',RESTORE_BODY,(('취소','cancel'),('복원 시연','confirm')),
            lambda choice:self.demo('복원 시연 안내','확인 절차의 UI만 시연했습니다. 실제 복원은 실행하지 않았습니다.') if choice=='confirm' else None)
