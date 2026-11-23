"""Explicit-path shipping persistence API; does not load an application or OCR model."""
from contextlib import closing
from pathlib import Path
import sqlite3

from .sqlite import connect, inspect
from .shipping_store import ShippingStore, ShippingError, SCHEMA_VERSION, _check_database


class MigrationRequired(ShippingError):
    """The caller must explicitly opt in before upgrading an older database."""

    def __init__(self, version):
        self.version = version
        self.target_version = SCHEMA_VERSION
        super().__init__('이전 형식의 출고 자료입니다. 원본은 변경하지 않았습니다. 백업 후 전환을 명시적으로 요청해야 열 수 있습니다.')


class Database:
    """Shipping repository with explicit creation/upgrade and owned connection.

    Use one instance per thread. Returned records are detached editable copies;
    save checks their original version. An older supported file is not modified
    unless upgrade=True; the existing application upgrader creates its backup.
    """

    def __init__(self, path, *, create=False, upgrade=False):
        self.path = Path(path)
        self._store = None
        if self.path.exists():
            try:
                with closing(connect(self.path, readonly=True)) as connection:
                    _check_database(connection)
                    version = connection.execute('PRAGMA user_version').fetchone()[0]
            except (OSError, sqlite3.Error) as exc:
                raise ShippingError('출고 데이터를 읽지 못했습니다. 기존 파일은 변경하지 않았습니다.') from exc
            if version < SCHEMA_VERSION and not upgrade:
                raise MigrationRequired(version)
        elif not create:
            raise ShippingError('출고 데이터 파일이 없습니다. 새 데이터 생성은 별도로 요청해 주세요.')
        self._store = ShippingStore(self.path, upgrade=upgrade)

    @property
    def migration_backup(self):
        return self._backend().migration_backup

    def _backend(self):
        if self._store is None:
            raise ShippingError('닫힌 데이터입니다. 다시 열어 주세요.')
        return self._store

    def close(self):
        if self._store is not None:
            self._store.close()
            self._store = None

    def __enter__(self):
        self._backend()
        return self

    def __exit__(self, *exc):
        self.close()

    def metadata(self):
        self._backend()
        return inspect(self.path)

    @property
    def references(self):
        return self._backend().references

    @property
    def catalog(self):
        return self._backend().catalog

    @property
    def movements(self):
        return self._backend().movements

    @property
    def sales(self):
        return self._backend().sales

    @property
    def pallets(self):
        return self._backend().pallets

    def company_choices(self, record=None, *, selectable=False):
        return self._backend().company_choices(record, selectable=selectable)

    def get(self, identifier):
        return self._backend().get(identifier)

    def save(self, record, action='출고 수정'):
        return self._backend().save(record, action)

    def list(self, *, on_date=None, query='', status=None, undated=False, dispatch_policy=None, identifiers=None):
        return self._backend().list(on_date=on_date, query=query, status=status,
                                    undated=undated, dispatch_policy=dispatch_policy, identifiers=identifiers)

    def history(self, identifier):
        return self._backend().history(identifier)

    def register_request(self, record, evidence, *, automatic=False):
        return self._backend().register_request(record, evidence, automatic=automatic)

    def register_requests(self, registrations, *, automatic=True):
        return self._backend().register_requests(registrations, automatic=automatic)

    def request_evidence(self, identifier):
        return self._backend().request_evidence(identifier)

    def has_request(self, identifier):
        return self._backend().has_request(identifier)

    def intake(self, identifier):
        return self._backend().intake(identifier)

    def pending_intake_count(self):
        return self._backend().pending_intake_count()

    def begin_proof_ocr(self, record, identifier, *, restart=False):
        from .proof_review import start
        return start(self._backend(),record,identifier,restart=restart)

    def finish_proof_ocr(self, shipment_id, identifier, run, *, raw=None, state='ready'):
        from .proof_review import finish
        return finish(self._backend(),shipment_id,identifier,run,raw=raw,state=state)

    def proof_review(self, shipment_id, identifier, *, run_id=None):
        from .proof_review import read
        return read(self._backend(),shipment_id,identifier,run_id=run_id)

    def confirm_proof_review(self, record, identifier, **verification):
        from .proof_review import confirm
        return confirm(self._backend(),record,identifier,**verification)

    def proof_warnings(self, identifiers=None):
        from .proof_review import summaries
        return summaries(self._backend(),identifiers)

    def review_request(self, record, assignments=()):
        return self._backend().review_request(record, assignments)

    def dictionary_entries(self):
        return self._backend().dictionary_entries()

    def approve_dictionary(self, kind, expression, target, *, identifier=None, revision=0):
        return self._backend().approve_dictionary(kind, expression, target, identifier=identifier, revision=revision)

    def delete_dictionary(self, identifier, revision):
        return self._backend().delete_dictionary(identifier, revision)

    def dispatch_plan(self, identifier):
        return self._backend().dispatch_plan(identifier)

    def save_dispatch_plan(self, identifier, day, clock, *, revision=0, shipment_version):
        return self._backend().save_dispatch_plan(identifier, day, clock, revision=revision, shipment_version=shipment_version)

    def dispatch_history(self, identifier):
        return self._backend().dispatch_history(identifier)

    def trash_entries(self):
        return self._backend().trash_entries()

    def set_trashed(self, identifier, version, trashed):
        return self._backend().set_trashed(identifier, version, trashed)

    def query(self, spec, *, policy=None):
        from .shipping_query import fetch
        return fetch(self._backend(), spec, policy=policy)

    def dispatch_draft(self, identifier):
        from .jl_storage import read
        return read(self._backend(), identifier)

    def dispatch_confirmation(self, identifier):
        from .jl_storage import read
        return read(self._backend(), identifier, confirmation=True)

    def save_dispatch_draft(self, record, draft, revision):
        from .jl_storage import save_draft
        return save_draft(self._backend(), record, draft, revision)

    def record_dispatch_copy(self, record, draft, revision):
        from .jl_storage import copied
        return copied(self._backend(), record, draft, revision)

    def save_dispatch_confirmation(self, record, value, revision):
        from .jl_storage import save_confirmation
        return save_confirmation(self._backend(), record, value, revision)

    def dispatch_events(self, identifier):
        from .jl_storage import history
        return history(self._backend(), identifier)

    def proof_context(self, record):
        from .proof_storage import context
        return context(self._backend(), record)

    def set_pallet(self, record, state, revision):
        from .proof_storage import set_pallet
        return set_pallet(self._backend(), record, state, revision)

    def add_proofs(self, record, kind, files):
        from .proof_storage import add
        return add(self._backend(), record, kind, files)

    def proofs(self, identifier, *, deleted=False):
        from .proof_storage import listing
        return listing(self._backend(), identifier, deleted=deleted)

    def proof(self, shipment_id, identifier):
        from .proof_storage import load
        return load(self._backend(), shipment_id, identifier)

    def set_proof_trashed(self, record, identifier, revision, *, restore=False):
        from .proof_storage import trash
        return trash(self._backend(), record, identifier, revision, restore=restore)

    def delivery(self, identifier):
        from .delivery_storage import read
        return read(self._backend(), identifier)

    def set_delivery_completed(self, record, completed, revision):
        from .delivery_storage import set_completed
        return set_completed(self._backend(), record, completed, revision)

    def backup(self, destination):
        return self._backend().backup(destination)

    def restore(self, source):
        """Explicit replacement, using existing validated restore and recovery backup."""
        return self._backend().restore(source)
