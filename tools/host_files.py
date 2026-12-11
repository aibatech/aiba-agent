"""Approval-gated host filesystem access for an owner-controlled AIBA session.

These tools are intentionally separate from the sandbox. Mutations require exact
registry approvals; they never execute files or silently broaden access. The ToolRegistry approval prompt includes the requested
path/query before each operation.
"""
from __future__ import annotations

import os
import stat
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .base import ToolResult
from .windows_paths import pinned_parent, open_read

_SENSITIVE_PARTS = {
    ".ssh", ".gnupg", ".aws", ".azure", ".kube", "keychains",
    "login keychain-db", "credentials", "secrets",
}
_MAX_READ = 200_000
_MAX_RESULTS = 100


def _safe_host_path(raw: str) -> Path:
    if not raw or not str(raw).strip():
        raise ValueError("host path must not be empty")
    p = Path(os.path.expandvars(os.path.expanduser(str(raw)))).resolve()
    lowered = {part.lower() for part in p.parts}
    blocked = lowered & _SENSITIVE_PARTS
    if blocked:
        raise PermissionError(
            "Sensitive credential/key directories are not exposed through host-file tools: "
            + ", ".join(sorted(blocked))
        )
    return p


@contextmanager
def _parent_descriptor(path: Path, create: bool = False):
    """Pin each POSIX ancestor without following a replacement symlink."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for component in path.parts[1:-1]:
            if create:
                try: os.mkdir(component, mode=0o700, dir_fd=fd)
                except FileExistsError: pass
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


_DESCRIPTOR_PATHS = os.name == "posix" and hasattr(os, "O_NOFOLLOW")


def _directory_entries(directory: Path):
    """Enumerate through the held directory, without inspecting link targets."""
    guard_path = directory / ".aiba-directory-handle"
    guard = _parent_descriptor(guard_path) if _DESCRIPTOR_PATHS else pinned_parent(guard_path)
    with guard as fd:
        with os.scandir(fd if _DESCRIPTOR_PATHS else directory) as entries:
            rows = []
            for entry in entries:
                if entry.name.lower() in _SENSITIVE_PARTS:
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    continue
                if stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode):
                    rows.append((entry.name, stat.S_ISDIR(info.st_mode)))
    return sorted(rows, key=lambda row: row[0].lower())


class HostFiles:
    """Host file operations. Registry policy supplies exact user approval."""

    def __init__(self, *, roots=None, protected_roots=()):
        self.roots=None if roots is None else tuple(Path(p).resolve() for p in roots)
        self.protected_roots=tuple(Path(p).resolve() for p in protected_roots)

    def _path(self, raw):
        path=_safe_host_path(raw)
        if self.roots is not None and not any(path.is_relative_to(root) for root in self.roots):
            raise PermissionError("Host path outside provisioned roots")
        if any(path.is_relative_to(root) or root.is_relative_to(path) for root in self.protected_roots):
            raise PermissionError("Host path overlaps protected control data")
        return path

    def list(self, path: str, limit: int = 100) -> ToolResult:
        p = self._path(path)
        if not p.exists():
            return ToolResult(False, error=f"Host path does not exist: {p}")
        if not p.is_dir():
            return ToolResult(False, error=f"Host path is not a directory: {p}")
        cap = min(max(int(limit), 1), _MAX_RESULTS)
        rows: list[dict[str, Any]] = []
        try:
            for name,is_dir in _directory_entries(p)[:cap]:
                rows.append({"name": name, "path": str(p/name), "type": "dir" if is_dir else "file"})
        except OSError as exc:
            return ToolResult(False, error=f"Host directory unavailable: {type(exc).__name__}")
        return ToolResult(True, {"path": str(p), "entries": rows, "truncated": len(rows) >= cap})

    def read(self, path: str, max_chars: int = 50_000) -> ToolResult:
        p = self._path(path)
        if not p.exists() or not p.is_file():
            return ToolResult(False, error=f"Host file does not exist or is not a file: {p}")
        cap = min(max(int(max_chars), 1), _MAX_READ)
        try:
            if _DESCRIPTOR_PATHS:
                with _parent_descriptor(p) as parent:
                    fd = os.open(p.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
                    with os.fdopen(fd, "r", encoding="utf-8", errors="replace") as stream:
                        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) or os.fstat(stream.fileno()).st_nlink!=1:
                            raise PermissionError("Only regular files can be read")
                        data = stream.read(cap + 1)
            else:
                with pinned_parent(p):
                    fd=open_read(p) if os.name=="nt" else os.open(p,os.O_RDONLY)
                    with os.fdopen(fd,"r",encoding="utf-8",errors="replace") as stream:
                        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) or os.fstat(stream.fileno()).st_nlink!=1: raise PermissionError("Regular singly linked file required")
                        data=stream.read(cap+1)
        except OSError as exc:
            return ToolResult(False, error=f"Host file access denied by OS: {type(exc).__name__}")
        return ToolResult(True, {"path": str(p), "text": data[:cap], "chars": len(data[:cap]), "truncated": len(data) > cap})

    def search(self, root: str, name: str, limit: int = 50, max_depth: int = 6) -> ToolResult:
        base = self._path(root)
        if not base.exists() or not base.is_dir():
            return ToolResult(False, error=f"Host root does not exist or is not a directory: {base}")
        needle = (name or "").strip().lower()
        if not needle:
            return ToolResult(False, error="name must not be empty")
        cap = min(max(int(limit), 1), _MAX_RESULTS)
        depth_cap = min(max(int(max_depth), 1), 12)
        found: list[dict[str, str]] = []
        pending = [(base, 0)]
        while pending:
            current,depth = pending.pop()
            try:
                entries = _directory_entries(current)
            except OSError as exc:
                if current == base:
                    return ToolResult(False, error=f"Host directory unavailable: {type(exc).__name__}")
                continue
            children = []
            for item,is_dir in entries:
                child = current/item
                if is_dir:
                    if depth >= depth_cap:
                        continue
                    children.append((child,depth+1))
                if needle in item.lower():
                    found.append({"name": item, "path": str(child), "type": "dir" if is_dir else "file"})
                    if len(found) >= cap:
                        return ToolResult(True, {"root": str(base), "query": name, "matches": found, "truncated": True})
            pending.extend(reversed(children))
        return ToolResult(True, {"root": str(base), "query": name, "matches": found, "truncated": False})

    def write(self, path: str, content: str) -> ToolResult:
        p = self._path(path)
        try:
            if _DESCRIPTOR_PATHS:
                with _parent_descriptor(p, create=True) as parent:
                    temporary = ".aiba-write-" + uuid.uuid4().hex
                    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
                    try:
                        with os.fdopen(fd, "wb") as stream:
                            stream.write(content.encode("utf-8")); stream.flush(); os.fsync(stream.fileno())
                        os.replace(temporary, p.name, src_dir_fd=parent, dst_dir_fd=parent)
                    finally:
                        try: os.unlink(temporary, dir_fd=parent)
                        except FileNotFoundError: pass
            else:
                with pinned_parent(p,create=True):
                    p.parent.mkdir(parents=True, exist_ok=True)
                    fd, temporary = tempfile.mkstemp(prefix=".aiba-write-", dir=p.parent)
                    try:
                        with os.fdopen(fd, "wb") as stream:
                            stream.write(content.encode("utf-8")); stream.flush(); os.fsync(stream.fileno())
                        os.replace(temporary, p)
                    finally:
                        Path(temporary).unlink(missing_ok=True)
        except OSError as exc:
            return ToolResult(False, error=f"Host file write denied by OS: {type(exc).__name__}")
        return ToolResult(True, {"path": str(p), "bytes": len(content.encode("utf-8"))})

    def verify_write(self, arguments, result) -> bool:
        p = self._path(arguments['path'])
        expected = arguments['content'].encode('utf-8')
        def matches(fd):
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    return False
                return stream.read(len(expected) + 1) == expected
        if _DESCRIPTOR_PATHS:
            with _parent_descriptor(p) as parent:
                return matches(os.open(p.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent))
        with pinned_parent(p):
            return matches(open_read(p) if os.name=='nt' else os.open(p,os.O_RDONLY))

    def verify_delete(self, arguments, result) -> bool:
        raw = Path(os.path.expandvars(os.path.expanduser(arguments['path'])))
        if raw.is_symlink():return False
        p = self._path(arguments['path'])
        try:
            if _DESCRIPTOR_PATHS:
                with _parent_descriptor(p) as parent:
                    os.stat(p.name, dir_fd=parent, follow_symlinks=False)
            else:
                with pinned_parent(p):p.lstat()
        except FileNotFoundError:
            return True
        return False

    def delete(self, path: str) -> ToolResult:
        p = self._path(path)
        try:
            if _DESCRIPTOR_PATHS:
                with _parent_descriptor(p) as parent:
                    if not stat.S_ISREG(os.stat(p.name, dir_fd=parent, follow_symlinks=False).st_mode):
                        raise PermissionError("Only regular files can be deleted")
                    os.unlink(p.name, dir_fd=parent)
            else:
                with pinned_parent(p):
                    if not p.is_file() or p.is_symlink(): return ToolResult(False,error="Host file does not exist or is not a file")
                    p.unlink()
        except OSError as exc:
            return ToolResult(False, error=f"Host file delete denied by OS: {type(exc).__name__}")
        return ToolResult(True, {"deleted": str(p)})
