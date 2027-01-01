"""Query the index: ranked search, symbol lookup and file outlines.

Everything returned comes from the index, never from a path the caller supplies, so a
request can't reach files outside the repository.
"""

import re
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

from codebase_mcp.text import is_test, match_expression

BYTES_PER_TOKEN = 3.5  # Python measures 3.8 to 4.2, so budgets err on the small side
SYMBOL_COLUMNS = "f.path, s.qualified, s.start_line, s.end_line"


@dataclass(frozen=True)
class Hit:
    path: str
    symbol: str
    start: int
    end: int


def rank(db: sqlite3.Connection, query: str, *, tests_last: bool = True) -> list[Hit]:
    """Definitions of symbols the query names come first, then chunks by BM25."""
    named = find_named(db, query)
    chunks: list[Hit] = []
    if expression := match_expression(query):
        rows = db.execute(
            "SELECT f.path, c.symbol, c.start_line, c.end_line FROM chunks_fts "
            "JOIN chunks c ON c.id = chunks_fts.rowid JOIN files f ON f.id = c.file_id "
            "WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts), f.path, c.start_line",
            (expression,),
        )
        chunks = [Hit(*row) for row in rows]
    if tests_last and not asks_for_tests(query):
        named.sort(key=lambda hit: is_test(hit.path))
        chunks.sort(key=lambda hit: is_test(hit.path))
    return list(dict.fromkeys([*named, *chunks]))


def asks_for_tests(query: str) -> bool:
    return bool(re.search(r"\btest", query, re.IGNORECASE))


def find_named(db: sqlite3.Connection, query: str) -> list[Hit]:
    """Definitions of the symbols a query names."""
    return [hit for name in _names_in(query) for hit in find_symbol(db, name)]


def _names_in(query: str) -> list[str]:
    """Words that are clearly code. An ordinary word counts only if it is the whole query."""
    query = query.strip()
    if re.fullmatch(r"[^\W\d][\w.]*", query):
        return [query]
    words = re.findall(r"[^\W\d]\w*(?:\.\w+)*", query)
    return list(dict.fromkeys(w for w in words if re.search(r"_|\.|[a-z][A-Z]", w)))


def find_symbol(db: sqlite3.Connection, name: str, path: str | None = None) -> list[Hit]:
    """Every definition called `name`, which may be qualified, such as "Index.search"."""
    rows = db.execute(
        f"SELECT {SYMBOL_COLUMNS} FROM symbols s JOIN files f ON f.id = s.file_id "
        "WHERE s.name = ?1 OR s.qualified = ?1 OR substr(s.qualified, -length(?1) - 1) = '.' || ?1 "
        "ORDER BY s.qualified != ?1, f.path, s.start_line",
        (name,),
    )
    return [hit for hit in (Hit(*row) for row in rows) if path is None or hit.path == path]


def outline(db: sqlite3.Connection, path: str) -> list[tuple[int, int, int, str]] | None:
    """(depth, start, end, signature) of each definition, or None for an unknown file."""
    if not db.execute("SELECT 1 FROM files WHERE path = ?", (path,)).fetchone():
        return None
    rows = db.execute(
        "SELECT s.start_line, s.end_line, s.signature FROM symbols s "
        "JOIN files f ON f.id = s.file_id WHERE f.path = ? ORDER BY s.start_line, s.end_line DESC",
        (path,),
    )
    entries, open_until = [], []
    for start, end, signature in rows:
        while open_until and open_until[-1] < start:
            open_until.pop()
        entries.append((len(open_until), start, end, signature))
        open_until.append(end)
    return entries


def read_lines(db: sqlite3.Connection, hit: Hit) -> dict[int, str]:
    """The indexed lines of a hit, by line number. Blank lines between chunks are restored."""
    lines = dict.fromkeys(range(hit.start, hit.end + 1), "")
    rows = db.execute(
        "SELECT c.start_line, c.body FROM chunks c JOIN files f ON f.id = c.file_id "
        "WHERE f.path = ? AND c.start_line <= ? AND c.end_line >= ?",
        (hit.path, hit.end, hit.start),
    )
    for first, body in rows:
        for number, line in enumerate(body.split("\n"), first):
            if number in lines:
                lines[number] = line
    return lines


def render(db: sqlite3.Connection, hits: Iterable[Hit], token_budget: int) -> str:
    """Show hits in order until the budget is spent. No line of code is shown twice."""
    room = token_budget * BYTES_PER_TOKEN - 120  # leaves space for the closing note
    shown: set[tuple[str, int]] = set()
    blocks = []
    left_out = 0
    for hit in hits:
        if room <= 0:
            left_out += 1
            continue
        lines = {n: t for n, t in read_lines(db, hit).items() if (hit.path, n) not in shown}
        if not any(text.strip() for text in lines.values()):
            continue
        header = f"{hit.path}:{hit.start}-{hit.end} {hit.symbol}"
        room -= len(header.encode()) + 2
        kept = []
        for number, text in lines.items():
            room -= len(text.encode("utf-8", "replace")) + 1
            if room <= 0:
                break
            kept.append(text)
            shown.add((hit.path, number))
        if not kept:
            left_out += 1
            continue
        if len(kept) < len(lines):
            kept.append(f"... cut, {len(lines) - len(kept)} more lines")
        blocks.append("\n".join([header, *kept]))
    if left_out:
        blocks.append(f"{left_out} more results not shown. Narrow the query or raise token_budget.")
    return "\n\n".join(blocks)
