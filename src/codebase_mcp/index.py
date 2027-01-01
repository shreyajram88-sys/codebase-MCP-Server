"""A SQLite index of one git repository that always matches the files on disk.

refresh() hashes every file instead of trusting modification times. Scanning and
writing happen under one write lock, so a slow refresh can't undo a newer one.

Only files that really are inside the repository are read, and secrets are removed before
anything is stored.
"""

import hashlib
import os
import sqlite3
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from importlib.metadata import version
from pathlib import Path

from codebase_mcp import chunker, redaction, text

OPEN_RETRY_SECONDS = 2

_TABLES = ("chunks_fts", "chunks", "symbols", "files", "meta")
_SCHEMA = (
    "CREATE TABLE meta (fingerprint TEXT NOT NULL)",
    "CREATE TABLE files (id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, sha256 TEXT NOT NULL)",
    """CREATE TABLE chunks (
        id INTEGER PRIMARY KEY,
        file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
        symbol TEXT NOT NULL,
        start_line INTEGER NOT NULL,
        end_line INTEGER NOT NULL,
        body TEXT NOT NULL
    )""",
    """CREATE TABLE symbols (
        id INTEGER PRIMARY KEY,
        file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        qualified TEXT NOT NULL,
        kind TEXT NOT NULL,
        start_line INTEGER NOT NULL,
        end_line INTEGER NOT NULL,
        signature TEXT NOT NULL,
        docstring TEXT NOT NULL
    )""",
    "CREATE INDEX chunks_by_file ON chunks(file_id)",
    "CREATE INDEX symbols_by_file ON symbols(file_id)",
    "CREATE INDEX symbols_by_name ON symbols(name)",
    "CREATE INDEX symbols_by_qualified ON symbols(qualified)",
    "CREATE VIRTUAL TABLE chunks_fts USING fts5(body, tokenize='porter unicode61')",
)


class IndexingError(Exception):
    """The repository can't be indexed. The message is safe to show."""


@dataclass(frozen=True)
class Report:
    files: int
    added: int
    changed: int
    removed: int
    unreadable: tuple[str, ...]  # locked or forbidden files, which are left out
    blocked: tuple[str, ...]  # secret files, links that leave the repository, and binary files
    elapsed_ms: float


@cache
def _fingerprint() -> str:
    """Changes whenever the code that builds the index does, which forces a rebuild."""
    digest = hashlib.sha256(
        version("tree-sitter-python").encode() + version("tree-sitter").encode()
    )
    for module in (chunker.__file__, redaction.__file__, text.__file__, __file__):
        digest.update(Path(module).read_bytes())
    return digest.hexdigest()


def default_database(root: Path) -> Path:
    """Outside the repository, so that indexing never changes it."""
    root = root.resolve()
    key = hashlib.sha256(os.path.normcase(root).encode()).hexdigest()[:12]
    return Path.home() / ".codebase-mcp" / f"{root.name}-{key}.db"


