"""Resumable offline erasure of identity-attributed runtime records.

Cannot erase unknown-owner legacy files or external copies. Reports those limits
explicitly. The erasure ledger survives restore to prevent database resurrection.
"""
from __future__ import annotations
import hashlib
import json
import os
import tempfile
from pathlib import Path
from sqlite_utils import connect
from tools.workspace_io import binary_reader, atomic_write, unlink_identity
from security.private_file import read_private_text, write_private_text

LEDGER = 'privacy-erasure.json'
# Static identifiers only: caller data is always bound as a SQL parameter.
SCOPES = {
    'conversation_messages': 'user_key', 'conversations': 'user_key',
    'skill_runs': 'owner', 'task_feedback': 'owner',
    'sessions': 'user_key', 'tasks': 'owner', 'memories': 'owner',
    'memory_facts': 'owner', 'approval_challenges': 'principal',
    'workforce_inbox':'owner', 'workforce_inbox_keys':'owner',
    'workforce_agents':'owner', 'workforce_events':'owner',
    'workforce_objective_targets':'owner', 'workforce_objectives':'owner', 'workforce_assignments':'owner',
    'workforce_policy':'owner', 'workforce_contracts':'owner',
    'workforce_attempts':'owner', 'workforce_attempt_history':'owner',
    'workforce_limits':'owner', 'workforce_requirements':'owner', 'workforce_interventions':'owner', 'workforce_costs':'owner', 'workforce_operations':'owner', 'workforce_versions':'owner', 'workforce_reviews':'owner', 'workforce_artifacts':'owner', 'workforce_grants':'owner', 'workforce_deadlines':'owner', 'workforce_alerts':'owner',
}


