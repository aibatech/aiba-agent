"""Append only to a regular, privately created, singly linked diagnostic file."""
import os
import stat
from contextlib import contextmanager
from pathlib import Path

from tools.host_files import _DESCRIPTOR_PATHS, _parent_descriptor


@contextmanager
def diagnostic_stream(path: Path):
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, 'O_NONBLOCK', 0)
    if _DESCRIPTOR_PATHS:
        with _parent_descriptor(path) as parent:
            fd = os.open(path.name, flags | os.O_NOFOLLOW, 0o600, dir_fd=parent)
    else:
        from tools.windows_paths import pinned_parent, open_append
        # Keep native ancestors pinned until the caller completes its append.
        with pinned_parent(path):
            fd = open_append(path)
            with os.fdopen(fd, 'a', encoding='utf-8') as stream:
                yield stream
        return
    with os.fdopen(fd, 'a', encoding='utf-8') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise PermissionError('Expected a singly linked diagnostic file')
        if not _DESCRIPTOR_PATHS and not os.path.samestat(info, path.lstat()):
            raise PermissionError('Diagnostic file identity changed')
        if _DESCRIPTOR_PATHS:
            if info.st_uid != os.geteuid():
                raise PermissionError('Diagnostic file belongs to another user')
            os.fchmod(fd,0o600)
        yield stream
