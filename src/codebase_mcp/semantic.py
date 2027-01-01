"""Search by meaning, with a local embedding model served by Ollama.

A vector is stored under a hash of the exact text it was made from, so changed code can never
be matched through an old vector. Ollama work runs in background threads: a search waits for it
only briefly, and raises Unavailable when it isn't ready.
"""

import hashlib
import http.client
import json
import sqlite3
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import Future

import numpy as np

from codebase_mcp.index import Index
from codebase_mcp.search import Hit
from codebase_mcp.text import is_test

MODEL = "qwen3-embedding:0.6b"
# The model card's query format. Documents get no prefix.
QUERY = "Instruct: Given a question about a codebase, retrieve the code that answers it\nQuery:"
# Not "localhost", which can cost seconds on Windows while IPv6 is tried first.
HOST, PORT = "127.0.0.1", 11434
BATCH = 32
CONTEXT = 4096  # tokens; a chunk is at most about 1,000 unless one line is longer
RRF_K = 60  # the constant from the original RRF paper, not tuned
# Plain RRF (weight 1) favours chunks found by both searches, which buries the ones that share
# no word with the question: the very ones embeddings are for.
EMBEDDING_WEIGHT = 2
PATIENCE_SECONDS = 1.0  # enough to embed an edited file, not to load the model

Vectors = np.ndarray  # one float32 row per text, each of length 1


class EmbeddingError(Exception):
    """Ollama can't make embeddings. The message is safe to show."""


class Unavailable(Exception):
    """No ranking by meaning for this search. The message says why."""


def embed(texts: Sequence[str]) -> Vectors:
    body = {
        "model": MODEL,
        "input": list(texts),
        "truncate": True,
        "keep_alive": "30m",
        "options": {"num_ctx": CONTEXT},
    }
    connection = http.client.HTTPConnection(HOST, PORT, timeout=300)
    try:
        connection.request("POST", "/api/embed", json.dumps(body))
        response = connection.getresponse()
        reply = json.loads(response.read())
        if response.status == 404:
            raise EmbeddingError(f"Ollama doesn't have the model. Run: ollama pull {MODEL}")
        if response.status != 200:
            raise EmbeddingError(f"Ollama failed with status {response.status}")
        vectors = np.array(reply["embeddings"], dtype=np.float32)
    except (OSError, http.client.HTTPException) as error:
        raise EmbeddingError(f"Ollama is not running at {HOST}:{PORT}") from error
    except (ValueError, KeyError, TypeError) as error:
        raise EmbeddingError("Ollama sent a reply that isn't embeddings") from error
    finally:
        connection.close()
    if vectors.ndim != 2 or len(vectors) != len(texts) or not np.isfinite(vectors).all():
        raise EmbeddingError("Ollama sent unusable embeddings")
    return vectors


def batches(texts: Sequence[str]) -> Iterator[list[int]]:
    """Positions of texts of similar length, because a batch is as slow as its longest text."""
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    for start in range(0, len(order), BATCH):
        yield order[start : start + BATCH]


def chunk_texts(db: sqlite3.Connection) -> tuple[list[Hit], list[str]]:
    rows = db.execute(
        "SELECT f.path, c.symbol, c.start_line, c.end_line, c.body FROM chunks c "
        "JOIN files f ON f.id = c.file_id ORDER BY f.path, c.start_line"
    ).fetchall()
    return [Hit(*r[:4]) for r in rows], [f"{r[0]} {r[1]}\n{r[4]}" for r in rows]


def key_of(text: str) -> bytes:
    return hashlib.sha256(f"{MODEL}\0{text}".encode("utf-8", "replace")).digest()


def by_similarity(query: np.ndarray, hits: Sequence[Hit], vectors: Vectors) -> list[Hit]:
    return [hits[i] for i in np.argsort(-(vectors @ query), kind="stable")]


def tests_last(hits: Iterable[Hit]) -> list[Hit]:
    hits = list(hits)
    tests = {path for path in {h.path for h in hits} if is_test(path)}
    return [h for h in hits if h.path not in tests] + [h for h in hits if h.path in tests]


def fuse(
    named: Sequence[Hit],
    keyword: Sequence[Hit],
    similar: Sequence[Hit],
    weight: float = EMBEDDING_WEIGHT,
    *,
    demote_tests: bool = True,
) -> list[Hit]:
    """Weighted reciprocal rank fusion. Symbols the query names stay first, as in BM25."""
    score: dict[Hit, float] = defaultdict(float)
    for ranking, share in ((keyword, 1), (similar, weight)):
        for position, hit in enumerate(ranking, 1):
            score[hit] += share / (RRF_K + position)
    ranked = sorted(score, key=lambda h: -score[h])
    fused = dict.fromkeys([*named, *ranked])
    return tests_last(fused) if demote_tests else list(fused)


def _in_background(work: Callable[[], object]) -> Future:
    """A daemon thread, so that a long job never keeps a closed server alive."""
    future: Future = Future()

    def run() -> None:
        try:
            future.set_result(work())
        except BaseException as error:  # noqa: BLE001 - handed to whoever waits
            future.set_exception(error)

    threading.Thread(target=run, daemon=True).start()
    return future


