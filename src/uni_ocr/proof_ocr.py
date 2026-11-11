"""Qt job owner. Isolated OCR subprocesses exchange bytes only through pipes."""
import base64
import json
from pathlib import Path
import sys
from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from shipping_store import ShippingError
import _uni_data_library
from uni_data import proof_review


class ProofOCR(QObject):
    changed = Signal()
    progress = Signal(str)
    idle = Signal()

    def __init__(self, store, shipment_id, parent=None):
        super().__init__(parent)
        self.store=store;self.shipment_id=shipment_id
        self.queue=[];self.process=None;self.job=None;self.buffer=b'';self.result=None;self.cancelled=False
        self.message=''
        self.next_timer=QTimer(self);self.next_timer.setSingleShot(True)
        self.next_timer.timeout.connect(self.next)

    @property
    def running(self):
        return self.process is not None or bool(self.queue)

    def enqueue(self, identifiers):
        for identifier in identifiers:
            if identifier not in self.queue and (self.job is None or self.job[0] != identifier):
                self.queue.append(identifier)
        if self.process is None:self.next_timer.start(0)

    def next(self):
        if self.process is not None or not self.queue:
            if not self.running:self.idle.emit()
            return
        identifier=self.queue.pop(0)
        try:
            record=self.store.get(self.shipment_id)
            file=proof_review.original(self.store,self.shipment_id,identifier)
            run=proof_review.start(self.store,record,identifier,restart=True)
            self.job=(identifier,run);self.buffer=b'';self.result=None;self.cancelled=False;self.message=''
            process=QProcess(self);self.process=process
            process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
            process.readyReadStandardOutput.connect(self.receive)
            process.readyReadStandardError.connect(lambda p=process:p.readAllStandardError())
            process.finished.connect(self.finished)
            process.errorOccurred.connect(self.process_error)
            program,arguments=self.worker_command()
            process.start(program,arguments)
            payload=json.dumps({'name':file.name,'data':base64.b64encode(file.data).decode('ascii')},ensure_ascii=False).encode('utf-8')
            process.write(payload);process.closeWriteChannel()
            self.progress.emit('증빙을 별도 프로세스에서 로컬 OCR 중…')
            self.changed.emit()
        except (ShippingError,MemoryError,ValueError):
            self.message='증빙 OCR을 시작하지 못했습니다. 첨부 원본은 유지됩니다. 다시 시도해 주세요.'
            self.progress.emit(self.message)
            if self.process is not None:self.process.kill()
            self.changed.emit();self.next_timer.start(0)

    def worker_command(self):
        arguments=['--proof-ocr-worker'] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('proof_worker_entry.py'))]
        return sys.executable,arguments

    def receive(self):
        if self.process is None:return
        self.buffer+=bytes(self.process.readAllStandardOutput())
        while b'\n' in self.buffer:
            line,self.buffer=self.buffer.split(b'\n',1)
            try:
                value=json.loads(line.decode('utf-8'))
                if 'result' in value:self.result=value['result']
                elif 'progress' in value and isinstance(value['progress'],str):self.progress.emit(value['progress'])
                elif 'error' in value:self.message='증빙 OCR을 완료하지 못했습니다. 원본을 직접 확인하거나 다시 인식해 주세요.'
            except (ValueError,TypeError,UnicodeError):
                self.message='증빙 인식 결과를 받지 못했습니다. 첨부 원본은 유지됩니다.'

    def process_error(self,error):
        if error == QProcess.ProcessError.FailedToStart and self.process is not None:
            self.finished(-1,QProcess.ExitStatus.CrashExit)

    def finished(self, code, status):
        process=self.process
        if process is None:return
        self.receive();self.process=None
        identifier,run=self.job;self.job=None
        state='cancelled' if self.cancelled else 'ready' if code == 0 and status == QProcess.ExitStatus.NormalExit and self.result is not None else 'failed'
        try:
            proof_review.finish(self.store,self.shipment_id,identifier,run,raw=self.result if state == 'ready' else None,state=state)
        except ShippingError:
            if state == 'ready':
                try:proof_review.finish(self.store,self.shipment_id,identifier,run,state='failed')
                except ShippingError:pass
            self.message='인식 결과를 보관하지 못했습니다. 첨부 원본은 유지됩니다. 다시 확인해 주세요.'
        process.deleteLater()
        self.progress.emit(self.message or ('증빙 OCR을 중지했습니다. 원본은 유지됩니다.' if self.cancelled else '증빙 OCR 결과를 보관했습니다. 사용자 검수를 해 주세요.' if state == 'ready' else '증빙 OCR에 실패했습니다. 원본을 직접 확인하거나 다시 시도해 주세요.'))
        self.changed.emit();self.next_timer.start(0)

    def cancel(self):
        """Only this owner's child, never a shared thread or another application."""
        self.queue.clear();self.cancelled=True
        self.next_timer.stop()
        if self.process is not None:self.process.kill()
        else:self.idle.emit()

    def shutdown(self):
        self.cancel()
        if self.process is not None:
            # QProcess emits finished synchronously during wait; storage is still open.
            self.process.waitForFinished(1000)
        return self.process is None
