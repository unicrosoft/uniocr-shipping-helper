from contextlib import closing
import hashlib
import sqlite3
import pytest
from uni_data.sqlite import connect, inspect, transaction, backup


def test_readonly_missing_does_not_create(tmp_path):
    path = tmp_path / 'absent.db'
    with pytest.raises(sqlite3.Error):
        inspect(path)
    assert not path.exists()


def test_metadata_readonly_and_foreign_keys(tmp_path):
    path = tmp_path / 'test.db'
    with closing(connect(path)) as c:
        c.execute('CREATE TABLE data (value TEXT)')
        c.execute('PRAGMA application_id=123')
        c.execute('PRAGMA user_version=4')
        assert c.execute('PRAGMA foreign_keys').fetchone()[0] == 1
        assert c.execute('PRAGMA synchronous').fetchone()[0] == 2
    before = path.read_bytes()
    assert inspect(path).version == 4 and inspect(path).tables == ('data',)
    with closing(connect(path, readonly=True)) as c:
        with pytest.raises(sqlite3.OperationalError):
            c.execute("INSERT INTO data VALUES ('no')")
    assert path.read_bytes() == before


def test_nested_failure_only_rolls_back_inner_scope(tmp_path):
    with closing(connect(tmp_path / 'test.db')) as c:
        c.execute('CREATE TABLE data (value TEXT)')
        with transaction(c):
            c.execute("INSERT INTO data VALUES ('first')")
            with pytest.raises(ValueError):
                with transaction(c):
                    c.execute("INSERT INTO data VALUES ('discard')")
                    raise ValueError('injected')
            c.execute("INSERT INTO data VALUES ('last')")
        assert [r[0] for r in c.execute('SELECT * FROM data')] == ['first', 'last']
        with pytest.raises(ValueError):
            with transaction(c):
                c.execute("INSERT INTO data VALUES ('discard')")
                raise ValueError('injected')
        assert c.execute('SELECT COUNT(*) FROM data').fetchone()[0] == 2


def test_backup_validation_failure_and_no_overwrite(tmp_path):
    target = tmp_path / 'backup.db'
    with closing(connect(tmp_path / 'test.db')) as c:
        c.execute('CREATE TABLE data (value TEXT)')
        def fail(output):
            raise ValueError('injected validator')
        with pytest.raises(ValueError):
            backup(c, target, validate=fail)
        assert not target.exists() and not list(tmp_path.glob('*.partial'))
        backup(c, target)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        with pytest.raises(FileExistsError):
            backup(c, target)
        assert hashlib.sha256(target.read_bytes()).hexdigest() == digest


def test_uncommitted_connection_backup_fails_without_hanging(tmp_path):
    with closing(connect(tmp_path / 'test.db')) as c:
        c.execute('CREATE TABLE data (value TEXT)')
        c.execute("INSERT INTO data VALUES ('pending')")
        with pytest.raises(sqlite3.OperationalError):
            backup(c, tmp_path / 'backup.db')
        assert c.in_transaction and not (tmp_path / 'backup.db').exists()
        c.rollback()
