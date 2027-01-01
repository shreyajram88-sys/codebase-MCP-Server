"""Split Python source into chunks that follow its functions and classes.

Chunks partition the file: every non-blank line is in exactly one chunk, even when
the code has syntax errors. Lines are 1-based and inclusive.
"""

from dataclasses import dataclass, field

import tree_sitter_python
from tree_sitter import Language, Node, Parser

MAX_CHUNK_BYTES = 3000  # about 800 tokens
MAX_DEPTH = 50
MODULE = "<module>"

_LANGUAGE = Language(tree_sitter_python.language())
_DEFINITIONS = {"function_definition", "class_definition"}


@dataclass(frozen=True)
class Chunk:
    symbol: str  # qualified name of the owner, or "<module>"
    start: int
    end: int


@dataclass(frozen=True)
class Symbol:
    name: str
    qualified: str  # for example "Index.search"
    kind: str  # "class", "function" or "method"
    start: int  # including decorators
    end: int
    signature: str
    docstring: str


@dataclass(frozen=True)
class Parsed:
    lines: list[str]
    chunks: list[Chunk]
    symbols: list[Symbol]


@dataclass
class _Definition:
    symbol: Symbol
    children: list["_Definition"] = field(default_factory=list)


def parse(source: bytes) -> Parsed:
    source = source.removeprefix(b"\xef\xbb\xbf")
    # Cut on \n alone, as tree-sitter does, so that line numbers agree.
    lines = [line.removesuffix("\r") for line in source.decode("utf-8", "replace").split("\n")]
    top, symbols = _definitions(source)
    chunks: list[Chunk] = []
    _split(lines, MODULE, 1, len(lines), top, chunks)
    return Parsed(lines, chunks, symbols)


def _definitions(source: bytes) -> tuple[list[_Definition], list[Symbol]]:
    top: list[_Definition] = []
    symbols = []
    root = Parser(_LANGUAGE).parse(source).root_node
    # A stack, because broken code can nest deeper than Python's recursion limit.
    stack: list[tuple[Node, _Definition | None, int]] = [(root, None, 0)]
    while stack:
        node, parent, depth = stack.pop()
        if node.type in _DEFINITIONS and depth < MAX_DEPTH and node.child_by_field_name("name"):
            found = _Definition(_describe(node, parent))
            (parent.children if parent else top).append(found)
            symbols.append(found.symbol)
            parent, depth = found, depth + 1
        stack += [(child, parent, depth) for child in node.children if _may_hold_definitions(child)]
    for siblings in [top, *(d.children for d in _walk(top))]:
        siblings.sort(key=lambda d: (d.symbol.start, d.symbol.end))
    return top, sorted(symbols, key=lambda s: (s.start, -s.end, s.qualified))


def _walk(definitions: list[_Definition]):
    stack = list(definitions)
    while stack:
        found = stack.pop()
        yield found
        stack += found.children


def _may_hold_definitions(node: Node) -> bool:
    return node.type in ("block", "ERROR") or node.type.endswith(
        ("_definition", "_statement", "_clause")
    )


def _describe(node: Node, parent: _Definition | None) -> Symbol:
    name = _text(node.child_by_field_name("name"))
    if node.type == "class_definition":
        kind = "class"
    else:
        kind = "method" if parent and parent.symbol.kind == "class" else "function"
    decorated = node.parent is not None and node.parent.type == "decorated_definition"
    colon = next((c for c in node.children if c.type == ":"), None)
    header = node.text[: colon.start_byte - node.start_byte] if colon else node.text.split(b"\n")[0]
    return Symbol(
        name=name,
        qualified=f"{parent.symbol.qualified}.{name}" if parent else name,
        kind=kind,
        start=(node.parent if decorated else node).start_point.row + 1,
        end=node.end_point.row + 1,
        signature=" ".join(header.decode("utf-8", "replace").split()),
        docstring=_docstring(node.child_by_field_name("body")),
    )


def _docstring(body: Node | None) -> str:
    first = body.named_children[0] if body and body.named_children else None
    if first is None or first.type != "expression_statement" or not first.named_children:
        return ""
    string = first.named_children[0]
    if string.type != "string":
        return ""
    content = b"".join(c.text for c in string.named_children if c.type == "string_content")
    return "\n".join(
        line.strip() for line in content.decode("utf-8", "replace").split("\n")
    ).strip()


def _text(node: Node) -> str:
    return node.text.decode("utf-8", "replace")


def _split(
    lines: list[str],
    owner: str,
    start: int,
    end: int,
    definitions: list[_Definition],
    chunks: list[Chunk],
) -> None:
    """Chunk lines start..end: each definition separately, and the lines between them."""
    cursor = start
    for definition in definitions:
        symbol = definition.symbol
        last = min(symbol.end, end)
        if last < cursor:
            continue
        first = max(symbol.start, cursor)
        while first > cursor and lines[first - 2].lstrip().startswith("#"):
            first -= 1  # comments directly above belong with the definition
        _add(lines, owner, cursor, first - 1, chunks)
        inner = definition.children
        if inner and (symbol.kind == "class" or _size(lines, first, last) > MAX_CHUNK_BYTES):
            _split(lines, symbol.qualified, first, last, inner, chunks)
        else:
            _add(lines, symbol.qualified, first, last, chunks)
        cursor = last + 1
    _add(lines, owner, cursor, end, chunks)


def _add(lines: list[str], owner: str, start: int, end: int, chunks: list[Chunk]) -> None:
    """Add lines start..end as one chunk, or several if they are too long."""
    while True:
        while start <= end and not lines[start - 1].strip():
            start += 1
        while end >= start and not lines[end - 1].strip():
            end -= 1
        if start > end:
            return
        stop = _stop(lines, start, end)
        chunks.append(Chunk(owner, start, stop))
        start = stop + 1


def _stop(lines: list[str], start: int, end: int) -> int:
    """The last line of the next chunk. One over-long line is a chunk of its own."""
    size = 0
    for fits in range(start, end + 1):
        size += _size(lines, fits, fits)
        if size > MAX_CHUNK_BYTES:
            break
    else:
        return end
    if fits == start:
        return start
    # Cut before the least indented line in the second half, which likely starts a statement.
    options = [n for n in range((start + fits) // 2 + 1, fits + 1) if lines[n - 1].strip()]
    if not options:
        return fits - 1
    return min(options, key=lambda n: (_indent(lines[n - 1]), -n)) - 1


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _size(lines: list[str], start: int, end: int) -> int:
    return sum(len(line.encode("utf-8", "replace")) + 1 for line in lines[start - 1 : end])
