"""Shipping-owned daily backup controller; workers use their own read-only connection."""
import json
from pathlib import Path
from threading import Event
from datetime import date
from datetime import datetime
from PySide6.QtCore import QObject,QThread,QTimer,Signal,Slot,QSettings,Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QSpinBox,
    QPushButton,QFileDialog,QListWidget,QListWidgetItem,QMessageBox,QComboBox)
from hotkey_settings import HotkeySettings,SettingsError
from daily_backup import DailyBackups,BackupError,Cancelled
from ui_layout import FlowLayout

KINDS={'daily':'일일 백업','manual':'직접 만든 전체 백업','before-restore':'복원 전 상태'}


class BackupSettings:
    KEY='shipping/daily_backup'

    def __init__(self,path,database):
        self.storage=HotkeySettings(path);self.database=Path(database)

    def load(self):
        backend=self.storage.backend();backend.sync()
        if backend.status()!=QSettings.Status.NoError:raise SettingsError('백업 설정을 읽지 못했습니다. 저장 위치의 접근 권한을 확인해 주세요.')
        raw=backend.value(self.KEY)
        if raw is None:return {'path':str(self.database.parent/'일일 백업'),'days':14}
        try:
            data=json.loads(raw)
            if set(data)!={'path','days'} or not isinstance(data['path'],str) or not Path(data['path']).is_absolute():raise ValueError()
            DailyBackups(self.database,data['path'],days=data['days'])
            return data
        except (ValueError,TypeError,BackupError):raise SettingsError('저장된 백업 위치와 보관 일수를 확인해 주세요. 기존 설정은 변경하지 않았습니다.') from None

    def save(self,path,days):
        if not path.strip() or not Path(path).is_absolute():raise SettingsError('백업할 폴더를 선택해 주세요.')
        DailyBackups(self.database,path,days=days)
        backend=self.storage.backend();backend.sync()
        if backend.status()!=QSettings.Status.NoError:raise SettingsError('기존 설정을 읽지 못해 저장하지 않았습니다.')
        present=backend.contains(self.KEY);old=backend.value(self.KEY)
        backend.setValue(self.KEY,json.dumps({'path':str(Path(path).resolve()),'days':days},ensure_ascii=False));backend.sync()
        if backend.status()==QSettings.Status.NoError:return
        if present:backend.setValue(self.KEY,old)
        else:backend.remove(self.KEY)
        backend.sync();raise SettingsError('백업 설정을 저장하지 못했습니다. 기존 설정은 유지합니다.')

    def snapshot(self):
        backend=self.storage.backend();backend.sync()
        if backend.status()!=QSettings.Status.NoError:raise SettingsError('설정을 읽지 못해 백업하지 않았습니다. 권한과 여유 공간을 확인해 주세요.')
        path=Path(self.storage.path)
        return path.read_bytes() if path.exists() else b'',path.exists()


class BackupWorker(QObject):
    finished=Signal(object)

    def __init__(self,service,settings,present,stop,scan,kind='daily'):
        super().__init__();self.service=service;self.settings=settings;self.present=present;self.stop=stop;self.scan=scan;self.kind=kind

    def run(self):
        try:
            if self.scan:value={'points':self.service.listing(stop=self.stop,purpose=self.kind),'scan':True}
            else:
                method=self.service.manual if self.kind=='manual' else self.service.daily
                value=method(self.settings,settings_present=self.present,stop=self.stop)
            self.finished.emit({'ok':True,'kind':self.kind,**value})
        except Cancelled:self.finished.emit({'ok':False,'cancelled':True,'message':'백업을 중지했습니다. 현재 자료와 이전 정상 백업은 유지합니다.'})
        except Exception as exc:
            message=str(exc) if isinstance(exc,(BackupError,SettingsError)) else '백업하지 못했습니다. 현재 자료와 이전 정상 백업은 유지합니다. 저장 위치의 접근 권한과 여유 공간을 확인한 뒤 다시 시도해 주세요.'
            self.finished.emit({'ok':False,'message':message})


