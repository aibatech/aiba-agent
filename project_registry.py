"""Allowlisted ``projectId`` root registry and path-boundary validator for AIBA Agent.

Binds worker launches to registered ``projectId`` entries mapped to canonical,
resolved root directories (``Path.resolve(strict=True)``) and rejects raw
caller-supplied ``cwd`` paths upfront.

Pure Python standard library; model-agnostic; zero dependency on AIBA Nexus.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Mapping

PROJECT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
REGISTRY_FILENAME = "projects.json"
REGISTRY_SCHEMA_VERSION = 1


class ProjectRegistryError(ValueError):
    """Base error for project registry validation and lookup failures."""


class RawCwdRejectedError(ProjectRegistryError):
    """Raised when a caller supplies a raw ``cwd`` instead of a registered ``projectId``."""


class ProjectNotFoundError(ProjectRegistryError):
    """Raised when a requested ``projectId`` is missing or empty."""


class PathBoundaryError(ProjectRegistryError):
    """Raised when a path escapes its registered project root boundary."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_project_id(project_id: str) -> str:
    if not isinstance(project_id, str):
        raise ProjectRegistryError("projectId must be a string.")
    cleaned = project_id.strip()
    if not PROJECT_ID_PATTERN.match(cleaned):
        raise ProjectRegistryError(
            f"Invalid projectId {project_id!r}. Use 1-64 chars matching [A-Za-z0-9._-], "
            "starting with an alphanumeric character."
        )
    return cleaned


def reject_raw_cwd(kwargs: Mapping[str, Any], *, cwd_key: str = "cwd") -> None:
    """Reject calls containing a raw ``cwd`` parameter upfront.

    Intended as a lightweight guard on worker launch entry points.
    """
    if cwd_key in kwargs and kwargs[cwd_key] is not None:
        raise RawCwdRejectedError(
            f"Raw '{cwd_key}' is not permitted for worker launches. "
            "Register the directory with ProjectRegistry.register(...) and pass 'projectId' instead."
        )


def default_registry_path(data_dir: str | Path | None = None) -> Path:
    """Resolve the default registry JSON path inside ``AIBA_DATA_DIR``."""
    if data_dir is not None:
        base = Path(data_dir)
    else:
        env_dir = os.environ.get("AIBA_DATA_DIR", "").strip()
        base = Path(env_dir) if env_dir else Path.home() / ".aiba"
    return base / REGISTRY_FILENAME


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Atomically write JSON payload to ``path`` using temp-file + fsync + replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


@dataclass(frozen=True)
class ProjectEntry:
    """Single allowlisted project root record (no secrets stored)."""

    project_id: str
    root_path: str
    label: str = ""
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "projectId": self.project_id,
            "rootPath": self.root_path,
            "label": self.label,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> ProjectEntry:
        project_id = _validate_project_id(str(raw.get("projectId", "")))
        root_path = str(raw.get("rootPath", "")).strip()
        if not root_path:
            raise ProjectRegistryError(f"Project {project_id!r} is missing rootPath.")
        return cls(
            project_id=project_id,
            root_path=root_path,
            label=str(raw.get("label", "")),
            created_at=str(raw.get("createdAt", "")),
            updated_at=str(raw.get("updatedAt", "")),
        )


