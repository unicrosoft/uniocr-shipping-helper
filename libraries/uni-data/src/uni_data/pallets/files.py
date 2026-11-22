"""Owned immutable originals, metadata lists never read original BLOBs."""
from uuid import uuid4
from .common import database_read,ShippingError,timestamp,reason


class Files:
    def _insert_files(self,owner_id,files):
        from ..proof_files import validate
        self.owner_kind(owner_id)
        for f in files:
            validate(f)
            duplicate=self.c.execute('SELECT id,retired_at FROM pallet_files WHERE owner_id=? AND sha256=?',(owner_id,f.sha256)).fetchone()
            if duplicate:
                if duplicate['retired_at']:
                    self.c.execute("UPDATE pallet_files SET retired_at='',revision=revision+1 WHERE id=?",(duplicate['id'],))
                    self.event(owner_id,'원본 다시 사용',dict(file_id=duplicate['id'],sha256=f.sha256))
                continue
            identifier=uuid4().hex
            self.c.execute('INSERT INTO pallet_files VALUES(?,?,?,?,?,?,?,?,?)',(identifier,owner_id,f.name,f.media_type,f.sha256,f.data,timestamp(),'',1))
            self.event(owner_id,'원본 첨부',dict(file_id=identifier,name=f.name,sha256=f.sha256))

    @database_read
    def files(self,owner_id,*,include_retired=False):
        self.owner_kind(owner_id)
        return [dict(r) for r in self.c.execute('SELECT id,owner_id,name,media_type,sha256,length(original) AS size,created_at,retired_at,revision FROM pallet_files WHERE owner_id=?'+('' if include_retired else " AND retired_at=''")+' ORDER BY rowid',(owner_id,))]

    @database_read
    def original(self,owner_id,file_id):
        from ..proof_files import ProofFile,validate
        row=self.c.execute('SELECT * FROM pallet_files WHERE owner_id=? AND id=?',(owner_id,file_id)).fetchone()
        if not row:raise ShippingError('현재 기록에 연결된 원본을 찾지 못했습니다.')
        f=ProofFile(row['name'],row['media_type'],row['original'],row['sha256']);validate(f);return f

    def retire_file(self,owner_id,file_id,revision,*,why):
        reason(why)
        with self.owner._transaction():
            self.owner_kind(owner_id)
            row=self.c.execute('SELECT * FROM pallet_files WHERE owner_id=? AND id=?',(owner_id,file_id)).fetchone()
            if row is None or row['revision']!=revision or row['retired_at']:raise ShippingError('원본 연결이 변경되었습니다. 다시 확인해 주세요.')
            self.c.execute('UPDATE pallet_files SET retired_at=?,revision=revision+1 WHERE id=?',(timestamp(),file_id))
            self.event(owner_id,'원본 사용 해제',dict(file_id=file_id,sha256=row['sha256'],reason=why))

    def restore_file(self,owner_id,file_id,revision,*,why):
        reason(why)
        with self.owner._transaction():
            self.owner_kind(owner_id)
            row=self.c.execute('SELECT revision,retired_at FROM pallet_files WHERE owner_id=? AND id=?',(owner_id,file_id)).fetchone()
            if row is None or row['revision']!=revision or not row['retired_at']:raise ShippingError('원본 사용 상태가 변경되었습니다. 다시 확인해 주세요.')
            self.original(owner_id,file_id)
            self.c.execute("UPDATE pallet_files SET retired_at='',revision=revision+1 WHERE id=?",(file_id,))
            self.event(owner_id,'원본 다시 사용',dict(file_id=file_id,reason=why))

    def file_basis(self,owner_id):
        return [dict(id=f['id'],sha256=f['sha256'],revision=f['revision']) for f in self.files(owner_id)]
