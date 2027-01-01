import random
from collections import Counter

import pytest

from codebase_mcp.chunker import MAX_CHUNK_BYTES, MODULE, parse
from tests.random_code import random_source


def symbols(source):
    return {s.qualified: s for s in parse(source.encode()).symbols}


def assert_partition(source: bytes):
    parsed = parse(source)
    owners = Counter(n for c in parsed.chunks for n in range(c.start, c.end + 1))
    assert all(uses == 1 for uses in owners.values())
    assert [n for n, line in enumerate(parsed.lines, 1) if line.strip() and not owners[n]] == []


def test_nested_classes_async_functions_and_decorators():
    found = symbols(
        "class A:\n"
        "    class B:\n"
        "        @staticmethod\n"
        "        async def run(\n"
        "            x: int,\n"
        "        ) -> int:\n"
        "            '''Do it.\n"
        "            Twice.'''\n"
        "            def inner(): pass\n"
    )
    assert {name: s.kind for name, s in found.items()} == {
        "A": "class",
        "A.B": "class",
        "A.B.run": "method",
        "A.B.run.inner": "function",
    }
    run = found["A.B.run"]
    assert (run.start, run.end) == (3, 9)
    assert run.signature == "async def run( x: int, ) -> int"
    assert run.docstring == "Do it.\nTwice."


def test_definitions_inside_branches_are_found():
    source = (
        "if x:\n  def a(): pass\nelse:\n  def b(): pass\ntry:\n  pass\nexcept E:\n  class C: pass\n"
    )
    assert set(symbols(source)) == {"a", "b", "C"}


def test_code_after_a_syntax_error_is_still_found():
    assert set(symbols("def broken(:\n    x = 1\n\ndef ok():\n    pass\n")) == {"broken", "ok"}


def test_module_code_and_comments_above_a_function():
    parsed = parse(b"import os\n\n# Why this exists.\ndef f():\n    pass\n\nX = 1\n")
    assert [(c.symbol, c.start, c.end) for c in parsed.chunks] == [
        (MODULE, 1, 1),
        ("f", 3, 5),
        (MODULE, 7, 7),
    ]


def test_long_function_is_split_at_statements():
    body = "".join(f"    if flag_{i}:\n        call_{i}()\n" for i in range(300))
    parsed = parse(f"def f():\n{body}".encode())
    assert len(parsed.chunks) > 2
    for chunk in parsed.chunks:
        assert chunk.symbol == "f"
        assert sum(len(x) + 1 for x in parsed.lines[chunk.start - 1 : chunk.end]) <= MAX_CHUNK_BYTES
        assert not parsed.lines[chunk.start - 1].startswith("        ")


@pytest.mark.parametrize(
    "source",
    [
        b"",
        b"\n\n  \n",
        b"\xef\xbb\xbfdef f():\r\n    pass\r\n",
        b"x = '" + b"a" * 10_000 + b"'\ny = 1",
        b"\xff\xfe\x00bad \x80 bytes\ndef f(): pass",
        b"def (x):\n  pass\nclass :\n  pass\n",
        b"".join(b" " * i + b"def f%d():\n" % i for i in range(1500)),
        b"(" * 5000,
    ],
    ids=["empty", "blank", "bom-crlf", "long-line", "binary", "nameless", "deep", "parens"],
)
def test_odd_files_are_fully_covered(source):
    assert_partition(source)


@pytest.mark.parametrize("seed", range(4))
def test_random_broken_code_is_fully_covered(seed):
    rng = random.Random(seed)
    for _ in range(100):
        assert_partition(random_source(rng).encode())
