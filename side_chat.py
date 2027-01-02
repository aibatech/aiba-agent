"""Lazy copy-on-first-send side-chat module for AIBA Agent (``/btw`` and ``/side``).

Opening a side-question thread holds only a lightweight reference to the parent
conversation ID: zero parent history is cloned and zero SQLite/disk rows are
written for unsent drafts. When the first message is actually sent, a read-only,
secret-redacted snapshot of the parent history is cloned once without mutating
the parent/main thread.

Pure Python standard library; model-agnostic; zero dependency on AIBA Nexus.
"""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from types import MappingProxyType
from typing import Any, Callable, Mapping, Sequence
import uuid

SUPPORTED_COMMANDS = frozenset({"/btw", "/side"})
REDACTED = "[REDACTED]"

_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.MULTILINE,
)
_BEARER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*")
_URL_CREDENTIALS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://)([^/\s:@]+):([^/\s@]+)@")
_KNOWN_TOKEN_RE = re.compile(
    r"\b(?:"
    r"sk-[A-Za-z0-9_\-]{16,}"
    r"|AIza[0-9A-Za-z_\-]{20,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|xox[baprs]-[A-Za-z0-9\-]{10,}"
    r"|AKIA[0-9A-Z]{16}"
    r")\b"
)
_KV_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|passwd|access[_-]?key|client[_-]?secret)"
    r"(\s*[:=]\s*)(['\"]?)([^\s'\",;]{4,})(\3)"
)

ParentHistoryLoader = Callable[[str], Sequence[Mapping[str, Any]]]


class SideChatError(ValueError):
    """Base error for side-chat operations."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def redact_secrets(text: str) -> str:
    """Redact common credentials, tokens, API keys, and private keys from text."""
    if not text:
        return text
    cleaned = _PRIVATE_KEY_RE.sub(REDACTED, text)
    cleaned = _URL_CREDENTIALS_RE.sub(r"\1" + REDACTED + "@", cleaned)
    cleaned = _BEARER_RE.sub(r"\1" + REDACTED, cleaned)
    cleaned = _KNOWN_TOKEN_RE.sub(REDACTED, cleaned)
    cleaned = _KV_SECRET_RE.sub(r"\1\2\3" + REDACTED + r"\5", cleaned)
    return cleaned


def _freeze_and_redact(value: Any) -> Any:
    """Recursively copy, secret-redact strings, and freeze containers."""
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze_and_redact(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_and_redact(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    """Convert frozen MappingProxyType/tuple trees back to JSON-serializable objects."""
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def redact_message(message: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return an immutable, secret-redacted copy of ``message``."""
    return _freeze_and_redact(message)


def parse_side_command(text: str) -> tuple[str, str] | None:
    """Parse a leading ``/btw`` or ``/side`` command into ``(command, remainder)``.

    Returns ``None`` if ``text`` does not start with a supported side-chat command.
    """
    stripped = text.strip()
    if not stripped:
        return None
    parts = stripped.split(maxsplit=1)
    cmd = parts[0].lower()
    if cmd not in SUPPORTED_COMMANDS:
        return None
    remainder = parts[1].strip() if len(parts) > 1 else ""
    return (cmd, remainder)


