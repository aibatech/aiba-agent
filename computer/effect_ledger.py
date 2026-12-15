"""Node-local replay fences. Only metadata crosses the backup boundary."""
import json
import os
import re
import time
from pathlib import Path

from security.private_file import read_private_text, write_private_text
from sqlite_utils import connect


def private_database(path):
    from tools.windows_paths import private_file
    with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_RDWR,0o600),'wb') as stream:
        private_file(stream.fileno())


class EffectLedger:
    def __init__(self, directory, node_id):
        self.path = directory / 'effects.sqlite'
        self.node_id = node_id
        marker = directory / 'operations.json'
        try:
            old = json.loads(read_private_text(marker))
        except FileNotFoundError:
            old = {'operations': {}, 'nonces': {}}
        if old.get('ledger_version') in (1,2):
            with self.open() as db:
                db.execute('BEGIN IMMEDIATE')
                version=self.check_identity(db)
                if version==1:self.upgrade(db)
            if old.get('ledger_version')!=2:
                write_private_text(marker,json.dumps({'ledger_version':2}))
            return
        if set(old) != {'operations', 'nonces'}:
            raise ValueError('Unknown Node journal format')
        if not self.path.exists():
            private_database(self.path)
        with self.open() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS identity (node TEXT PRIMARY KEY, version INTEGER)')
            db.execute('CREATE TABLE IF NOT EXISTS effects (id TEXT PRIMARY KEY, record TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0)')
            db.execute('CREATE TABLE IF NOT EXISTS nonces (id TEXT PRIMARY KEY, expiry INTEGER NOT NULL)')
            db.execute('INSERT OR IGNORE INTO identity VALUES (?, 1)', (node_id,))
            version=self.check_identity(db)
            if version==1:self.upgrade(db)
            for key, record in old['operations'].items():
                self.merge(db, key, record)
            db.executemany('INSERT OR IGNORE INTO nonces VALUES (?, ?)', old['nonces'].items())
        write_private_text(marker, json.dumps({'ledger_version': 2}))

    def open(self):
        if self.path.is_symlink() or not self.path.is_file():
            raise ValueError('Node effect ledger missing or linked')
        return connect(self.path.as_uri() + '?mode=rw', uri=True)

    def check_identity(self, db, source_node=None):
        rows=db.execute('SELECT node,version FROM identity').fetchall()
        if len(rows)!=1 or rows[0][0]!=(source_node or self.node_id) or rows[0][1] not in (1,2):
            raise ValueError('Wrong Node ledger identity or version')
        return rows[0][1]

    @staticmethod
    def upgrade(db):
        db.execute('CREATE TABLE archive (id TEXT PRIMARY KEY, record TEXT NOT NULL)')
        db.execute('INSERT INTO archive SELECT id,record FROM effects WHERE archived=1')
        db.execute('DELETE FROM effects WHERE archived=1')
        for table in ('effects','archive'):
            db.execute(f"CREATE INDEX {table}_unknown ON {table}(id) WHERE json_extract(record,'$.outcome')='unknown'")
        db.execute('UPDATE identity SET version=2')

    @staticmethod
    def lookup(db,key):
        return db.execute('SELECT record FROM effects WHERE id=? UNION ALL SELECT record FROM archive WHERE id=?',
                          (key,key)).fetchone()

    @classmethod
    def merge(cls, db, key, record):
        if (not isinstance(record,dict) or not re.fullmatch(r'[0-9a-f]{64}',record.get('fingerprint',''))
                or type(record.get('started_at')) is not int or record.get('state') not in ('attempted','finished')
                or record.get('outcome') not in ('unknown','failed','reported_success','verified_success')):
            raise ValueError('Invalid historical operation')
        finished=record['state']=='finished'
        expected={'fingerprint','started_at','state','outcome'} | ({'finished_at'} if finished else set())
        if (set(record)!=expected or (finished and type(record.get('finished_at')) is not int)
                or (not finished and record['outcome']!='unknown')):
            raise ValueError('Invalid historical outcome')
        row=cls.lookup(db,key)
        if row:
            existing = json.loads(row[0])
            if (existing['fingerprint'],existing['started_at']) != (record['fingerprint'],record['started_at']):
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
            row = self.lookup(db,key)
            return json.loads(row[0]) if row else None

    def start(self, key, record):
        with self.open() as db:
            db.execute('BEGIN IMMEDIATE')
            if self.lookup(db,key):raise PermissionError('Operation already attempted')
            db.execute('INSERT INTO effects(id,record) VALUES (?,?)', (key, json.dumps(record)))

    def finish(self, key, record):
        with self.open() as db:
            db.execute('BEGIN IMMEDIATE')
            self.merge(db, key, record)

    def unknown(self):
        with self.open() as db:
            return sum(db.execute(f"SELECT count(*) FROM {table} WHERE json_extract(record,'$.outcome')='unknown'").fetchone()[0]
                       for table in ('effects','archive'))

    def archive(self):
        with self.open() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("INSERT INTO archive SELECT id,record FROM effects WHERE json_extract(record,'$.state')='finished'")
            return db.execute("DELETE FROM effects WHERE json_extract(record,'$.state')='finished'").rowcount

    def backup(self, destination):
        destination = Path(destination).absolute()
        private_database(destination)
        try:
            with self.open() as source, connect(destination) as target:
                source.backup(target)
        except BaseException:
            destination.unlink()
            raise

    def restore(self, source, *, retired_node=None):
        with connect(Path(source).absolute().as_uri() + '?mode=ro', uri=True) as backup, self.open() as db:
            backup.execute('BEGIN')
            version=self.check_identity(backup,retired_node)
            if backup.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError('Damaged backup')
            db.execute('BEGIN IMMEDIATE')
            if retired_node is not None:
                if retired_node==self.node_id or any(db.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone()
                                                     for table in ('effects','archive','nonces')):
                    raise ValueError('Disaster recovery requires a fresh Node identity and empty ledger')
            query='SELECT id,record,archived FROM effects'
            if version==2:query+=' UNION ALL SELECT id,record,1 FROM archive'
            for key, record, archived in backup.execute(query):
                self.merge(db, key, json.loads(record))
                if archived:
                    db.execute('INSERT INTO archive SELECT id,record FROM effects WHERE id=?',(key,))
                    db.execute('DELETE FROM effects WHERE id=?',(key,))
            db.executemany('INSERT INTO nonces VALUES (?,?) ON CONFLICT(id) DO UPDATE SET expiry=max(expiry,excluded.expiry)',
                           backup.execute('SELECT id,expiry FROM nonces WHERE expiry>=?', (int(time.time()),)))
