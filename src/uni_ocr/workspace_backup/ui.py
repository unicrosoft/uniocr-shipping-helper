"""Common backup UI, isolated workers, brief capture-only modal write boundary."""
from datetime import date
from pathlib import Path
from threading import Event

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Qt, QSettings
from PySide6.QtWidgets import (QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QSpinBox, QFileDialog, QListWidget, QListWidgetItem,
    QSplitter, QWidget, QProgressDialog, QScrollArea)
from backup_ui import BackupSettings
from daily_backup import DailyBackups, BackupError, Cancelled
from hotkey_settings import SettingsError
from settings_backup_design import ask
from ui_layout import FlowLayout
from .format import targets,FULL_ROLES as ROLES,expanded
from .service import WorkspaceBackups

LABELS = dict(shipping='출고·원본·증빙', journal='업무일지·할 일', calendar='달력·회차별 완료', settings='당시 설정')
LABELS.update(shipping_drafts='출고·KPP 임시 작성',journal_drafts='일지·할 일 임시 작성',calendar_drafts='달력 임시 작성')


class CommonSettings(BackupSettings):
    KEY = 'workspace/full_backup'

    def load(self):
        backend = self.storage.backend(); backend.sync()
        if backend.status()!=QSettings.Status.NoError:
            raise SettingsError('백업 설정을 읽지 못했습니다. 기존 설정은 유지합니다.')
        if not backend.contains(self.KEY):
            # Reuse the selected folder/retention without modifying the old preference.
            return BackupSettings(self.storage.path, self.database).load()
        return super().load()


class Worker(QObject):
    finished = Signal(object)
    captured = Signal()
    capture_requested = Signal()

    def __init__(self, service, legacy, recovery, operation, settings, present, stop, *, paths=None, selection=None):
        super().__init__()
        self.service=service; self.legacy=legacy; self.recovery=recovery
        self.operation=operation; self.settings=settings; self.present=present; self.stop=stop
        self.ready=Event();self.fresh_settings=None
        self.paths=paths;self.selection=selection

    def begin_capture(self):
        self.capture_requested.emit()
        while not self.ready.wait(.05):
            if self.stop.is_set():raise Cancelled('백업을 중지했습니다. 현재 자료와 이전 정상 백업은 유지합니다.')
        if self.stop.is_set():raise Cancelled('백업을 중지했습니다. 현재 자료와 이전 정상 백업은 유지합니다.')
        return self.fresh_settings

    def run(self):
        try:
            if self.operation=='inspect':
                from .inspection import inspect_archive
                result=dict(point=inspect_archive(self.paths,self.selection[0],legacy=self.selection[1],stop=self.stop))
            elif self.operation in ('daily','manual'):
                result = self.service.create(self.settings, settings_present=self.present,
                    purpose=self.operation, stop=self.stop, captured=self.captured.emit,begin_capture=self.begin_capture)
            else:
                points = (self.recovery if self.operation=='recovery' else self.service).listing(stop=self.stop)
                if self.operation=='scan' and self.legacy is not None:
                    for purpose in ('daily','manual','before-restore'):
                        old = (DailyBackups(self.legacy.database,self.legacy.database.parent/'복원 전 보관')
                               if purpose=='before-restore' else self.legacy)
                        for point in old.listing(purpose=purpose,stop=self.stop):
                            files={'shipping':True,'settings':True}
                            if point.get('drafts'):files['shipping_drafts']=True
                            points.append({**point,'legacy':True,'files':files})
                result = dict(points=sorted(points,key=lambda p:(p['created_at'],p['path']),reverse=True),
                              legacy_unavailable=self.operation=='scan' and self.legacy is None)
            self.finished.emit(dict(ok=True, operation=self.operation, **result))
        except Exception as exc:
            message = (str(exc) if isinstance(exc,(BackupError,SettingsError)) else
                       '백업 자료를 확인하거나 저장하지 못했습니다. 현재 자료와 이전 정상 백업은 유지합니다. 저장 공간과 폴더 권한을 확인해 주세요.')
            self.finished.emit(dict(ok=False, operation=self.operation, message=message,cancelled=isinstance(exc,Cancelled)))