class ProjectRegistry:
    """Persistent JSON registry mapping ``projectId`` to canonical allowlisted roots."""

    def __init__(self, registry_path: str | Path | None = None) -> None:
        self.registry_path: Path = (
            Path(registry_path) if registry_path is not None else default_registry_path()
        )
        self._entries: dict[str, ProjectEntry] = {}
        self.reload()

    def reload(self) -> None:
        """Load registry entries from disk if the registry file exists."""
        if not self.registry_path.exists():
            self._entries = {}
            return
        raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
        if not isinstance(raw, Mapping):
            raise ProjectRegistryError(
                f"Registry file {self.registry_path} must contain a JSON object."
            )
        projects_raw = raw.get("projects", {})
        if not isinstance(projects_raw, Mapping):
            raise ProjectRegistryError(
                f"Registry file {self.registry_path} has invalid 'projects' section."
            )
        entries: dict[str, ProjectEntry] = {}
        for key, value in projects_raw.items():
            if not isinstance(value, Mapping):
                raise ProjectRegistryError(
                    f"Registry entry {key!r} must be a JSON object."
                )
            merged = dict(value)
            merged.setdefault("projectId", key)
            entry = ProjectEntry.from_dict(merged)
            entries[entry.project_id] = entry
        self._entries = entries

    def _persist(self) -> None:
        payload: dict[str, Any] = {
            "schemaVersion": REGISTRY_SCHEMA_VERSION,
            "updatedAt": _utc_now_iso(),
            "projects": {
                pid: self._entries[pid].to_dict() for pid in sorted(self._entries)
            },
        }
        _atomic_write_json(self.registry_path, payload)

    def register(
        self,
        project_id: str,
        root_path: str | Path,
        *,
        label: str = "",
        overwrite: bool = False,
    ) -> ProjectEntry:
        """Register ``project_id`` pointing to a canonical, existing directory."""
        pid = _validate_project_id(project_id)
        if pid in self._entries and not overwrite:
            raise ProjectRegistryError(
                f"projectId {pid!r} is already registered. Pass overwrite=True to update it."
            )
        try:
            resolved = Path(root_path).expanduser().resolve(strict=True)
        except FileNotFoundError as exc:
            raise ProjectRegistryError(
                f"Root path for projectId {pid!r} does not exist: {root_path}"
            ) from exc
        if not resolved.is_dir():
            raise ProjectRegistryError(
                f"Root path for projectId {pid!r} must be a directory: {resolved}"
            )
        now = _utc_now_iso()
        existing = self._entries.get(pid)
        entry = ProjectEntry(
            project_id=pid,
            root_path=str(resolved),
            label=label.strip(),
            created_at=existing.created_at if existing and existing.created_at else now,
            updated_at=now,
        )
        self._entries[pid] = entry
        self._persist()
        return entry

    def get(self, project_id: str) -> ProjectEntry:
        """Return the registered ``ProjectEntry`` for ``project_id``."""
        pid = _validate_project_id(project_id)
        entry = self._entries.get(pid)
        if entry is None:
            raise ProjectNotFoundError(
                f"Unknown projectId {pid!r}. Register it before launching a worker."
            )
        return entry

    def list_projects(self) -> list[ProjectEntry]:
        """Return all registered projects sorted by ``project_id``."""
        return [self._entries[pid] for pid in sorted(self._entries)]

    def unregister(self, project_id: str) -> bool:
        """Remove ``project_id`` from the registry. Returns True if it existed."""
        pid = _validate_project_id(project_id)
        if pid not in self._entries:
            return False
        del self._entries[pid]
        self._persist()
        return True

    def resolve_worker_root(
        self,
        *,
        project_id: str | None = None,
        cwd: str | Path | None = None,
    ) -> Path:
        """Resolve an allowlisted worker root from ``project_id``, rejecting raw ``cwd``.

        Callers must pass a registered ``project_id``. Any non-``None`` ``cwd``
        is rejected immediately with :class:`RawCwdRejectedError`.
        """
        if cwd is not None:
            raise RawCwdRejectedError(
                "Raw 'cwd' is not permitted for worker launches. "
                "Register the directory with ProjectRegistry.register(...) and pass 'projectId' instead."
            )
        if project_id is None or not str(project_id).strip():
            raise ProjectNotFoundError(
                "A registered 'projectId' is required for worker launches."
            )
        entry = self.get(project_id)
        try:
            resolved = Path(entry.root_path).resolve(strict=True)
        except FileNotFoundError as exc:
            raise ProjectRegistryError(
                f"Registered root path for projectId {entry.project_id!r} no longer exists: "
                f"{entry.root_path}"
            ) from exc
        if not resolved.is_dir():
            raise ProjectRegistryError(
                f"Registered root path for projectId {entry.project_id!r} is not a directory: "
                f"{resolved}"
            )
        return resolved

    def resolve_relative_path(
        self,
        project_id: str,
        relative_path: str | Path = ".",
        *,
        must_exist: bool = False,
    ) -> Path:
        """Safely resolve ``relative_path`` under ``project_id``'s root directory.

        Rejects null bytes, absolute paths, ``..`` traversal, and symlinks that
        escape the canonical project root.
        """
        root = self.resolve_worker_root(project_id=project_id)
        rel_str = str(relative_path)
        if "\x00" in rel_str:
            raise PathBoundaryError("Null byte in path is not permitted.")
        rel = Path(rel_str)
        if rel.is_absolute():
            raise PathBoundaryError(
                f"Absolute paths are not permitted under projectId {project_id!r}: {rel_str}"
            )
        try:
            candidate = (root / rel).resolve(strict=must_exist)
        except FileNotFoundError as exc:
            raise PathBoundaryError(
                f"Path does not exist under projectId {project_id!r}: {rel_str}"
            ) from exc
        if not candidate.is_relative_to(root):
            raise PathBoundaryError(
                f"Path escapes registered root for projectId {project_id!r}: {rel_str}"
            )
        return candidate
