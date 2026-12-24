from __future__ import annotations

import sqlite3
from contextlib import contextmanager


@contextmanager
def connect(*args, **kwargs):
    """SQLite transaction context with safe concurrency/integrity defaults that always closes its handle."""
    kwargs.setdefault("timeout", 30.0)
    database = sqlite3.connect(*args, **kwargs)
    try:
        database.execute("PRAGMA busy_timeout = 30000")
        database.execute("PRAGMA foreign_keys = ON")
        try:
            database.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            # Read-only or special connections may reject journal_mode changes.
            pass
        with database:
            yield database
    finally:
        database.close()