class CommonBackups(QObject):
    changed = Signal()

    def __init__(self, composition):
        super().__init__(composition.host)
        self.composition=composition
        from work_journal.store import default_path as journal_default
        from work_calendar.store import default_path as calendar_default
        self.paths=expanded(targets(composition.store.path, composition.journal_path or journal_default(),
                           composition.calendar_path or calendar_default(), composition.ocr.settings_store.path))
        self.settings=CommonSettings(self.paths['settings'],self.paths['shipping'])
        self.thread=None; self.worker=None; self.stop=Event(); self.dialog=None; self.capture_dialog=None
        self.pending_restore=None; self.pending_legacy=False; self.points=[]; self.select_path=None
        self.status='전체 일일 백업 확인 대기'; self.shutting_down=False; self.attempt_day=None
        self.last_failed=False
        self.inspection_path=None
        self.timer=QTimer(self); self.timer.setInterval(60000); self.timer.timeout.connect(self.check_day); self.timer.start()
        self.start_timer=QTimer(self); self.start_timer.setSingleShot(True); self.start_timer.timeout.connect(self.check_day); self.start_timer.start(0)

    @property
    def busy(self):
        return self.thread is not None

    def idle(self):
        c=self.composition
        if c.ocr.busy or not c.ocr.may_leave() or QApplication.activeModalWidget() is not None:
            return False
        if c.shipping is not None:
            if any(d is not None and d is not self.dialog for d in c.shipping._dialogs()):
                return False
        return True

    def check_day(self):
        if self.shutting_down or self.busy:
            return
        # New module creation after the day's first backup needs expanded coverage.
        coverage=tuple(p.exists() for p in self.paths.values())
        if self.attempt_day==(date.today(),coverage):
            return
        if self.idle():
            self.start()

    def start(self, *, scan=False, kind=None, archive=None, legacy=False):
        if self.busy or self.shutting_down:
            return
        operation = kind or ('scan' if scan else 'daily')
        if operation not in ('scan','recovery','daily','manual','inspect'):
            raise ValueError('Unknown backup operation')
        if operation=='inspect' and archive is None:raise ValueError('Choose an archive to inspect')
        capture=operation in ('daily','manual')
        if capture and not self.idle():
            self.status='열려 있는 작업 창이나 OCR 처리가 끝나면 백업을 다시 시도해 주세요. 입력은 유지합니다.'
            self.changed.emit(); return
        try:
            legacy_reader=None;service=None;recovery=None
            config=self.settings.load() if operation!='inspect' else None
            if config is not None:service=WorkspaceBackups(self.paths,config['path'],days=config['days'])
            if operation=='scan':
                try:
                    old_config=BackupSettings(self.paths['settings'],self.paths['shipping']).load()
                    legacy_reader=DailyBackups(self.paths['shipping'],old_config['path'],days=old_config['days'])
                except SettingsError:
                    pass  # A broken old listing preference must not disable new backups/restores.
            if operation=='recovery':recovery=WorkspaceBackups(self.paths,self.paths['shipping'].parent/'복원 전 보관')
            data,present=self.settings.snapshot() if capture else (b'',False)
        except Exception as exc:
            self.status=str(exc) if isinstance(exc,(BackupError,SettingsError)) else '백업 설정을 확인하지 못했습니다.'
            self.last_failed=True
            self.changed.emit();return
        self.stop=Event(); self.status='선택한 백업 파일의 형식·무결성 검사 중…' if operation=='inspect' else '정상 백업 확인·준비 중…' if capture else '백업 목록 확인 중…'
        self.thread=QThread(self);self.worker=Worker(service,legacy_reader,recovery,operation,data,present,self.stop,
            paths=self.paths,selection=(archive,legacy) if operation=='inspect' else None)
        self.worker.moveToThread(self.thread);self.thread.started.connect(self.worker.run)
        self.worker.capture_requested.connect(self.begin_capture)
        self.worker.captured.connect(self.captured)
        self.worker.finished.connect(self.result);self.worker.finished.connect(self.worker.deleteLater)
        self.worker.finished.connect(self.thread.quit,Qt.ConnectionType.DirectConnection)
        self.thread.finished.connect(self.finished,Qt.ConnectionType.QueuedConnection)
        self.thread.start();self.changed.emit()

    def begin_capture(self):
        worker=self.worker
        if worker is None:return
        try:
            if self.shutting_down or not self.idle():
                self.stop.set();return
            self.capture_dialog=QProgressDialog('자료 시점을 맞추고 있습니다. 입력은 잠시 보호됩니다.', '백업 취소',0,0,self.composition.host)
            self.capture_dialog.setWindowTitle('전체 백업 준비');self.capture_dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
            self.capture_dialog.setMinimumDuration(0);self.capture_dialog.canceled.connect(self.stop.set)
            self.capture_dialog.setPalette(self.composition.host.workspace_theme.palette())
            self.capture_dialog.setStyleSheet(self.composition.host.workspace_theme.dialog_style())
            from settings_backup_design import apply_progress_design
            apply_progress_design(self.capture_dialog)
            self.capture_dialog.show()
            worker.fresh_settings=self.settings.snapshot()
        except Exception:
            self.stop.set()
        finally:
            worker.ready.set()

    def captured(self):
        if self.capture_dialog is not None:
            self.capture_dialog.reset();self.capture_dialog.deleteLater();self.capture_dialog=None
        self.status='시점 고정 완료 · 파일 검증·백업 저장 중… 저장된 자료는 계속 수정할 수 있습니다.'
        self.changed.emit()

    def result(self, value):
        if value['ok']:
            if value['operation']=='inspect':
                point=value['point']
                self.points=sorted([p for p in self.points if p['path']!=point['path']]+[point],
                    key=lambda p:(p['created_at'],p['path']),reverse=True)
                self.inspection_path=point['path']
                self.status=('선택 파일 검사 완료 · 형식·DB·원본 파일 크기/해시를 확인했습니다. 복원은 별도 확인 후 진행합니다.'
                    if point['valid'] else '선택 파일 검사 실패 · '+point['reason'])
            else:self.points=value['points']
            if value['operation'] in ('daily','manual'):
                self.last_failed=False
                self.select_path=value['path']
                self.status=(value.get('cleanup_error') or ('전체 백업 저장·검증 완료' if value['created'] else '오늘의 정상 전체 백업이 있습니다.'))
                if value['operation']=='daily':
                    point=next(p for p in self.points if p['path']==value['path'])
                    self.attempt_day=(date.fromisoformat(point['day']),tuple(point['files'].get(k) is not None for k in ROLES))
            elif value['operation']!='inspect':
                self.status='복원 전 보관 자료를 선택해 주세요.' if value['operation']=='recovery' else '백업 목록을 확인했습니다.'
                if value.get('legacy_unavailable'):
                    self.status+=' 기존 출고 백업 위치 설정을 읽지 못해 해당 목록은 제외했습니다. 기존 설정과 파일은 유지합니다.'
        else:
            self.status=value['message']
            if not value.get('cancelled') and value['operation']!='inspect':self.last_failed=True
        self.changed.emit()

    def finished(self):
        thread=self.thread
        if thread is not None:thread.wait()
        self.thread=None;self.worker=None
        if thread is not None:thread.deleteLater()
        if self.capture_dialog is not None:
            self.capture_dialog.reset();self.capture_dialog.deleteLater();self.capture_dialog=None
        self.changed.emit()

    def shutdown(self):
        self.shutting_down=True;self.timer.stop();self.start_timer.stop();self.stop.set()
        if self.thread is not None:self.thread.wait()
        QApplication.processEvents()

    def show(self):
        if self.dialog is not None:
            self.dialog.raise_();self.dialog.activateWindow();return
        self.dialog=CommonDialog(self);self.dialog.finished.connect(self.closed);self.dialog.show()
        if not self.busy:self.start(scan=True)

    def closed(self):
        dialog=self.dialog;self.dialog=None
        if dialog is not None:dialog.deleteLater()