class Semantic:
    """Ranks the chunks of one index by similarity to a question."""

    def __init__(
        self,
        index: Index,
        embed: Callable[[Sequence[str]], Vectors] = embed,
        patience: float = PATIENCE_SECONDS,
    ) -> None:
        self.index = index
        self.patience = patience
        self._embed = embed
        self._lock = threading.Lock()
        self._known: dict[bytes, np.ndarray] = {}
        self._view: tuple[list, list[Hit], list[bytes], list[str]] | None = None
        self._matrix: tuple[list[bytes], Vectors] | None = None
        self._filling: Future | None = None
        self._asking: Future | None = None
        self._problem = ""  # the last failure, until something succeeds
        self._behind = False  # the last search gave up, so the next ones don't wait either

    def ask(self, query: str) -> Future | None:
        """Start embedding the question. Call this before refreshing, so the two overlap."""
        with self._lock:
            if self._behind and self._asking and not self._asking.done():
                return None  # don't pile requests onto a server that isn't keeping up
            self._asking = _in_background(lambda: self._call([QUERY + query])[0])
            return self._asking

    def similar(self, db: sqlite3.Connection, asked: Future | None) -> list[Hit]:
        """Every chunk, most similar first. Raises Unavailable if that would take too long."""
        deadline = time.monotonic() + (0 if self._behind else self.patience)
        try:
            hits, vectors = self._vectors(db, deadline)
            if not hits:
                return []
            if asked is None:
                raise TimeoutError
            vector = asked.result(max(0, deadline - time.monotonic()))
        except TimeoutError:
            self._behind = True
            raise Unavailable(self._problem or "the embedding model is still loading") from None
        except (EmbeddingError, Unavailable, sqlite3.Error) as error:
            self._behind = True
            raise Unavailable(str(error)) from error
        self._behind = False
        return by_similarity(vector, hits, vectors)

    def build(self) -> int:
        """Embed everything that has no vector yet, however long it takes. Returns the total."""
        with self.index.connect() as db:
            _, keys, texts = self._chunks(db)
        self._fill(keys, texts)
        return len(keys)

    def _call(self, texts: Sequence[str]) -> Vectors:
        try:
            vectors = self._embed(texts)
        except EmbeddingError as error:
            self._problem = str(error)
            raise
        self._problem = ""
        return vectors

    def _chunks(self, db: sqlite3.Connection) -> tuple[list[Hit], list[bytes], list[str]]:
        """Chunks with their keys, read again only when a file changed."""
        state = db.execute("SELECT path, sha256 FROM files ORDER BY path").fetchall()
        state += db.execute("SELECT fingerprint FROM meta").fetchall()
        view = self._view
        if view is None or view[0] != state:
            hits, texts = chunk_texts(db)
            view = self._view = (state, hits, [key_of(t) for t in texts], texts)
        return view[1:]

    def _vectors(self, db: sqlite3.Connection, deadline: float) -> tuple[list[Hit], Vectors]:
        hits, keys, texts = self._chunks(db)
        if not keys:
            return hits, np.zeros((0, 1), dtype=np.float32)
        matrix = self._matrix
        if matrix and matrix[0] is keys:
            return hits, matrix[1]
        known = self._known
        if any(key not in known for key in keys):
            with self._lock:
                if self._filling is None or self._filling.done():
                    self._filling = _in_background(lambda: self._fill(keys, texts))
                filling = self._filling
            try:
                filling.result(max(0, deadline - time.monotonic()))
            except TimeoutError:
                pass
            known = self._known
            if missing := sum(key not in known for key in keys):
                done = f"{len(keys) - missing:,} of {len(keys):,} chunks done"
                raise Unavailable(self._problem or f"embeddings are still being made, {done}")
        vectors = np.stack([known[key] for key in keys])
        self._matrix = (keys, vectors)
        # Keeps one copy in memory, and forgets code that no longer exists.
        self._known = dict(zip(keys, vectors, strict=True))
        return hits, vectors

    def _fill(self, keys: Sequence[bytes], texts: Sequence[str]) -> None:
        """Read stored vectors and make the missing ones, saving after every batch."""
        wanted = {k: t for k, t in zip(keys, texts, strict=True) if k not in self._known}
        with self.index.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS vectors (key BLOB PRIMARY KEY, vector BLOB NOT NULL)"
            )
            for key in list(wanted):
                row = db.execute("SELECT vector FROM vectors WHERE key = ?", (key,)).fetchone()
                if row:
                    self._known[key] = np.frombuffer(row[0], dtype=np.float32)
                    del wanted[key]
            names, missing = list(wanted), list(wanted.values())
            for batch in batches(missing):
                made = self._call([missing[i] for i in batch])
                rows = [(names[i], v.tobytes()) for i, v in zip(batch, made, strict=True)]
                db.execute("BEGIN IMMEDIATE")
                db.executemany("INSERT OR IGNORE INTO vectors VALUES (?, ?)", rows)
                db.execute("COMMIT")
                self._known.update(zip((names[i] for i in batch), made, strict=True))
            self._prune(db, set(keys))

    def _prune(self, db: sqlite3.Connection, used: set[bytes]) -> None:
        """Keep vectors of old code for a while, since switching branches brings it back."""
        stored = [key for (key,) in db.execute("SELECT key FROM vectors")]
        if len(stored) > 2 * len(used) + 1000:
            unused = [(key,) for key in stored if key not in used]
            db.execute("BEGIN IMMEDIATE")
            db.executemany("DELETE FROM vectors WHERE key = ?", unused)
            db.execute("COMMIT")
