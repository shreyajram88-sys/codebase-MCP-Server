"""Text and path rules shared by the index, the search and the evaluation baselines."""

import re
from pathlib import PurePosixPath

_COMMON = (
    "a an and are as at be by do does for from has have how if in into is it its of on one "
    "or so that the their them they this to was what when where which while who why with"
)
STOPWORDS = frozenset(_COMMON.split())
MAX_QUERY_WORDS = 64


def split_identifiers(text: str) -> str:
    """Append the parts of compound names: "VerityTarget" also becomes "Verity Target"."""
    parts = []
    for name in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)):
        pieces = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)
        if len(pieces) > 1:
            parts += pieces
    return f"{text}\n{' '.join(sorted(parts))}"


def match_expression(query: str) -> str:
    """A safe FTS5 query for any text: each word quoted, any may match. "" if none is left."""
    words = dict.fromkeys(re.findall(r"[a-z0-9]+", query.lower()))
    kept = [w for w in words if w not in STOPWORDS and len(w) > 1]
    return " OR ".join(f'"{w}"' for w in kept[:MAX_QUERY_WORDS])


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    return "tests" in p.parts or p.name.startswith("test_") or p.name == "conftest.py"
