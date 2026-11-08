"""Verify a private format-4 COPY. Never discovers or opens a production DB.

Only row counts and SHA256 digests are written. Source documents/SQL dumps and
row values remain in memory, and the input copy is read-only and kept unchanged.
"""
import argparse
from contextlib import closing
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'libraries/uni-data/src'), str(ROOT / 'libraries/uniocr/src')]
from uni_data import Database, MigrationRequired
from uni_data.sqlite import connect, inspect


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def tables(path, names=None):
    result = {}
    with closing(connect(path, readonly=True)) as c:
        selected = names or inspect(path).tables
        for table in selected:
            quoted = '"' + table.replace('"', '""') + '"'
            digest = hashlib.sha256()
            count = 0
            for row in c.execute('SELECT rowid,* FROM ' + quoted + ' ORDER BY rowid'):
                # Include exact BLOB bytes, text, types, rowid and physical order.
                digest.update(repr(tuple(row)).encode('utf-8'))
                digest.update(b'\n')
                count += 1
            schema = c.execute('SELECT sql FROM sqlite_master WHERE name=?', (table,)).fetchone()[0]
            result[table] = {'count': count, 'sha256': digest.hexdigest(),
                             'schema_sha256': hashlib.sha256(schema.encode()).hexdigest()}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--copy', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    source, output = Path(args.copy).resolve(), Path(args.output).resolve()
    if (not source.is_relative_to(ROOT / '.local') or not output.is_relative_to(ROOT / 'verification')
            or source == output or output.exists()):
        raise ValueError('Use a private .local COPY and a new verification directory.')
    before_hash = sha(source)
    assert inspect(source).version == 4
    before = tables(source)
    output.mkdir(parents=True)
    work = output / 'private'
    work.mkdir()
    working = work / 'upgrade-copy.sqlite3'
    shutil.copy2(source, working)
    unchanged = sha(working)
    try:
        try:
            Database(working)
        except MigrationRequired:
            pass
        else:
            raise AssertionError('Implicit migration was not rejected')
        assert sha(working) == unchanged
        with Database(working, upgrade=True) as db:
            assert db.metadata().version == 6
            assert tables(working, before) == before
            backup = db.migration_backup
            assert backup and inspect(backup).version == 4
            assert tables(backup) == before
            records = db.list()
            detached = {r['id']: asdict(db.get(r['id'])) for r in records}
            archive_hashes = {r['id']: hashlib.sha256(repr(db.request_evidence(r['id'])).encode()).hexdigest()
                              for r in records}
            for row in records:
                db.history(row['id'])
                db.proofs(row['id'])
                db.delivery(row['id'])
            db.backup(work / 'upgraded-backup.sqlite3')
        with Database(working) as reopened:
            assert {r['id']: asdict(reopened.get(r['id'])) for r in reopened.list()} == detached
            assert {r['id']: hashlib.sha256(repr(reopened.request_evidence(r['id'])).encode()).hexdigest()
                    for r in reopened.list()} == archive_hashes
            assert tables(working, before) == before
        after_tables = inspect(working).tables
        assert sha(source) == before_hash
        report = {'passed': True, 'input_version': 4, 'output_version': 6,
                  'input_copy_unchanged': True, 'implicit_upgrade_blocked': True,
                  'old_tables_identical_including_rowid_and_blobs': True,
                  'migration_backup_version': 4, 'migration_backup_logically_identical': True,
                  'reopen_records_and_originals_identical': True,
                  'before_tables': before, 'new_tables': sorted(set(after_tables) - set(before)),
                  'production_database_opened': False, 'source_values_logged': False}
        (output / 'summary.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({k: v for k, v in report.items() if k not in ('before_tables',)}, ensure_ascii=True))
    finally:
        # All paths here were created under the checked, fresh verification directory.
        shutil.rmtree(work)
    assert sha(source) == before_hash


if __name__ == '__main__':
    main()
