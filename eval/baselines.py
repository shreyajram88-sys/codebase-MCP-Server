"""The two methods the real search has to beat. Each returns ranked line ranges."""

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from eval.tokens import count

Files = dict[str, list[str]]


@dataclass(frozen=True)
class Range:
    path: str
    start: int  # 1-based, inclusive
    end: int


GREP_CONTEXT = 5
WINDOW_TOKENS = 500
WINDOW_OVERLAP = 100

_COMMON = (
    "a an and are as at be by do does for from has have how if in into is it its of on one "
    "or so that the their them they this to was what when where which while who why with"
)
STOPWORDS = frozenset(_COMMON.split())


def terms(query: str) -> list[str]:
    """Lower-case search words, without stopwords or a plural "s"."""
    words = re.findall(r"[a-z0-9_]+", query.lower())
    kept = [w for w in words if w not in STOPWORDS and len(w) > 1]
    return list(dict.fromkeys(w[:-1] if len(w) > 3 and re.search("[^s]s$", w) else w for w in kept))


def grep(files: Files, query: str) -> list[Range]:
    """Case-insensitive substring search, best lines first, with context around each.

    Lines matching more of the query's words come first, then lines matching rarer
    words. This stands in for one good grep, not for an agent that searches repeatedly.
    """
    words = terms(query)
    hits = []
    line_counts = dict.fromkeys(words, 0)
    for path in sorted(files):
        for number, line in enumerate(files[path], 1):
            lowered = line.lower()
            if matched := [w for w in words if w in lowered]:
                hits.append((path, number, matched))
                for word in matched:
                    line_counts[word] += 1
    hits.sort(key=lambda h: (-len(h[2]), -sum(1 / line_counts[w] for w in h[2]), h[0], h[1]))

    ranges, covered = [], set()
    for path, number, _ in hits:
        if (path, number) in covered:
            continue
        start = max(1, number - GREP_CONTEXT)
        end = min(len(files[path]), number + GREP_CONTEXT)
        covered.update((path, n) for n in range(start, end + 1))
        ranges.append(Range(path, start, end))
    return ranges


def split_windows(path: str, lines: list[str]) -> list[Range]:
    """Cut a file into overlapping windows of whole lines, by token count."""
    costs = [count(line) for line in lines]
    windows, start = [], 0
    while True:
        end, total = start, 0
        while end < len(lines) and (end == start or total + costs[end] <= WINDOW_TOKENS):
            total += costs[end]
            end += 1
        windows.append(Range(path, start + 1, end))
        if end == len(lines):
            return windows
        back, overlap = end, 0
        while back - 1 > start and overlap + costs[back - 1] <= WINDOW_OVERLAP:
            back -= 1
            overlap += costs[back]
        start = back


def split_identifiers(text: str) -> str:
    """Append the parts of compound names: "VerityTarget" also becomes "Verity Target"."""
    parts = []
    for name in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)):
        pieces = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)
        if len(pieces) > 1:
            parts += pieces
    return f"{text}\n{' '.join(sorted(parts))}"


def rank_bm25(chunks: list[Range], files: Files, query: str) -> list[Range]:
    """Rank chunks with SQLite FTS5. Any chunker can be compared through this."""
    words = re.findall(r"[a-z0-9]+", query.lower())
    words = [w for w in dict.fromkeys(words) if w not in STOPWORDS and len(w) > 1]
    if not words:
        return []
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE VIRTUAL TABLE chunks USING fts5(body, tokenize='porter unicode61')")
        db.executemany(
            "INSERT INTO chunks(rowid, body) VALUES (?, ?)",
            (
                (i, split_identifiers("\n".join([c.path, *files[c.path][c.start - 1 : c.end]])))
                for i, c in enumerate(chunks)
            ),
        )
        match = " OR ".join(f'"{w}"' for w in words)
        rows = db.execute(
            "SELECT rowid FROM chunks WHERE chunks MATCH ? ORDER BY bm25(chunks), rowid", (match,)
        )
        return [chunks[rowid] for (rowid,) in rows]
    finally:
        db.close()


def windows(files: Files, query: str) -> list[Range]:
    chunks = [w for path in sorted(files) for w in split_windows(path, files[path])]
    return rank_bm25(chunks, files, query)


METHODS: dict[str, Callable[[Files, str], list[Range]]] = {
    "grep": grep,
    "fixed windows": windows,
}
