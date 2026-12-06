"""Descriptor/handle checked binary reads and non-following tree inventory."""
from contextlib import contextmanager
import os
from pathlib import Path
import stat
import tempfile
import uuid
from tools.host_files import _parent_descriptor, _DESCRIPTOR_PATHS
from tools.windows_paths import pinned_parent, open_read, private_file


@contextmanager
def binary_reader(path: Path):
    if _DESCRIPTOR_PATHS:
        with _parent_descriptor(path) as parent:
            fd=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
            with os.fdopen(fd,'rb') as stream:
                info=os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:raise PermissionError('Regular singly linked file required')
                yield stream
    else:
        with pinned_parent(path):
            fd=open_read(path) if os.name=='nt' else os.open(path,os.O_RDONLY)
            with os.fdopen(fd,'rb') as stream:
                info=os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:raise PermissionError('Regular singly linked file required')
                yield stream


def tree_entries(path: Path, max_entries=10000, excluded=None):
    """Inventory relative paths only; opening a later file repeats all guards."""
    excluded_paths=set(excluded) if isinstance(excluded,(set,frozenset,list,tuple)) else {excluded}
    pending=[path];count=0
    def inventory(iterator):
        rows=[]
        for entry in iterator:
            if len(rows)+count >= max_entries:
                raise ValueError('Tree exceeds maximum entry count')
            # Windows DirEntry.stat reports zero link counts. Ask os.stat for
            # native metadata while its parent is pinned; stream opens recheck it.
            info = os.stat(entry.path, follow_symlinks=False) if os.name=='nt' else entry.stat(follow_symlinks=False)
            rows.append((entry.name,info))
        return rows
    while pending:
        current=pending.pop()
        marker=current/'.aiba-inventory'
        if _DESCRIPTOR_PATHS:
            with _parent_descriptor(marker) as fd:
                with os.scandir(fd) as iterator:
                    rows=inventory(iterator)
        else:
            with pinned_parent(marker):
                with os.scandir(current) as iterator:
                    rows=inventory(iterator)
        for name,info in sorted(rows):
            child=current/name
            if child in excluded_paths:continue
            count+=1
            if count>max_entries:raise ValueError('Tree exceeds maximum entry count')
            if stat.S_ISDIR(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400:
                yield child,True
                pending.append(child)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink==1 and not getattr(info,'st_file_attributes',0)&0x400:
                yield child,False
            else:raise PermissionError('Linked or special tree entry refused')


def unlink_identity(path, identity):
    """Remove only our own unchanged directory entry, using a pinned parent."""
    with _parent_descriptor(path) if _DESCRIPTOR_PATHS else pinned_parent(path) as parent:
        info = os.stat(path.name if parent is not None else path, dir_fd=parent, follow_symlinks=False)
        if not os.path.samestat(info, identity):
            raise PermissionError('Filesystem entry changed')
        os.unlink(path.name if parent is not None else path, dir_fd=parent)


def atomic_write(p: Path, writer):
    # Replace the directory entry, never truncate an existing inode that may
    # also be reachable through an outside hard link.
    if _DESCRIPTOR_PATHS:
        with _parent_descriptor(p, create=True) as parent:
            temporary='.aiba-write-'+uuid.uuid4().hex
            fd=os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    private_file(stream.fileno())
                    writer(stream);stream.flush();os.fsync(stream.fileno())
                    identity=os.fstat(stream.fileno())
                os.replace(temporary, p.name, src_dir_fd=parent, dst_dir_fd=parent)
            finally:
                try:os.unlink(temporary, dir_fd=parent)
                except FileNotFoundError:pass
    else:
        with pinned_parent(p,create=True):
            p.parent.mkdir(parents=True, exist_ok=True)
            fd,temporary=tempfile.mkstemp(prefix='.aiba-write-',dir=p.parent)
            try:
                with os.fdopen(fd,'wb') as stream:
                    private_file(stream.fileno())
                    writer(stream);stream.flush();os.fsync(stream.fileno())
                    identity=os.fstat(stream.fileno())
                os.replace(temporary,p)
            finally:Path(temporary).unlink(missing_ok=True)
    return identity