class BackupController(QObject):
    changed=Signal()

    def __init__(self,page,settings_path):
        super().__init__(page);self.page=page;self.settings=BackupSettings(settings_path,page.store.path)
        self.thread=None;self.worker=None;self.stop=Event();self.dialog=None;self.pending_restore=None
        self.status='일일 백업 확인 대기';self.points=[];self.attempt_day=None;self.shutting_down=False
        self.view_kind='daily';self.select_path=None
        self.timer=QTimer(self);self.timer.setInterval(60000);self.timer.timeout.connect(self.check_day);self.timer.start()
        self.start_timer=QTimer(self);self.start_timer.setSingleShot(True);self.start_timer.timeout.connect(self.check_day);self.start_timer.start(0)

    @property
    def busy(self):return self.thread is not None

    def check_day(self):
        if self.shutting_down or self.busy or self.attempt_day==date.today():return
        self.attempt_day=date.today();self.start()

    def start(self,*,scan=False,kind=None):
        if self.busy or self.shutting_down:return
        kind=kind or (self.view_kind if scan else 'daily')
        if kind not in KINDS or (not scan and kind=='before-restore'):raise ValueError('Unknown backup operation')
        try:
            if kind=='before-restore':service=DailyBackups(self.page.store.path,self.page.store.path.parent/'복원 전 보관')
            else:
                config=self.settings.load();service=DailyBackups(self.page.store.path,config['path'],days=config['days'])
            data,present=(b'',False) if scan else self.settings.snapshot()
        except Exception as exc:
            self.status=str(exc) if isinstance(exc,(SettingsError,BackupError)) else '백업 설정을 확인하지 못했습니다. 백업 위치와 접근 권한을 확인해 주세요.'
            self.page.workspace.notice.setText(self.status);self.changed.emit();return
        if self.view_kind!=kind:self.points=[]
        self.view_kind=kind
        self.status='백업 목록 확인 중…' if scan else '현재 자료 전체 백업 중…' if kind=='manual' else '일일 백업 확인·저장 중…';self.stop=Event()
        self.thread=QThread(self);self.worker=BackupWorker(service,data,present,self.stop,scan,kind);self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.result)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.finished.connect(self.thread.quit,Qt.ConnectionType.DirectConnection)
        self.thread.finished.connect(self.finished,Qt.ConnectionType.QueuedConnection);self.thread.start();self.changed.emit()
        self.page.workspace.restore_action.setEnabled(False)

    def result(self,value):
        if value['ok']:
            self.points=value['points']
            if not value.get('scan') and value['kind']=='manual':
                self.select_path=value['path']
                point=next(p for p in self.points if p['path']==value['path'])
                self.status='지금 전체 백업 완료 · '+datetime.fromisoformat(point['created_at']).strftime('%Y-%m-%d %H:%M:%S')+' 저장·검증'
            else:self.status=('보관된 복원 전 상태가 아직 없습니다. 백업을 복원하면 그 직전 자료가 별도로 보관됩니다.' if value.get('scan') and value['kind']=='before-restore' and not self.points else '복원 전 상태를 선택한 뒤 아래 복원 버튼을 눌러 주세요.' if value.get('scan') and value['kind']=='before-restore' else '백업 목록을 확인했습니다.' if value.get('scan') else value.get('cleanup_error') or
                ('오늘의 정상 백업을 저장·검증했습니다.' if value['created'] else '오늘의 정상 백업이 있습니다.'))
        else:self.status=value['message']
        if not value['ok'] and not self.shutting_down:self.page.workspace.notice.setText(self.status)
        self.changed.emit()

    @Slot()
    def finished(self):
        thread=self.thread
        # finished() precedes native/deferred-delete cleanup. Keep the Python
        # worker wrapper alive until its own thread has finished deleting it.
        if thread is not None:thread.wait()
        self.thread=None;self.worker=None
        if thread is not None:thread.deleteLater()
        self.page.workspace.restore_action.setEnabled(not self.shutting_down)
        self.changed.emit()

    def shutdown(self):
        self.shutting_down=True;self.timer.stop();self.start_timer.stop();self.stop.set()
        if self.thread is not None:
            self.thread.wait()  # Worker cancellation is checked between SQLite/stream chunks.
        # Drain already queued results while the controller is still alive.
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()

    def show(self):
        if self.dialog is not None:self.dialog.raise_();self.dialog.activateWindow();return
        self.dialog=BackupDialog(self,self.page)
        self.dialog.finished.connect(self.closed);self.dialog.show()
        if not self.busy:self.start(scan=True)

    def closed(self):
        dialog=self.dialog;self.dialog=None
        if dialog is not None:dialog.deleteLater()


