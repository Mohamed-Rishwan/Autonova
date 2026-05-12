"""
SQLite persistence layer for AUTONOVA job store.

Uses stdlib sqlite3 (no extra dependencies). Jobs are stored as JSON blobs
so the full Pydantic model is preserved exactly without a complex schema.

Table schema:
  jobs(id TEXT PK, status TEXT, data TEXT, created_at TEXT, updated_at TEXT)

Thread safety: a module-level Lock serialises all write operations.
Connection retry: WAL mode can throw 'database is locked' under heavy write
contention — the connection uses timeout=10 and the write lock prevents
concurrent writes from racing.
"""

import sqlite3
import threading
from pathlib import Path

# Database file lives next to the backend/ package root
_DB_PATH = Path(__file__).parent.parent / "autonova.db"
_WRITE_LOCK = threading.Lock()

# Max retries for transient SQLite lock errors
_MAX_RETRIES = 3
_RETRY_DELAY = 0.5  # seconds


def _connect() -> sqlite3.Connection:
    """Open a connection with Row factory and WAL journal mode."""
    conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # allows concurrent reads during writes
    conn.execute("PRAGMA synchronous=NORMAL") # safe & faster than FULL
    return conn


def _execute_with_retry(fn, *args, **kwargs):
    """Execute a database function with retry on transient OperationalError."""
    import time
    last_exc = None
    for attempt in range(_MAX_RETRIES):
        try:
            return fn(*args, **kwargs)
        except sqlite3.OperationalError as exc:
            last_exc = exc
            if "locked" in str(exc).lower() and attempt < _MAX_RETRIES - 1:
                time.sleep(_RETRY_DELAY * (attempt + 1))
                continue
            raise
    raise last_exc


def init_db() -> None:
    """Create the jobs table if it does not already exist."""
    with _WRITE_LOCK:
        conn = _connect()
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id         TEXT PRIMARY KEY,
                    status     TEXT NOT NULL,
                    data       TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.commit()
        finally:
            conn.close()


def save_job(
    job_id: str,
    status: str,
    data: str,
    created_at: str,
    updated_at: str,
) -> None:
    """Upsert a job record (INSERT OR REPLACE).

    Thread-safe: acquires _WRITE_LOCK for the entire operation.
    Retries on transient 'database is locked' errors.
    """
    def _do_save():
        with _WRITE_LOCK:
            conn = _connect()
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO jobs (id, status, data, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (job_id, status, data, created_at, updated_at),
                )
                conn.commit()
            finally:
                conn.close()

    _execute_with_retry(_do_save)


def load_job(job_id: str):
    """Return the JSON data string for a job, or None if not found."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT data FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        return row["data"] if row else None
    finally:
        conn.close()


def load_all_jobs():
    """Return list of JSON data strings for all jobs, newest first."""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT data FROM jobs ORDER BY created_at DESC"
        ).fetchall()
        return [row["data"] for row in rows]
    finally:
        conn.close()


def delete_job(job_id: str) -> None:
    """Remove a job record from the database."""
    def _do_delete():
        with _WRITE_LOCK:
            conn = _connect()
            try:
                conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
                conn.commit()
            finally:
                conn.close()

    _execute_with_retry(_do_delete)


def db_path() -> Path:
    """Return the resolved path to the SQLite database file."""
    return _DB_PATH
