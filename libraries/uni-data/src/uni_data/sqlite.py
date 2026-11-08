"""Small SQLite infrastructure, using only Python's standard library.

No default path, application schema, GUI, OCR or network operations.
Connections remain thread-affine; callers own and close them.
"""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3
from uuid import uuid4


@dataclass(frozen=True)
class Metadata:
    application_id: int
    version: int
    tables: tuple[str, ...]


def connect(path, *, readonly=False):
    path = Path(path)
    connection = sqlite3.connect(
        path.resolve().as_uri() + '?mode=ro' if readonly else str(path),
        uri=readonly, timeout=3,
    )
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    if not readonly:
        connection.execute('PRAGMA synchronous=FULL')
    return connection


def inspect(path):
    """Read schema metadata without creating, upgrading or editing the file."""
    with closing(connect(path, readonly=True)) as connection:
        return Metadata(
            connection.execute('PRAGMA application_id').fetchone()[0],
            connection.execute('PRAGMA user_version').fetchone()[0],
            tuple(row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")),
        )


@contextmanager
def transaction(connection, *, error_type=None):
    """Atomic write, retaining the application's existing nested-savepoint rules."""
    nested = connection.in_transaction
    savepoint = 'shipping_' + uuid4().hex
    try:
        connection.execute('SAVEPOINT ' + savepoint if nested else 'BEGIN IMMEDIATE')
        yield
        if nested:
            connection.execute('RELEASE SAVEPOINT ' + savepoint)
        else:
            connection.commit()
    except Exception as exc:
        if nested:
            connection.execute('ROLLBACK TO SAVEPOINT ' + savepoint)
            connection.execute('RELEASE SAVEPOINT ' + savepoint)
        else:
            connection.rollback()
        if error_type is not None and isinstance(exc, sqlite3.Error):
            raise error_type('저장하지 못했습니다. 다른 창의 작업 종료와 저장 공간을 확인한 뒤 다시 시도해 주세요. 이전 저장 내용은 유지됩니다.') from exc
        raise


def backup(connection, destination, *, validate=None):
    """Publish a checked SQLite backup atomically without overwriting any file."""
    if connection.in_transaction:
        raise sqlite3.OperationalError('Commit or roll back before backing up this connection.')
    target = Path(destination)
    if target.exists():
        raise FileExistsError(target.name)
    partial = target.with_name(target.name + '.' + uuid4().hex + '.partial')
    try:
        with closing(connect(partial)) as output:
            connection.backup(output)
            if validate is not None:
                validate(output)
        if os.name == 'nt':
            os.rename(partial, target)
        else:
            os.link(partial, target)
    finally:
        if partial.exists():
            partial.unlink()
    return target