class BackupDialog(QDialog):
    def __init__(self,controller,parent):
        super().__init__(parent);self.controller=controller;self.setWindowTitle('일일 백업·복원');self.resize(760,540)
        available=self.screen().availableGeometry()
        self.resize(min(760,available.width()-40),min(540,available.height()-60))
        layout=QVBoxLayout(self)
        intro=QLabel('출고 자료·증빙·요청서·변경 이력과 사용자 설정, 저장한 출고·KPP 임시 작성을 함께 보관합니다.\n복원은 현재 자료를 별도 보관한 뒤 프로그램을 다시 여는 방식으로 진행합니다.')
        intro.setWordWrap(True);layout.addWidget(intro)
        row=QHBoxLayout();self.path=QLineEdit();self.path.setAccessibleName('백업 위치');self.browse=QPushButton('폴더 선택')
        from uni_ui.design import field_label
        self.path_caption=field_label('백업 위치',self.path,required=True);row.addWidget(self.path_caption);row.addWidget(self.path,1);row.addWidget(self.browse);layout.addLayout(row)
        row=QHBoxLayout();self.days=QSpinBox();self.days.setRange(1,2147483647);self.days.setSuffix('일');self.save=QPushButton('설정 저장')
        self.days_caption=field_label('보관 기간',self.days,required=True);row.addWidget(self.days_caption);row.addWidget(self.days);row.addStretch();row.addWidget(self.save);layout.addLayout(row)
        hint=QLabel('보관 기간은 일일 백업에 적용합니다. 직접 만든 전체 백업과 복원 전 상태는 자동 정리하지 않습니다.')
        hint.setWordWrap(True);layout.addWidget(hint)
        operations=FlowLayout();self.manual=QPushButton('지금 전체 백업');self.retry=QPushButton('오늘 백업 확인·재시도')
        self.manual.setToolTip('현재 저장된 출고 자료·원본·증빙·설정과 출고·KPP 임시 작성을 새 묶음으로 보관합니다. 화면에서 아직 임시 저장도 하지 않은 입력은 포함하지 않습니다.')
        operations.addWidget(self.manual);operations.addWidget(self.retry);layout.addLayout(operations)
        row=QHBoxLayout();self.kind=QComboBox();self.kind.setAccessibleName('백업 종류')
        for key,caption in KINDS.items():self.kind.addItem(caption,key)
        row.addWidget(QLabel('보기'));row.addWidget(self.kind,1)
        self.storage_guide_button=QPushButton('자료 보관 안내');self.storage_guide_button.clicked.connect(self.show_storage_guide);row.addWidget(self.storage_guide_button);layout.addLayout(row)
        self.message=QLabel();self.message.setWordWrap(True);layout.addWidget(self.message)
        self.list=QListWidget();self.list.setAccessibleName('날짜별 백업 목록');layout.addWidget(self.list,1)
        row=FlowLayout();self.refresh=QPushButton('목록 새로고침');self.restore=QPushButton('선택한 날짜로 복원');self.close_button=QPushButton('닫기')
        self.recovery=QPushButton('복원 전 상태로 돌아가기')
        for button in (self.refresh,self.restore,self.recovery,self.close_button):row.addWidget(button)
        layout.addLayout(row)
        try:config=controller.settings.load();self.path.setText(config['path']);self.days.setValue(config['days'])
        except SettingsError:self.path.setText(str(controller.page.store.path.parent/'일일 백업'));self.days.setValue(14)
        self.browse.clicked.connect(self.choose);self.save.clicked.connect(self.save_config)
        self.refresh.clicked.connect(lambda:controller.start(scan=True));self.retry.clicked.connect(lambda:controller.start())
        self.manual.clicked.connect(self.backup_now)
        self.kind.currentIndexChanged.connect(lambda:controller.start(scan=True,kind=self.kind.currentData()))
        self.recovery.clicked.connect(lambda:controller.start(scan=True,kind='before-restore'))
        self.restore.clicked.connect(self.restore_selected);self.close_button.clicked.connect(self.reject)
        self.list.itemSelectionChanged.connect(self.render);controller.changed.connect(self.render);self.render()

    def choose(self):
        path=QFileDialog.getExistingDirectory(self,'백업 폴더 선택',self.path.text())
        if path:self.path.setText(path)

    def save_config(self):
        try:self.controller.settings.save(self.path.text(),self.days.value())
        except (SettingsError,BackupError) as exc:QMessageBox.warning(self,'백업 설정',str(exc));return
        self.controller.points=[];self.controller.start()

    def backup_now(self):
        try:
            config=self.controller.settings.load()
            if Path(self.path.text()).resolve()!=Path(config['path']).resolve() or self.days.value()!=config['days']:
                self.controller.status='변경한 백업 위치·보관 기간을 먼저 저장해 주세요. 현재 입력과 기존 설정은 유지합니다.'
                self.controller.changed.emit();return
        except (SettingsError,OSError,ValueError) as exc:
            self.controller.status=str(exc) if isinstance(exc,SettingsError) else '백업 위치를 확인하고 설정을 저장해 주세요.'
            self.controller.changed.emit();return
        self.controller.start(kind='manual')

    def render(self):
        c=self.controller;self.message.setText(c.status)
        self.kind.blockSignals(True);self.kind.setCurrentIndex(self.kind.findData(c.view_kind));self.kind.blockSignals(False)
        previous=[self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        if previous!=c.points:
            self.list.blockSignals(True);self.list.clear()
            for point in c.points:
                caption=datetime.fromisoformat(point['created_at']).strftime('%Y-%m-%d %H:%M:%S')+' · 정상' if point['valid'] else '날짜 확인 불가 · 손상 또는 불완전 — 복원 불가'
                item=QListWidgetItem(caption)
                item.setData(Qt.ItemDataRole.UserRole,point);item.setToolTip(point['path']);self.list.addItem(item)
                if point['path']==c.select_path:self.list.setCurrentItem(item)
            self.list.blockSignals(False)
        for control in (self.path,self.browse,self.days,self.save,self.refresh,self.retry,self.manual,self.kind,self.recovery,self.storage_guide_button):control.setEnabled(not c.busy)
        selected=self.list.currentItem();self.restore.setEnabled(not c.busy and selected is not None and selected.data(Qt.ItemDataRole.UserRole)['valid'])
        self.restore.setText('선택한 복원 전 상태로 돌아가기' if c.view_kind=='before-restore' else '선택한 시점으로 복원')

    def show_storage_guide(self):
        from work_storage_guide_ui import show_guide
        show_guide(self,{'shipping':self.controller.page.store.path},settings_path=self.controller.settings.storage.path)

    def restore_selected(self):
        item=self.list.currentItem()
        if item is None or self.controller.busy:return
        point=item.data(Qt.ItemDataRole.UserRole)
        if not point['valid']:return
        when=datetime.fromisoformat(point['created_at']).strftime('%Y-%m-%d %H:%M:%S')
        from uni_data.reference_restore import RESTORE_NOTE
        draft_note=('저장한 출고·KPP 임시 작성도 당시 상태로 되돌립니다.' if point.get('drafts') else
            '임시 파일이 없던 복원 전 상태로 돌아가므로 현재 임시 파일도 제거됩니다. 현재 사본은 복원 전 보관본에 남깁니다.' if point.get('version')==2 and point.get('purpose')=='before-restore' else
            '이 백업에 없는 현재 출고·KPP 임시 작성은 보존하고, 이어 쓸 때 현재 자료와 재확인합니다.')
        answer=QMessageBox.question(self,'복원 전 상태로 돌아가기' if self.controller.view_kind=='before-restore' else '백업 시점으로 복원',
            RESTORE_NOTE+'\n\n'+KINDS[self.controller.view_kind]+' · '+when+'의 출고 자료·증빙과 설정으로 되돌릴까요?\n'+draft_note+'\n현재 자료와 설정은 먼저 별도 보관합니다. 프로그램이 닫힌 후 복원하며, 실패하면 현재 자료로 되돌립니다. 화면에서 아직 임시 저장도 하지 않은 입력은 복원되지 않습니다.',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
        self.controller.pending_restore=point['path'];self.accept();self.controller.page.request_exit()
        if not self.controller.page.closing:self.controller.pending_restore=None  # Unsaved-input close veto.
