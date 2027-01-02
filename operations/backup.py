"""Verified full-profile snapshots. Restore is an explicitly offline operation."""
from __future__ import annotations
import hashlib
import json
import os
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from sqlite_utils import connect
from tools.workspace_io import binary_reader, tree_entries, atomic_write, unlink_identity
from security.private_file import read_private_text, write_private_text
from operations.maintenance import ProfileLeases, LOCK_NAME, PENDING_RESTORE, PENDING_PRIVACY


class BackupError(RuntimeError):pass


def digest(path):
    h=hashlib.sha256()
    with binary_reader(path) as stream:
        while chunk:=stream.read(1024*1024):h.update(chunk)
    return h.hexdigest()


class BackupManager:
    def __init__(self,data_dir:Path,skills_dir:Path|None=None):
        self.data_dir=data_dir.resolve();self.skills_dir=skills_dir.resolve() if skills_dir else None
        self.root=self.data_dir/'backups';self.root.mkdir(parents=True,exist_ok=True)

    def _sources(self):
        # All inventory is non-following; actual stream opens repeat the checks.
        for path, is_dir in tree_entries(self.data_dir, max_entries=1_000_000, excluded=self.root):
            rel=path.relative_to(self.data_dir)
            if is_dir or path.name in {'approvals.db','privacy-erasure.json','privacy-deletions.db','privacy-files.json',LOCK_NAME,PENDING_RESTORE,PENDING_PRIVACY} or path.name.endswith(('-wal','-shm')):continue
            yield 'data/'+rel.as_posix(),path
        if self.skills_dir:
            entries = list(tree_entries(self.skills_dir, max_entries=1_000_000))
            installed = {path.parent for path,is_dir in entries if not is_dir and
                         len(path.relative_to(self.skills_dir).parts)==2 and path.name in {'skill.json','SKILL.md'}}
            for path,is_dir in entries:
                if not is_dir and any(folder in path.parents for folder in installed):
                    yield 'skills/'+path.relative_to(self.skills_dir).as_posix(),path

    @staticmethod
    def _copy(source, target):
        with binary_reader(source) as stream:
            return atomic_write(target, lambda output: shutil.copyfileobj(stream, output))

    def create(self,label=None):
        with ProfileLeases(self.data_dir,self.skills_dir):return self._create(label)

    def _create(self,label=None):
        if (self.data_dir/PENDING_PRIVACY).exists():raise BackupError('Resume interrupted privacy maintenance before backup')
        if (self.data_dir/PENDING_RESTORE).exists():raise BackupError("Recover the interrupted restore before creating another backup")
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ');bid=f'{stamp}-{uuid.uuid4().hex[:8]}'
        with tempfile.TemporaryDirectory(prefix='aiba-backup-',dir=self.root) as temp:
            stage=Path(temp);files=[]
            for name,source in self._sources():
                target=stage/name;target.parent.mkdir(parents=True,exist_ok=True)
                if source.suffix=='.db':
                    with connect(source) as src,connect(target) as dst:src.backup(dst)
                    with connect(target) as db:
                        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise BackupError('Database integrity failed')
                else:self._copy(source,target)
                files.append({'name':name,'sha256':digest(target),'bytes':target.stat().st_size})
            manifest={'format':2,'backup_id':bid,'created_at':datetime.now(timezone.utc).isoformat(),'label':label,'files':files}
            write_private_text(stage/'manifest.json',json.dumps(manifest,indent=2))
            os.replace(stage,self.root/bid)
        return manifest

    def _target(self,name,version):
        if not isinstance(name,str) or '\\' in name or ':' in name:raise BackupError('Unsafe backup entry')
        parts=PurePosixPath(name).parts
        if not parts or name.startswith('/') or any(x in {'.','..'} for x in name.split('/')):raise BackupError('Unsafe backup entry')
        if version==1:
            if len(parts)!=1 or (not name.endswith('.db') and name!='setup.json'):raise BackupError('Invalid legacy entry')
            root=self.data_dir;relative=parts
        elif version==2:
            if len(parts)<2:raise BackupError('Invalid backup entry')
            if parts[0]=='data':root=self.data_dir
            elif parts[0]=='skills' and self.skills_dir is not None:root=self.skills_dir
            else:raise BackupError('Unknown or unconfigured backup root')
            relative=parts[1:]
            if parts[0]=='skills' and len(relative)<2:raise BackupError('Only installed skill directories may be restored')
        else:raise BackupError('Unsupported backup format')
        if relative[0]=='backups' or relative[-1] in {'approvals.db','privacy-erasure.json','privacy-deletions.db','privacy-files.json',LOCK_NAME,PENDING_RESTORE,PENDING_PRIVACY} or relative[-1].endswith(('-wal','-shm')):raise BackupError('Forbidden restore entry')
        target=root.joinpath(*relative)
        for node in (target,*target.parents):
            if node==root.parent:break
            if node.is_symlink():raise BackupError('Restore symlinks are forbidden')
        target.resolve().relative_to(root.resolve())
        return target

    def _manifest(self,bid):
        folder=self._folder(bid);path=folder/'manifest.json'
        if path.is_symlink():raise BackupError('Manifest symlinks are forbidden')
        data=json.loads(read_private_text(path))
        if not isinstance(data.get('files'),list):raise BackupError('Invalid backup manifest')
        return folder,data

    def verify(self,bid):
        if (self.data_dir/PENDING_PRIVACY).exists():raise BackupError('Resume interrupted privacy maintenance before verification or restore')
        folder,manifest=self._manifest(bid)
        return self._verify_folder(folder,manifest,bid)

    def _verify_folder(self,folder,manifest,bid):
        expected={item['name'] for item in manifest['files']} | {'manifest.json'}
        for node,is_dir in tree_entries(folder,max_entries=1_000_000):
            if not is_dir and node.relative_to(folder).as_posix() not in expected:
                raise BackupError('Unmanifested backup file; explicit operator review required')
        seen=set()
        for item in manifest['files']:
            name=item['name'];target=self._target(name,manifest.get('format'))
            if str(target) in seen:raise BackupError('Duplicate restore target')
            seen.add(str(target));path=folder/name
            for node in (path,*path.parents):
                if node==folder.parent:break
                if node.is_symlink():raise BackupError('Backup symlinks are forbidden')
            if not path.is_file() or digest(path)!=item['sha256']:raise BackupError(f'Backup verification failed: {name}')
            if path.suffix=='.db':
                with connect(path) as db:
                    if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise BackupError('Database is corrupt')
        return {'verified':True,'backup_id':bid,'files':len(seen)}

    def restore(self,bid,confirm):
        with ProfileLeases(self.data_dir,self.skills_dir):return self._restore(bid,confirm)

    def _restore(self,bid,confirm):
        if confirm!=bid:raise BackupError('Restore confirmation must exactly match backup_id')
        self.verify(bid);folder,manifest=self._manifest(bid)
        pending=self.data_dir/PENDING_RESTORE
        if pending.is_symlink():raise BackupError('Unsafe restore marker')
        was_pending=pending.exists()
        safety={'backup_id':None} if was_pending else self._create('automatic pre-restore safety backup')
        # Stage every replacement before changing live files. Roll back any
        # replacements if an OS error interrupts the commit. Stop all writers first.
        staged=[];committed=[]
        with tempfile.TemporaryDirectory(prefix='aiba-restore-',dir=self.root) as tmp:
            stage=Path(tmp)
            for index,item in enumerate(manifest['files']):
                target=self._target(item['name'],manifest['format']);source=folder/item['name']
                replacement=stage/f'{index}.new';old=stage/f'{index}.old'
                self._copy(source,replacement)
                if digest(replacement)!=item['sha256']:raise BackupError('Backup changed during staging')
                existed=target.exists()
                if existed:self._copy(target,old)
                staged.append((target,replacement,old,existed))
            write_private_text(pending,bid)
            try:
                for entry in staged:
                    target,replacement,old,existed=entry
                    identity=self._copy(replacement,target)
                    committed.append((entry,identity))
            except Exception:
                rollback_complete=True
                for (target,replacement,old,existed),identity in reversed(committed):
                    try:
                        if existed:self._copy(old,target)
                        else:unlink_identity(target,identity)
                    except OSError:rollback_complete=False
                # Keep runtime fenced if recovery could not restore all entries.
                if rollback_complete and not was_pending:pending.unlink(missing_ok=True)
                raise
        approval_db=self.data_dir/'approvals.db'
        if approval_db.exists():
            with connect(approval_db) as db:db.execute('DELETE FROM approval_challenges')
        # A snapshot may predate revocation. Require reprovisioning before
        # workers can reconnect, and keep restored dispatches offline.
        workforce=self.data_dir/'workforce.db'
        if workforce.exists():
            with connect(workforce) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='workforce_inbox_keys'").fetchone():
                    db.execute('DELETE FROM workforce_inbox_keys')
                    db.execute("UPDATE workforce_agents SET enabled=0,generation=generation+1 WHERE integration='inbox'")
        from privacy.erasure import OwnerErasure
        OwnerErasure(self.data_dir).enforce_after_restore()
        from privacy.memory_deletions import enforce
        enforce(self.data_dir)
        pending.unlink(missing_ok=True)
        return {'restored':True,'backup_id':bid,'safety_backup_id':safety['backup_id']}

    def list(self):
        result=[]
        for path in sorted(self.root.iterdir(),reverse=True):
            try:result.append(self._manifest(path.name)[1])
            except (OSError,ValueError,BackupError):continue
        return result

    def _folder(self,bid):
        if not isinstance(bid,str) or not bid or '/' in bid or '\\' in bid or ':' in bid or bid.startswith('.'):raise BackupError('Invalid backup id')
        folder=self.root/bid
        if folder.is_symlink() or not folder.is_dir():raise BackupError('Backup not found or unsafe')
        return folder