class OwnerErasure:
    def __init__(self, data_dir, *, include_backups=False):
        self.root = Path(data_dir).resolve()
        self.include_backups = include_backups

    def _databases(self):
        for path in sorted(self.root.glob('*.db')):
            if path.is_symlink(): raise ValueError('Database symlinks cannot be erased')
            with binary_reader(path):pass  # Refuse hard links and special files too.
            yield path

    def _ledger(self):
        path = self.root / LEDGER
        if path.is_symlink(): raise ValueError('Erasure ledger symlinks are forbidden')
        ledger = json.loads(read_private_text(path)) if path.exists() else {'owners': []}
        if not isinstance(ledger, dict) or not isinstance(ledger.get('owners'), list):
            raise ValueError('Invalid erasure ledger; operator recovery required')
        for owner in ledger['owners']:
            self._validate_owner(owner)
        return ledger

    @staticmethod
    def _validate_owner(owner):
        if not isinstance(owner, str) or not owner.strip() or owner == 'shared':
            raise ValueError('Exact non-shared owner identity required')

    @staticmethod
    def _owner_predicate(table, column, owner):
        if table == 'approval_challenges':
            safe="CASE WHEN json_valid(principal) THEN principal ELSE '[]' END"
            return (f"principal=? OR (json_extract({safe}, '$[0]')='supervision' AND json_extract({safe}, '$[1]')=?)", (owner,owner))
        return f'{column}=?', (owner,)

    @staticmethod
    def _snapshot(db, table, where, parameters):
        # SQL identifiers/predicates are internal constants; identities are parameters.
        cursor = db.execute(f'SELECT * FROM {table} WHERE {where}', parameters)
        columns = [item[0] for item in cursor.description]
        def encode(value):
            if isinstance(value, bytes):return {'bytes_hex': value.hex()}
            return value
        records = sorted(json.dumps([encode(v) for v in row], ensure_ascii=True,
                                    separators=(',', ':')) for row in cursor)
        digest = hashlib.sha256(json.dumps([columns, records], separators=(',', ':')).encode()).hexdigest()
        return {'table': table, 'count': len(records), 'sha256': digest}


    @staticmethod
    def _belongs(record, owner, task_ids):
        # Explicit provenance takes precedence over inferred task attribution.
        # Conflicting/malformed identity fields are retained for operator review.
        identities = [record[key] for key in ('owner', 'user_id') if key in record]
        if identities:
            return all(isinstance(identity, str) and identity == owner for identity in identities)
        task_id = record.get('task_id')
        return isinstance(task_id, str) and task_id in task_ids

    def _owned_files(self, owner):
        task_ids = set()
        for database in self._databases():
            with connect(database) as db:
                columns = {r[1] for r in db.execute('PRAGMA table_info(tasks)')}
                if 'owner' in columns:
                    task_ids.update(r[0] for r in db.execute('SELECT id FROM tasks WHERE owner=?', (owner,)))
        files = set()
        roots = (self.root/'profiles', self.root/'vault'/'reflections', self.root/'vault'/'skill_proposals')
        for folder in roots:
            if folder.is_symlink(): raise ValueError('Private file directory symlinks are forbidden')
            if not folder.exists(): continue
            folder.resolve().relative_to(self.root)
            for path in folder.glob('*.json'):
                if path.is_symlink(): raise ValueError('Private file symlinks are forbidden')
                try:
                    record=json.loads(path.read_text(encoding='utf-8'))
                except (ValueError,UnicodeError):
                    continue  # Unattributed legacy files are reported as retained.
                if not isinstance(record,dict):continue
                if self._belongs(record, owner, task_ids):
                    files.add(path)
                    companions = [path.with_suffix('.md')] if folder.name=='reflections' else []
                    if folder.name=='profiles':companions.append(path.with_name(path.stem+'-USER.md'))
                    for companion in companions:
                        if companion.is_symlink():raise ValueError('Private file symlinks are forbidden')
                        if companion.is_file():files.add(companion)
        from privacy.files import selected, read_catalog
        catalog=read_catalog(self.root)
        if any(p.relative_to(self.root).as_posix() in catalog and catalog[p.relative_to(self.root).as_posix()]['owner']!=owner for p in files):
            raise ValueError('Conflicting file provenance requires operator review')
        files.update(selected(self.root,owner))
        return sorted(files)

    def _review_lines(self,owner):
        task_ids=set()
        for database in self._databases():
            with connect(database) as db:
                if 'owner' in {r[1] for r in db.execute('PRAGMA table_info(tasks)')}:
                    task_ids.update(r[0] for r in db.execute('SELECT id FROM tasks WHERE owner=?',(owner,)))
        hashes={hashlib.sha256(t.encode()).hexdigest() for t in task_ids if isinstance(t,str)}
        folders=(self.root/'vault'/'conversation_reviews',self.root/'logs')
        changes=[]
        for folder in folders:
            if folder.is_symlink():raise ValueError('Journal directory symlinks are forbidden')
            if not folder.exists():continue
            folder.resolve().relative_to(self.root)
            for path in folder.glob('*.jsonl'):
                if path.is_symlink():raise ValueError('Journal file symlinks are forbidden')
                keep=[];count=0
                with binary_reader(path) as stream: content=stream.read()
                for line in content.splitlines(keepends=True):
                    try:record=json.loads(line)
                    except (ValueError,UnicodeError):record=None
                    matched=False
                    if isinstance(record,dict):
                        matched=self._belongs(record,owner,task_ids)
                        # Explicit identity disagreement always wins over inference.
                        if not any(k in record for k in ('owner','user_id')):
                            token=record.get('task_id_sha256')
                            matched=matched or (isinstance(token,str) and token in hashes)
                            context=record.get('context')
                            if isinstance(context,dict):matched=matched or self._belongs(context,owner,task_ids)
                    if matched:count+=1
                    else:keep.append(line)
                if count:changes.append((path,b''.join(keep),count))
        return changes

    def preview(self, owner):
        from operations.maintenance import ProfileLease
        with ProfileLease(self.root):return self._preview(owner)

    def _connection_records(self, owner):
        # These operator-authored registries use exact [owner,workspace,id] keys.
        # Unknown legacy formats remain for explicit operator attribution review.
        for name in ('node-devices.json','workforce-adapters.json'):
            path=self.root/name
            try:raw=read_private_text(path)
            except (FileNotFoundError,UnicodeError):continue
            try:records=json.loads(raw)
            except (ValueError,UnicodeError):continue
            if not isinstance(records,dict):continue
            remaining={};count=0
            for key,value in records.items():
                try:scope=json.loads(key)
                except (TypeError,ValueError):scope=None
                consistent=(not isinstance(value,dict) or not any(k in value for k in ('owner','user_id'))
                            or self._belongs(value,owner,set()))
                if isinstance(scope,list) and len(scope)==3 and all(isinstance(v,str) for v in scope) and scope[0]==owner and consistent:
                    count+=1
                else:remaining[key]=value
            if count:yield path,remaining,count,hashlib.sha256(raw.encode('utf-8')).hexdigest()

    def _preview(self, owner):
        self._validate_owner(owner)
        rows = []; legacy = 0
        for path in self._databases():
            with connect(path) as db:
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                for table, column in SCOPES.items():
                    if table not in tables: continue
                    columns = {r[1] for r in db.execute(f'PRAGMA table_info({table})')}
                    if column not in columns:
                        legacy += db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                        continue
                    predicate,parameters=self._owner_predicate(table,column,owner)
                    rows.append({'database': path.name, **self._snapshot(db, table, predicate, parameters)})
                    legacy += db.execute(f'SELECT COUNT(*) FROM {table} WHERE {column} IS NULL OR {column}=\'\' OR {column}=\'shared\'').fetchone()[0]
                for table in ('jobs', 'schedules'):
                    if table in tables:
                        predicate = "json_extract(CASE WHEN json_valid(payload) THEN payload ELSE '{}' END, '$.user_id')=?"
                        rows.append({'database':path.name, **self._snapshot(db, table, predicate, (owner,))})
                        legacy += db.execute(f"SELECT COUNT(*) FROM {table} WHERE json_extract(CASE WHEN json_valid(payload) THEN payload ELSE '{{}}' END, '$.user_id') IS NULL").fetchone()[0]
                if 'tasks' in tables and 'owner' in {r[1] for r in db.execute('PRAGMA table_info(tasks)')}:
                    for dependent in ('task_plans','task_actions'):
                        if dependent in tables:rows.append({'database':path.name, **self._snapshot(db, dependent, 'task_id IN (SELECT id FROM tasks WHERE owner=?)', (owner,))})
                if 'memories' in tables and 'owner' in {r[1] for r in db.execute('PRAGMA table_info(memories)')}:
                    if 'memory_embeddings' in tables:
                        rows.append({'database':path.name, **self._snapshot(db, 'memory_embeddings', 'memory_id IN (SELECT id FROM memories WHERE owner=?)', (owner,))})
                    if 'memory_supersessions' in tables:
                        rows.append({'database':path.name, **self._snapshot(db, 'memory_supersessions', 'old_id IN (SELECT id FROM memories WHERE owner=?) OR new_id IN (SELECT id FROM memories WHERE owner=?)', (owner,owner))})
        reviews=[{'path':p.relative_to(self.root).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'records':count} for p,_,count in self._review_lines(owner)]
        connections=[{'path':p.name,'records':count,'sha256':digest} for p,_,count,digest in self._connection_records(owner)]
        plan = {'connections':connections,'profile':str(self.root),'review_records':reviews,'owner': owner, 'rows': rows, 'unattributed_rows': legacy,
                'files':[{'path':p.relative_to(self.root).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in self._owned_files(owner)],
                'limits': ['Offline operation: stop every profile writer first.',
                           'Unattributed/mixed files and diagnostics, shared installed skills and external copies are retained. Local backup redaction requires include_backups review.',
                           'This erases active identity-attributed database records; it is not complete account or forensic erasure.']}
        selected_paths={item['path'] for item in plan['files']}
        plan['retained_file_inventory']=[p.relative_to(self.root).as_posix() for p in sorted(self.root.rglob('*'))
            if p.is_file() and 'backups' not in p.relative_to(self.root).parts
            and p.relative_to(self.root).as_posix() not in selected_paths
            and p.suffix!='.db' and not p.name.startswith(('privacy-','.aiba-'))]
        if self.include_backups:
            from privacy.backup_redaction import inventory
            plan['backups'] = inventory(self.root)
        plan['include_backups'] = self.include_backups
        plan['confirmation'] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
        return plan

    def erase(self, owner, confirmation):
        from operations.maintenance import ProfileLease
        with ProfileLease(self.root):
            from operations.maintenance import PENDING_PRIVACY
            if (self.root/PENDING_PRIVACY).exists():raise ValueError('Resume interrupted owner erasure first')
            return self._erase(owner,confirmation)

    def _erase(self, owner, confirmation):
        plan = self._preview(owner)
        if confirmation != plan['confirmation']: raise ValueError('Review and confirm the current erasure preview')
        ledger = self._ledger()
        if owner not in ledger['owners']:
            ledger['owners'].append(owner)
            write_private_text(self.root / LEDGER, json.dumps(ledger))
        # Record the approved scope before modifying any owner data.
        from privacy.backup_redaction import write_journal
        write_journal(self.root,{'owner':owner,'backups':plan.get('backups',[]),
                                 'include_backups':self.include_backups})
        return self._finish_erasure(owner)

    def resume(self, owner):
        from operations.maintenance import ProfileLease
        with ProfileLease(self.root):return self._finish_erasure(owner)

    def _finish_erasure(self, owner):
        from privacy.backup_redaction import read_journal, redact_next
        from operations.maintenance import PENDING_PRIVACY
        journal=read_journal(self.root)
        if journal['owner']!=owner or owner not in self._ledger()['owners']:
            raise ValueError('Pending erasure does not belong to this owner')
        while read_journal(self.root)['backups']:
            redact_next(self.root)
        self._erase_records(owner)
        (self.root/PENDING_PRIVACY).unlink()
        return {'active_records_erased':True,'complete_account_erasure':False,
                'remaining':self._preview(owner),'restore_protection':True,
                'backup_records_redacted':journal.get('include_backups',False)}

    def _erase_records(self, owner):
        for path,remaining,_,_ in self._connection_records(owner):
            write_private_text(path,json.dumps(remaining))
        # Rewrite mixed-owner review journals before deleting attribution rows.
        for path,remaining,_ in self._review_lines(owner):
            atomic_write(path, lambda stream: stream.write(remaining))
        for path in self._owned_files(owner):
            with binary_reader(path) as stream:
                identity = os.fstat(stream.fileno())
            unlink_identity(path, identity)
        for path in self._databases():
            with connect(path) as db:
                db.execute('PRAGMA secure_delete=ON')
                db.execute('BEGIN IMMEDIATE')
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'memories' in tables:
                    columns = {r[1] for r in db.execute('PRAGMA table_info(memories)')}
                    if 'owner' in columns:
                        if 'memory_embeddings' in tables:
                            db.execute('DELETE FROM memory_embeddings WHERE memory_id IN (SELECT id FROM memories WHERE owner=?)', (owner,))
                        if 'memory_source_overrides' in tables:
                            db.execute('INSERT OR IGNORE INTO memory_source_overrides SELECT source_path FROM memories WHERE owner=? AND source_path IS NOT NULL', (owner,))
                        if 'memory_supersessions' in tables:
                            db.execute('DELETE FROM memory_supersessions WHERE old_id IN (SELECT id FROM memories WHERE owner=?) OR new_id IN (SELECT id FROM memories WHERE owner=?)', (owner, owner))
                if 'tasks' in tables and 'owner' in {r[1] for r in db.execute('PRAGMA table_info(tasks)')}:
                    for dependent in ('task_plans','task_actions'):
                        if dependent in tables:db.execute(f'DELETE FROM {dependent} WHERE task_id IN (SELECT id FROM tasks WHERE owner=?)',(owner,))
                for table, column in SCOPES.items():
                    if table in tables and column in {r[1] for r in db.execute(f'PRAGMA table_info({table})')}:
                        predicate,parameters=self._owner_predicate(table,column,owner)
                        db.execute(f'DELETE FROM {table} WHERE {predicate}', parameters)
                for table in ('jobs', 'schedules'):
                    if table in tables:
                        db.execute(f"DELETE FROM {table} WHERE json_extract(CASE WHEN json_valid(payload) THEN payload ELSE '{{}}' END, '$.user_id')=?", (owner,))

    def enforce_after_restore(self):
        for owner in self._ledger()['owners']:
            self._erase_records(owner)