class Index:
    def __init__(self, root: Path, database: Path | None = None) -> None:
        self.root = root.resolve()
        self.database = database or default_database(self.root)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per call: the SDK runs tools in different threads."""
        db = _open(self.database)
        try:
            yield db
        finally:
            db.close()

    def refresh(self) -> Report:
        """Make the index match the files on disk. All of it is applied, or none."""
        started = time.perf_counter()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                self._prepare(db)
                counts = self._update(db)
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        return Report(*counts, elapsed_ms=(time.perf_counter() - started) * 1000)

    def _prepare(self, db: sqlite3.Connection) -> None:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'meta'").fetchone()
        current = [(_fingerprint(),)]
        if exists and db.execute("SELECT fingerprint FROM meta").fetchall() == current:
            return
        db.execute("PRAGMA secure_delete = ON")  # an older version may have stored secrets
        for table in _TABLES:
            db.execute(f"DROP TABLE IF EXISTS {table}")
        create_tables(db)
        db.execute("INSERT INTO meta VALUES (?)", (_fingerprint(),))

    def _update(self, db: sqlite3.Connection) -> tuple:
        known = {p: (i, h) for i, p, h in db.execute("SELECT id, path, sha256 FROM files")}
        seen: set[str] = set()
        unreadable, blocked = [], []
        root = os.path.realpath(self.root)
        folder_of = cache(os.path.realpath)  # each folder is resolved once per refresh
        added = changed = 0
        for path in self._list_files():
            try:
                full = os.path.join(self.root, path)
                folder, name = os.path.split(full)
                # Where links and junctions lead.
                linked = os.path.islink(full)
                real = os.path.realpath(full) if linked else os.path.join(folder_of(folder), name)
                if not _allowed(root, path, real):
                    blocked.append(path)
                    continue
                source = Path(real).read_bytes()
            except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
                continue
            except OSError:
                unreadable.append(path)
                continue
            if b"\0" in source:  # not Python, and UTF-16 would hide secrets from redaction
                blocked.append(path)
                continue
            seen.add(path)
            digest = hashlib.sha256(source).hexdigest()
            old = known.get(path)
            if old and old[1] == digest:
                continue
            if old:
                _delete(db, old[0])
                changed += 1
            else:
                added += 1
            add_file(db, path, digest, source)
        gone = [file_id for path, (file_id, _) in known.items() if path not in seen]
        for file_id in gone:
            _delete(db, file_id)
        return len(seen), added, changed, len(gone), tuple(unreadable), tuple(blocked)

    def _list_files(self) -> list[str]:
        """Python files that are tracked, or untracked and not ignored."""
        command = ["git", "-c", "core.fsmonitor=false", "-C", str(self.root), "ls-files", "-z"]
        command += ["--cached", "--others", "--exclude-standard", "--", "*.py"]
        try:
            result = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,  # stdin and stdout carry the MCP protocol
                capture_output=True,
                timeout=30,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise IndexingError(f"Could not run git: {error}") from error
        if result.returncode:
            message = result.stderr.decode("utf-8", "replace").strip()
            raise IndexingError(f"git could not list files in {self.root}: {message}")
        return sorted(set(result.stdout.decode("utf-8", "replace").split("\0")) - {""})


def _allowed(root: str, path: str, real: str) -> bool:
    """Whether a listed file is inside the repository and isn't a secret file."""
    try:
        inside = os.path.relpath(real, root)
    except ValueError:  # another drive
        return False
    return not (
        inside.split(os.sep)[0] in ("..", ".git")
        or redaction.is_secret_path(path)
        or redaction.is_secret_path(inside)
    )


def _open(database: Path) -> sqlite3.Connection:
    """Open the database, retrying briefly through two temporary errors.

    SQLITE_BUSY: switching a new database to WAL ignores the timeout, so two processes
    opening it for the first time can collide.

    SQLITE_IOERR: on Windows a venv's python.exe is a launcher. Killing it leaves the real process
    alive for some milliseconds, and opening the database then fails with an I/O error.
    """
    database.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + OPEN_RETRY_SECONDS
    while True:
        db = sqlite3.connect(database, timeout=30, isolation_level=None)
        try:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("PRAGMA foreign_keys = ON")
            return db
        except sqlite3.OperationalError as error:
            db.close()
            temporary = (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_IOERR)
            if error.sqlite_errorcode & 0xFF not in temporary or time.monotonic() > deadline:
                raise
            time.sleep(0.01)


def create_tables(db: sqlite3.Connection) -> None:
    for statement in _SCHEMA:
        db.execute(statement)


def _delete(db: sqlite3.Connection, file_id: int) -> None:
    db.execute(
        "DELETE FROM chunks_fts WHERE rowid IN (SELECT id FROM chunks WHERE file_id = ?)",
        (file_id,),
    )
    db.execute("DELETE FROM files WHERE id = ?", (file_id,))  # cascades to chunks and symbols


def add_file(db: sqlite3.Connection, path: str, digest: str, source: bytes) -> None:
    parsed = chunker.parse(redaction.redact(source))
    file_id = db.execute("INSERT INTO files (path, sha256) VALUES (?, ?)", (path, digest)).lastrowid
    for chunk in parsed.chunks:
        body = "\n".join(parsed.lines[chunk.start - 1 : chunk.end])
        chunk_id = db.execute(
            "INSERT INTO chunks (file_id, symbol, start_line, end_line, body) "
            "VALUES (?, ?, ?, ?, ?)",
            (file_id, chunk.symbol, chunk.start, chunk.end, body),
        ).lastrowid
        db.execute(
            "INSERT INTO chunks_fts (rowid, body) VALUES (?, ?)",
            (chunk_id, text.split_identifiers(f"{path}\n{body}")),
        )
    db.executemany(
        "INSERT INTO symbols (file_id, name, qualified, kind, start_line, end_line, signature, "
        "docstring) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            (file_id, s.name, s.qualified, s.kind, s.start, s.end, s.signature, s.docstring)
            for s in parsed.symbols
        ),
    )
