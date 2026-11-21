"""Opt-in common presentation for the existing N26-N28 preview controls."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QCheckBox,QComboBox
from uni_ui.design import label,button,panel,row,fields,line_edit,multiline_edit


class GeneralView(QWidget):
    def __init__(self,values):
        super().__init__();layout=QVBoxLayout(self);layout.setContentsMargins(0,16,0,0);layout.setSpacing(16)
        layout.addWidget(label('일반 설정','section'))
        layout.addWidget(label('이 화면의 값은 시제품 내부에서만 바뀝니다. Windows 등록·전역 단축키는 변경하지 않습니다.','muted'))
        launch,lv=panel('실행 · 입력');self.startup=QCheckBox('Windows 시작 시 업무돌이 실행');self.startup.setChecked(values.startup);lv.addWidget(self.startup)
        self.hotkey=line_edit(values.hotkey);self.hotkey.setAccessibleName('화면 캡처 단축키 시안');lv.addWidget(row(label('화면 캡처 단축키','muted'),self.hotkey));layout.addWidget(launch)
        appearance,av=panel('화면');av.addWidget(label('고가시성 라이트 · v1.3 공통 디자인','section'))
        av.addWidget(label('기존 차콜 시안은 별도 보존합니다. 이 화면은 테마를 실제 설정에 저장하지 않습니다.','muted'));layout.addWidget(appearance)
        layout.addStretch();self.notice=label('미변경','muted');self.save=button('시제품 설정 저장',primary=True,icon_name='save')
        actions=row(self.notice,self.save);actions.layout().setStretch(0,1);layout.addWidget(actions)


class UserView(QWidget):
    def __init__(self,values):
        super().__init__();layout=QVBoxLayout(self);layout.setContentsMargins(0,16,0,0);layout.setSpacing(16)
        layout.addWidget(label('사용자 정보','section'))
        layout.addWidget(label('작업 기록에 표시할 사용자를 확인하는 배치입니다. 계정·권한 기능은 추가하지 않습니다.','muted'))
        group,gv=panel('사용자 기본 정보');grid,self.inputs=fields(values.user_fields);gv.addWidget(grid);layout.addWidget(group)
        for name,control in self.inputs.items():control.setAccessibleName(name);control.setToolTip(control.text());control.textChanged.connect(control.setToolTip)
        info,iv=panel('사용 위치');iv.addWidget(label('로컬 PC · 합성 사용자 정보','section'))
        iv.addWidget(label('실제 사용자 설정·업무 이력은 읽거나 수정하지 않았습니다.','muted'));layout.addWidget(info)
        layout.addStretch();self.cancel=button('변경 취소 시연');self.save=button('시제품 정보 저장',primary=True,icon_name='save')
        actions=row(self.cancel,self.save);actions.layout().insertStretch(0,1);layout.addWidget(actions)


class BackupView(QWidget):
    def __init__(self,values):
        super().__init__();self.scenes=values.backup_scenes
        layout=QVBoxLayout(self);layout.setContentsMargins(0,16,0,0);layout.setSpacing(16)
        layout.addWidget(label('백업 · 복원','section'))
        layout.addWidget(label('백업은 현재 자료를 보관, 복원은 선택한 보관본으로 되돌리는 작업입니다. 이 화면은 시연 전용입니다.','muted'))
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        self.backup,bl=panel('1. 현재 자료 백업');bl.addWidget(label('출고 · 업무일지 · 달력','section'))
        self.coverage=multiline_edit('합성 자료 묶음\n\n백업에는 DB와 첨부 자료, 복원에 필요한 정보를 함께 보관합니다.\n\n자동 백업·보관 정책은 기존 기능을 유지합니다.',read_only=True)
        self.coverage.setMinimumSize(0,0);bl.addWidget(self.coverage,1)
        self.notice=label('백업 파일은 생성하지 않습니다.','muted');bl.addWidget(self.notice)
        self.create=button('지금 통합 백업 · 시연',primary=True);bl.addWidget(self.create)
        self.restore_panel,rl=panel('2. 보관본 검사 · 복원');self.selector=QComboBox();self.selector.setMinimumHeight(48);self.selector.setAccessibleName('합성 보관본 시연 선택')
        self.selector.addItems([scene.label for scene in self.scenes]);rl.addWidget(self.selector)
        self.detail=multiline_edit('선택 보관본\n2026.11.19 08:30\n\n포함 모듈\n출고 · 업무일지 · 달력\n\n복원 영향\n현재 데이터가 선택한 보관본으로 바뀝니다. 실제 복원 전 확인·보관·검증은 기존 기능을 연결해야 합니다.',read_only=True)
        self.detail.setMinimumSize(0,0);rl.addWidget(self.detail,1)
        self.check=button('무결성 검사 · 시연');self.restore=button('복원 확인 · 시연');rl.addWidget(row(self.check,self.restore))
        columns.addWidget(self.backup,1);columns.addWidget(self.restore_panel,1);layout.addWidget(body,1)
        self.check.setEnabled(bool(self.scenes));self.restore.setEnabled(bool(self.scenes))

    def selected_scene(self):
        i=self.selector.currentIndex();return self.scenes[i] if 0<=i<len(self.scenes) else None