class CommonDialog(QDialog):
    def __init__(self, controller):
        super().__init__(controller.composition.host)
        self.c=controller;self.theme=controller.composition.host.workspace_theme
        self.setPalette(self.theme.palette());self.setStyleSheet(self.theme.dialog_style())
        self.setWindowTitle('업무돌이 · 공통 백업·복원');self.resize(980,740);self.setMinimumSize(580,400)
        area=self.screen().availableGeometry();self.resize(min(980,area.width()-32),min(740,area.height()-48))
        outer=QVBoxLayout(self);scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body=QWidget();body.setObjectName('ownedDialogForm');layout=QVBoxLayout(body)
        heading=QHBoxLayout();heading.addWidget(QLabel('출고·업무일지·달력 전체 백업'),1)
        self.manual=QPushButton('지금 전체 백업');heading.addWidget(self.manual);layout.addLayout(heading)
        self.coverage=QLabel();self.coverage.setWordWrap(True);layout.addWidget(self.coverage)
        files=FlowLayout();self.open_archive=QPushButton('통합 백업 파일 선택…');self.verify=QPushButton('선택 파일 무결성 검사')
        self.storage_guide_button=QPushButton('자료 보관 안내');self.storage_guide_button.clicked.connect(self.show_storage_guide)
        files.addWidget(self.open_archive);files.addWidget(self.verify);files.addWidget(self.storage_guide_button);layout.addLayout(files)
        hint=QLabel('설정·업무 규칙도 함께 보관합니다. 저장되지 않은 입력은 포함하지 않습니다. 인터넷으로 전송하지 않습니다.');hint.setWordWrap(True);layout.addWidget(hint)
        row=FlowLayout();self.path=QLineEdit();self.path.setAccessibleName('공통 백업 위치');self.path.setMinimumWidth(230)
        self.browse=QPushButton('폴더 선택');self.days=QSpinBox();self.days.setRange(1,2147483647);self.days.setSuffix('일')
        self.save=QPushButton('설정 저장')
        for w in (QLabel('백업 위치'),self.path,self.browse,QLabel('일일 보관 기간'),self.days,self.save):row.addWidget(w)
        layout.addLayout(row)
        note=QLabel('일일 백업은 하루 한 번 확인합니다. 직접 백업과 복원 전 보관본은 자동 정리하지 않습니다.');note.setWordWrap(True);layout.addWidget(note)
        self.split=QSplitter();self.list=QListWidget();self.list.setAccessibleName('공통 및 기존 출고 백업 목록');self.split.addWidget(self.list)
        self.list.setStyleSheet('QListWidget::item {padding:8px;} QListWidget::item:selected {background:'+self.theme.selection+';color:'+self.theme.text+';border-left:3px solid '+self.theme.accent+';}')
        self.detail=QLabel('백업을 선택하면 포함 자료와 복원 범위를 표시합니다.');self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.TextFormat.PlainText);self.detail.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.split.addWidget(self.detail);self.split.setSizes([400,500]);self.split.setMinimumHeight(210);layout.addWidget(self.split,1)
        self.message=QLabel();self.message.setWordWrap(True);self.message.setTextFormat(Qt.TextFormat.PlainText);layout.addWidget(self.message)
        scroll.setWidget(body);outer.addWidget(scroll,1)
        actions=FlowLayout();self.retry=QPushButton('확인·재시도');self.refresh=QPushButton('목록 새로고침')
        self.recovery=QPushButton('복원 전 상태로 돌아가기');self.restore=QPushButton('선택한 시점으로 복원…');self.close_button=QPushButton('닫기')
        for button in (self.retry,self.refresh,self.recovery,self.restore,self.close_button):actions.addWidget(button)
        outer.addLayout(actions)
        self.valid_config=True
        try:self.original=controller.settings.load()
        except SettingsError as exc:
            self.original={'path':str(controller.paths['shipping'].parent/'일일 백업'),'days':14}
            self.valid_config=False;controller.status=str(exc)+' 새 위치와 보관 기간을 직접 확인해 저장해 주세요.'
        self.path.setText(self.original['path']);self.days.setValue(self.original['days'])
        self.manual.clicked.connect(self.backup_now);self.browse.clicked.connect(self.choose);self.save.clicked.connect(self.save_settings)
        self.open_archive.clicked.connect(self.choose_archive);self.verify.clicked.connect(self.verify_selected)
        self.retry.clicked.connect(lambda:controller.start());self.refresh.clicked.connect(lambda:controller.start(scan=True))
        self.recovery.clicked.connect(lambda:controller.start(kind='recovery'));self.restore.clicked.connect(self.restore_selected)
        self.list.itemSelectionChanged.connect(self.render);self.close_button.clicked.connect(self.reject);controller.changed.connect(self.render)
        from settings_backup_design import apply_backup_design
        apply_backup_design(self)
        self.render()

    def show_storage_guide(self):
        from work_storage_guide_ui import show_guide
        show_guide(self,{r:self.c.paths[r] for r in ('shipping','journal','calendar')},settings_path=self.c.paths['settings'])

    def dirty(self):
        return self.path.text()!=self.original['path'] or self.days.value()!=self.original['days']

    def choose(self):
        path=QFileDialog.getExistingDirectory(self,'백업 폴더 선택',self.path.text())
        if path:self.path.setText(path)

    def save_settings(self):
        try:
            self.c.settings.save(self.path.text(),self.days.value());self.original=self.c.settings.load();self.valid_config=True
            self.c.status='공통 백업 설정을 저장했습니다. 기존 출고 전용 설정은 유지합니다.'
        except (SettingsError,BackupError) as exc:self.c.status=str(exc)
        self.c.changed.emit()

    def choose_archive(self):
        if self.c.busy:return
        path,_=QFileDialog.getOpenFileName(self,'통합 백업 파일 선택','',
            '업무돌이 통합 백업 (*.workdori-backup.zip);;ZIP 파일 (*.zip)')
        if path:self.c.start(kind='inspect',archive=path)

    def verify_selected(self):
        item=self.list.currentItem()
        if self.c.busy or item is None:return
        point=item.data(Qt.ItemDataRole.UserRole)
        self.c.start(kind='inspect',archive=point['path'],legacy=point['legacy'])

    def backup_now(self):
        if self.dirty() or not self.valid_config:self.c.status='백업 위치·보관 기간을 먼저 확인하고 저장해 주세요.';self.c.changed.emit();return
        self.c.start(kind='manual')

    def render(self):
        c=self.c
        focus=c.inspection_path;c.inspection_path=None
        self.split.setOrientation(Qt.Orientation.Vertical if self.width()<760 else Qt.Orientation.Horizontal)
        self.coverage.setText('새 전체 백업 포함: '+' / '.join(LABELS[k]+(' (미생성)' if not p.exists() else '') for k,p in c.paths.items()))
        previous=[self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        if previous!=c.points:
            self.list.blockSignals(True);selected=self.list.currentItem();path=focus or (selected.data(Qt.ItemDataRole.UserRole)['path'] if selected else c.select_path)
            self.list.clear()
            for p in c.points:
                text=(p['created_at'][:19].replace('T',' ')+' · '+('기존 출고' if p['legacy'] else '전체')+' · '+{'daily':'일일','manual':'직접','before-restore':'복원 전'}.get(p['purpose'],'')
                      if p['valid'] else '손상 또는 불완전 · 복원 불가')
                if p.get('verified_at'):text='선택 파일 · '+text
                item=QListWidgetItem(text);item.setData(Qt.ItemDataRole.UserRole,p);item.setToolTip(p['path']);self.list.addItem(item)
                if p['path']==path:self.list.setCurrentItem(item)
            self.list.blockSignals(False)
        if focus:
            for index in range(self.list.count()):
                if self.list.item(index).data(Qt.ItemDataRole.UserRole)['path']==focus:
                    self.list.setCurrentRow(index);break
        item=self.list.currentItem();point=item.data(Qt.ItemDataRole.UserRole) if item else None
        if point:
            if not point['valid']:text='무결성 또는 파일 형식 검증 실패\n'+point.get('reason','백업 내용을 확인하지 못했습니다.')+'\n복원하지 않습니다. 다른 정상 백업을 선택하세요.'
            else:
                includes=' / '.join(LABELS[k] for k in ROLES if point['files'].get(k) is not None)
                text='포함 자료\n'+includes+'\n\n'
                text+=('업무일지·달력 DB는 그대로 유지합니다. 당시 설정은 공통 설정에 영향을 줄 수 있습니다.' if point['legacy'] else
                       '미생성 모듈은 일반 백업 복원에서 현재 자료를 지우지 않습니다.' if any(v is None for v in point['files'].values()) and point['purpose']!='before-restore' else
                       '포함한 자료와 설정을 함께 되돌립니다. 미생성 보관 상태로 돌아가면 그 모듈의 현재 파일도 제거됩니다.' if any(v is None for v in point['files'].values()) else '포함한 자료와 설정을 함께 되돌립니다.')
                text+='\n\n미저장 입력 확인 → 현재 자료 별도 보관 → 종료 후 복원 → 재실행·검증\n원본 EXE와 OCR 모델은 교체하지 않습니다.'
                if any(point['files'].get(k) is None for k in ROLES[4:]):
                    text+='\n이 백업에 없는 현재 임시 작성은 일반 복원에서 보존하고, 이어 쓸 때 현재 자료와 재확인합니다.'
                if point.get('verified_at'):text+='\n\n파일 검사 완료: '+point['verified_at'][:19].replace('T',' ')+'\n기존 자료 묶음 보호 확인 · 파일 크기/SHA256·DB 무결성 확인'
            text+='\n\n선택 파일: '+point['path']
            self.detail.setText(text)
        self.restore.setEnabled(not c.busy and bool(point and point['valid']))
        self.verify.setEnabled(not c.busy and bool(point))
        for w in (self.path,self.days,self.save,self.browse,self.manual,self.refresh,self.retry,self.recovery,self.open_archive,self.storage_guide_button):w.setEnabled(not c.busy)
        self.message.setText(c.status)
        from settings_backup_design import paint_backup_states
        paint_backup_states(self)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'split'):self.split.setOrientation(Qt.Orientation.Vertical if self.width()<760 else Qt.Orientation.Horizontal)

    def restore_selected(self):
        item=self.list.currentItem()
        if self.c.busy or item is None:return
        if self.c.composition.ocr.busy or not self.c.composition.ocr.may_leave():
            self.c.status='OCR 처리 또는 열려 있는 OCR 작업 창을 먼저 확인해 주세요. 입력을 유지하며 복원하지 않습니다.'
            self.c.changed.emit();return
        point=item.data(Qt.ItemDataRole.UserRole)
        if not point['valid']:return
        if self.dirty():self.c.status='미저장 백업 설정을 먼저 저장하거나 취소해 주세요.';self.c.changed.emit();return
        from uni_data.reference_restore import RESTORE_NOTE
        if not ask(self,'백업 시점으로 복원',self.detail.text()+'\n\n'+RESTORE_NOTE+'\n\n선택한 시점: '+point['created_at']+'\n복원 절차를 시작할까요?', '복원 준비'):return
        if self.c.composition.ocr.busy or not self.c.composition.ocr.may_leave():
            self.c.status='진행 중인 OCR 작업을 확인한 뒤 다시 복원해 주세요. 입력은 유지합니다.'
            self.c.changed.emit();return
        self.c.pending_restore=point['path'];self.c.pending_legacy=point['legacy'];self.accept()
        self.c.composition.request_exit()
        if not self.c.composition._exit_prepared:
            self.c.pending_restore=None;self.c.status='미저장 입력 또는 진행 중 작업 때문에 복원을 중지했습니다. 입력은 유지합니다.'

    def reject(self):
        if self.dirty() and not ask(self,'미저장 백업 설정','변경한 백업 설정을 저장하지 않고 닫을까요?', '변경 버리기'):return
        super().reject()
