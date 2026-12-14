"""Node-local replay fences. Only metadata crosses the backup boundary."""
import json
import os
import time
from pathlib import Path

from security.private_file import read_private_text, write_private_text
from sqlite_utils import connect


class EffectLedger:
    def __init__(self, directory, node_id):
        self.path = directory / 'effects.sqlite'
        self.node_id = node_id
        marker = directory / 'operations.json'
        try:
            old = json.loads(read_private_text(marker))
        except FileNotFoundError:
            old = {'operations': {}, 'nonces': {}}
        if old.get('ledger_version') == 1:
            with self.open() as db:
                self.check_identity(db)
            return
        if set(old) != {'operations', 'nonces'}:
            raise ValueError('Unknown Node journal format')
        if not self.path.exists():
            self.path.touch(mode=0o600, exist_ok=False)
        with self.open() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS identity (node TEXT PRIMARY KEY, version INTEGER)')
            db.execute('CREATE TABLE IF NOT EXISTS effects (id TEXT PRIMARY KEY, record TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0)')
            db.execute('CREATE TABLE IF NOT EXISTS nonces (id TEXT PRIMARY KEY, expiry INTEGER NOT NULL)')
            db.execute('INSERT OR IGNORE INTO identity VALUES (?, 1)', (node_id,))
            self.check_identity(db)
            for key, record in old['operations'].items():
                self.merge(db, key, record)
            db.executemany('INSERT OR IGNORE INTO nonces VALUES (?, ?)', old['nonces'].items())
        write_private_text(marker, json.dumps({'ledger_version': 1}))

    def open(self):
        if self.path.is_symlink() or not self.path.is_file():
            raise ValueError('Node effect ledger missing or linked')
        return connect(self.path.as_uri() + '?mode=rw', uri=True)

    def check_identity(self, db):
        if db.execute('SELECT node,version FROM identity').fetchall() != [(self.node_id, 1)]:
            raise ValueError('Wrong Node ledger identity or version')

    @staticmethod
    def merge(db, key, record):
        row = db.execute('SELECT record FROM effects WHERE id=?', (key,)).fetchone()
        if row:
            existing = json.loads(row[0])
            if existing['fingerprint'] != record['fingerprint']:
                raise ValueError('Conflicting Node operation fingerprint')
            if existing['state'] == 'finished':
                if record['state'] == 'finished' and record != existing:
                    raise ValueError('Conflicting historical outcomes')
                return
        db.execute('INSERT INTO effects(id,record) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET record=excluded.record',
                   (key, json.dumps(record, separators=(',', ':'))))

    def nonce(self, digest, expires, now):
        with self.open() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM nonces WHERE expiry < ?', (now,))
            if db.execute('SELECT count(*) FROM nonces').fetchone()[0] >= 4096:
                raise PermissionError('Replay capacity exceeded')
            if not db.execute('INSERT OR IGNORE INTO nonces VALUES (?,?)', (digest, expires)).rowcount:
                raise PermissionError('Replayed Node request')

    def get(self, key):
        with self.open() as db:
            row = db.execute('SELECT record FROM effects WHERE id=?', (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def start(self, key, record):
        with self.open() as db:
            db.execute('INSERT INTO effects(id,record) VALUES (?,?)', (key, json.dumps(record)))

    def finish(self, key, record):
        with self.open() as db:
            self.merge(db, key, record)

    def unknown(self):
        with self.open() as db:
            return db.execute("SELECT count(*) FROM effects WHERE json_extract(record,'$.outcome')='unknown'").fetchone()[0]

    def archive(self):
        with self.open() as db:
            return db.execute("UPDATE effects SET archived=1 WHERE archived=0 AND json_extract(record,'$.state')='finished'").rowcount

    def backup(self, destination):
        destination = Path(destination).absolute()
        destination.touch(mode=0o600, exist_ok=False)
        try:
            with self.open() as source, connect(destination) as target:
                source.backup(target)
        except BaseException:
            destination.unlink()
            raise

    def restore(self, source):
        with connect(Path(source).absolute().as_uri() + '?mode=ro', uri=True) as backup, self.open() as db:
            backup.execute('BEGIN')
            self.check_identity(backup)
            if backup.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError('Damaged backup')
            db.execute('BEGIN IMMEDIATE')
            for key, record, archived in backup.execute('SELECT id,record,archived FROM effects'):
                self.merge(db, key, json.loads(record))
                if archived:
                    db.execute('UPDATE effects SET archived=1 WHERE id=?', (key,))
            db.executemany('INSERT INTO nonces VALUES (?,?) ON CONFLICT(id) DO UPDATE SET expiry=max(expiry,excluded.expiry)',
                           backup.execute('SELECT id,expiry FROM nonces WHERE expiry>=?', (int(time.time()),)))