class SideChatStore:
    """Optional lazy SQLite store for materialized side-chat threads.

    Tables are created and rows are written only when ``save_thread`` is called
    (i.e. on first send), so unsent drafts never create DB files or rows.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _ensure_schema(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS side_threads (
                side_id TEXT PRIMARY KEY,
                parent_conversation_id TEXT NOT NULL,
                command TEXT NOT NULL,
                created_at TEXT NOT NULL,
                materialized_at TEXT NOT NULL,
                snapshot_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS side_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                side_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (side_id) REFERENCES side_threads(side_id) ON DELETE CASCADE
            )
            """
        )

    def save_materialized_thread(
        self,
        *,
        side_id: str,
        parent_conversation_id: str,
        command: str,
        created_at: str,
        materialized_at: str,
        snapshot: Sequence[Mapping[str, Any]],
    ) -> None:
        snapshot_json = json.dumps(_thaw(tuple(snapshot)), sort_keys=True)
        with closing(self._connect()) as conn, conn:
            self._ensure_schema(conn)
            conn.execute(
                """
                INSERT OR REPLACE INTO side_threads
                    (side_id, parent_conversation_id, command, created_at, materialized_at, snapshot_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (side_id, parent_conversation_id, command, created_at, materialized_at, snapshot_json),
            )
            conn.commit()

    def append_message(
        self,
        *,
        side_id: str,
        seq: int,
        message: Mapping[str, Any],
    ) -> None:
        role = str(message.get("role", "user"))
        content = str(message.get("content", ""))
        metadata = {
            k: v for k, v in _thaw(message).items() if k not in {"role", "content", "created_at"}
        }
        created_at = str(message.get("created_at", _utc_now_iso()))
        with closing(self._connect()) as conn, conn:
            self._ensure_schema(conn)
            conn.execute(
                """
                INSERT INTO side_messages
                    (side_id, seq, role, content, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (side_id, seq, role, content, json.dumps(metadata, sort_keys=True), created_at),
            )
            conn.commit()

    def delete_thread(self, side_id: str) -> None:
        if not self.db_path.exists():
            return
        with closing(self._connect()) as conn, conn:
            self._ensure_schema(conn)
            conn.execute("DELETE FROM side_threads WHERE side_id = ?", (side_id,))
            conn.commit()

    def count_threads(self) -> int:
        """Return number of persisted side threads (0 if DB file does not exist yet)."""
        if not self.db_path.exists():
            return 0
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='side_threads'"
            ).fetchone()
            if row is None:
                return 0
            return int(conn.execute("SELECT COUNT(*) FROM side_threads").fetchone()[0])

    def count_messages(self, side_id: str | None = None) -> int:
        """Return number of persisted side messages (0 if DB file does not exist yet)."""
        if not self.db_path.exists():
            return 0
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='side_messages'"
            ).fetchone()
            if row is None:
                return 0
            if side_id is None:
                return int(conn.execute("SELECT COUNT(*) FROM side_messages").fetchone()[0])
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM side_messages WHERE side_id = ?", (side_id,)
                ).fetchone()[0]
            )

    def get_snapshot(self, side_id: str) -> list[dict[str, Any]] | None:
        """Load the stored redacted snapshot for ``side_id``, or ``None`` if absent."""
        if not self.db_path.exists():
            return None
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='side_threads'"
            ).fetchone()
            if row is None:
                return None
            rec = conn.execute(
                "SELECT snapshot_json FROM side_threads WHERE side_id = ?", (side_id,)
            ).fetchone()
            if rec is None:
                return None
            return json.loads(rec["snapshot_json"])


