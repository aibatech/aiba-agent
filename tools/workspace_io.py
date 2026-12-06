"""Descriptor/handle checked binary reads and non-following tree inventory."""
from contextlib import contextmanager
import os
from pathlib import Path
import stat
from tools.host_files import _parent_descriptor, _DESCRIPTOR_PATHS
from tools.windows_paths import pinned_parent, open_read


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
    pending=[path];count=0
    while pending:
        current=pending.pop()
        marker=current/'.aiba-inventory'
        if _DESCRIPTOR_PATHS:
            with _parent_descriptor(marker) as fd:
                with os.scandir(fd) as iterator:
                    rows=[(entry.name,entry.stat(follow_symlinks=False)) for entry in iterator]
        else:
            with pinned_parent(marker):
                with os.scandir(current) as iterator:
                    rows=[(entry.name,entry.stat(follow_symlinks=False)) for entry in iterator]
        for name,info in sorted(rows):
            child=current/name
            if excluded is not None and child==excluded:continue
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
