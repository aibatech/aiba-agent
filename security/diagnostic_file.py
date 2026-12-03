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
        # Check reparse points, including directory junctions, before opening.
        for entry in (path, *path.parents):
            try:
                info = entry.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise PermissionError('Unsafe diagnostic path')
        fd = os.open(path, flags | getattr(os,'O_BINARY',0), 0o600)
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