class SideChatThread:
    """Ephemeral side-question thread with copy-on-first-send parent history cloning."""

    def __init__(
        self,
        *,
        side_id: str,
        parent_conversation_id: str,
        command: str,
        history_loader: ParentHistoryLoader,
        store: SideChatStore | None = None,
    ) -> None:
        self.side_id = side_id
        self.parent_conversation_id = parent_conversation_id
        self.command = command
        self.created_at = _utc_now_iso()
        self.materialized_at: str | None = None
        self._history_loader = history_loader
        self._store = store
        self._snapshot: tuple[Mapping[str, Any], ...] = ()
        self._messages: list[Mapping[str, Any]] = []
        self._materialized = False
        self._closed = False
        self.persisted = False

    @property
    def is_materialized(self) -> bool:
        """True once the first message has triggered parent history cloning."""
        return self._materialized

    @property
    def is_closed(self) -> bool:
        return self._closed

    @property
    def snapshot(self) -> tuple[Mapping[str, Any], ...]:
        """Read-only tuple of redacted parent messages (empty before first send)."""
        return self._snapshot

    @property
    def messages(self) -> tuple[Mapping[str, Any], ...]:
        """Read-only tuple of messages sent within this side thread."""
        return tuple(self._messages)

    def _materialize_once(self) -> None:
        if self._materialized:
            return
        parent_history = self._history_loader(self.parent_conversation_id)
        self._snapshot = tuple(redact_message(msg) for msg in parent_history)
        self.materialized_at = _utc_now_iso()
        self._materialized = True
        if self._store is not None:
            self._store.save_materialized_thread(
                side_id=self.side_id,
                parent_conversation_id=self.parent_conversation_id,
                command=self.command,
                created_at=self.created_at,
                materialized_at=self.materialized_at,
                snapshot=self._snapshot,
            )
            self.persisted = True

    def send(
        self,
        role: str,
        content: str,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """Send a message to this side thread, cloning parent history on first send."""
        if self._closed:
            raise SideChatError(f"Side thread {self.side_id!r} is closed.")
        self._materialize_once()
        raw_msg: dict[str, Any] = {
            "role": role,
            "content": content,
            "created_at": _utc_now_iso(),
        }
        if metadata:
            raw_msg.update(metadata)
        msg = redact_message(raw_msg)
        seq = len(self._messages)
        self._messages.append(msg)
        if self._store is not None:
            self._store.append_message(side_id=self.side_id, seq=seq, message=msg)
        return msg

    def send_user(
        self,
        content: str,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """Convenience wrapper to send a ``user`` message into the side thread."""
        return self.send("user", content, metadata=metadata)

    def build_context(self) -> tuple[Mapping[str, Any], ...]:
        """Return read-only combined context (cloned snapshot + side-thread messages)."""
        return self._snapshot + tuple(self._messages)

    def close(self, *, purge: bool = True) -> None:
        """Close the side thread and optionally purge persisted rows."""
        self._closed = True
        if purge and self.persisted and self._store is not None:
            self._store.delete_thread(self.side_id)
            self.persisted = False


class SideChatManager:
    """Manages ephemeral ``/btw`` and ``/side`` threads anchored to parent conversations."""

    def __init__(
        self,
        history_loader: ParentHistoryLoader,
        *,
        store: SideChatStore | None = None,
    ) -> None:
        self._history_loader = history_loader
        self._store = store
        self._threads: dict[str, SideChatThread] = {}

    def open(
        self,
        parent_conversation_id: str,
        *,
        command: str = "/btw",
        side_id: str | None = None,
    ) -> SideChatThread:
        """Open a lightweight side thread with zero cloning and zero disk writes."""
        parent_id = parent_conversation_id.strip() if isinstance(parent_conversation_id, str) else ""
        if not parent_id:
            raise SideChatError("parent_conversation_id must be a non-empty string.")
        cmd = command.strip().lower()
        if cmd not in SUPPORTED_COMMANDS:
            raise SideChatError(
                f"Unsupported side-chat command {command!r}. Use one of: {sorted(SUPPORTED_COMMANDS)}"
            )
        tid = side_id or f"side_{uuid.uuid4().hex[:12]}"
        if tid in self._threads:
            raise SideChatError(f"Side thread {tid!r} already exists.")
        thread = SideChatThread(
            side_id=tid,
            parent_conversation_id=parent_id,
            command=cmd,
            history_loader=self._history_loader,
            store=self._store,
        )
        self._threads[tid] = thread
        return thread

    def get(self, side_id: str) -> SideChatThread | None:
        return self._threads.get(side_id)

    def discard(self, side_id: str, *, purge: bool = True) -> bool:
        """Drop a side thread cleanly (unsent drafts never hit disk)."""
        thread = self._threads.pop(side_id, None)
        if thread is None:
            return False
        thread.close(purge=purge)
        return True
