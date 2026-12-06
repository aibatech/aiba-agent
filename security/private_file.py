"""Atomic private configuration writes; no credentials precede file protection."""
import os
import tempfile
import uuid
from pathlib import Path
from tools.host_files import _parent_descriptor, _DESCRIPTOR_PATHS
from tools.windows_paths import pinned_parent, private_file
from tools.workspace_io import binary_reader


def read_private_text(path):
    with binary_reader((Path(path).parent.resolve() / Path(path).name)) as stream:
        data = stream.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError('Configuration exceeds size limit')
    return data.decode('utf-8')


def write_private_text(path, text):
    path = (Path(path).parent.resolve() / Path(path).name)  # Do not resolve through caller-supplied links.
    with _parent_descriptor(path, create=True) if _DESCRIPTOR_PATHS else pinned_parent(path, create=True) as parent:
        if parent is not None:
            temporary = '.aiba-private-' + uuid.uuid4().hex
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        else:
            fd, temporary = tempfile.mkstemp(prefix='.aiba-private-', dir=path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                private_file(stream.fileno())
                stream.write(text); stream.flush(); os.fsync(stream.fileno())
            os.replace(temporary, path.name if parent is not None else path, src_dir_fd=parent, dst_dir_fd=parent)
        finally:
            try: os.unlink(temporary, dir_fd=parent)
            except FileNotFoundError: pass
