"""Safe SQLite backup/verify/restore helper for the Info Station usage ledger.

Examples:
  python gateway/ledger_backup.py backup /var/data/station.sqlite /var/data/backups/station.sqlite
  python gateway/ledger_backup.py verify /var/data/backups/station.sqlite
  python gateway/ledger_backup.py restore /var/data/backups/station.sqlite /var/data/restored.sqlite
"""
import argparse
import os
import sqlite3
import sys


def integrity(path):
    uri = 'file:' + os.path.abspath(path).replace('?', '%3f') + '?mode=ro'
    con = sqlite3.connect(uri, uri=True, timeout=30)
    try:
        result = con.execute('pragma integrity_check').fetchone()[0]
        if result != 'ok':
            raise RuntimeError('SQLite integrity_check failed: ' + str(result))
        tables = {r[0] for r in con.execute(
            "select name from sqlite_master where type='table'")}
        required = {'tasks', 'request_events', 'ledger_meta'}
        if not required.issubset(tables):
            raise RuntimeError('SQLite ledger schema is incomplete')
        meta = dict(con.execute('select key,value from ledger_meta').fetchall())
        return {'integrity': result, 'schema_version': meta.get('schema_version'),
                'ledger_id': meta.get('ledger_id'),
                'event_count': con.execute('select count(*) from request_events').fetchone()[0],
                'task_count': con.execute('select count(*) from tasks').fetchone()[0]}
    finally:
        con.close()


def backup(source, destination):
    if not os.path.isfile(source):
        raise FileNotFoundError(source)
    if os.path.exists(destination):
        raise FileExistsError('Refusing to overwrite backup: ' + destination)
    os.makedirs(os.path.dirname(os.path.abspath(destination)), exist_ok=True)
    src = sqlite3.connect('file:' + os.path.abspath(source) + '?mode=ro',
                          uri=True, timeout=30)
    dst = sqlite3.connect(destination, timeout=30)
    try:
        src.backup(dst, pages=256, sleep=0.05)
        dst.commit()
    finally:
        dst.close()
        src.close()
    return integrity(destination)


def restore(source, destination):
    if os.path.exists(destination):
        raise FileExistsError('Refusing to overwrite restore target: ' + destination)
    report = integrity(source)
    os.makedirs(os.path.dirname(os.path.abspath(destination)), exist_ok=True)
    src = sqlite3.connect('file:' + os.path.abspath(source) + '?mode=ro',
                          uri=True, timeout=30)
    dst = sqlite3.connect(destination, timeout=30)
    try:
        src.backup(dst, pages=256, sleep=0.05)
        dst.commit()
    finally:
        dst.close()
        src.close()
    restored = integrity(destination)
    if restored != report:
        os.unlink(destination)
        raise RuntimeError('Restored ledger verification differs from backup')
    return restored


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('backup', 'verify', 'restore'))
    parser.add_argument('source')
    parser.add_argument('destination', nargs='?')
    args = parser.parse_args()
    if args.action == 'verify':
        if args.destination:
            parser.error('verify accepts only a source path')
        result = integrity(args.source)
    else:
        if not args.destination:
            parser.error(args.action + ' requires a destination path')
        result = backup(args.source, args.destination) if args.action == 'backup' else restore(args.source, args.destination)
    print(result)


if __name__ == '__main__':
    main()


# Public CLI helper name used by tests and operators.
verify = integrity
