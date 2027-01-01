"""Read Python files from a git revision and locate the functions in them.

Functions are found with the standard library's ast, not the project's own
tree-sitter chunker, so the chunker never marks its own homework.
"""

import ast
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

EVAL_DIR = Path(__file__).parent


@dataclass(frozen=True)
class Function:
    name: str  # qualified, for example "Index.search"
    start: int  # first line, 1-based, including decorators
    end: int
    own_lines: frozenset[int]  # excludes the bodies of nested functions


def repo_path(name: str) -> Path:
    return Path(json.loads((EVAL_DIR / "repos.json").read_text(encoding="utf-8"))[name])


def git(repo: Path, *args: str, stdin: bytes = b"") -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *args], input=stdin, capture_output=True, check=True
    ).stdout


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    return "tests" in p.parts or p.name.startswith("test_") or p.name == "conftest.py"


def snapshot(repo: Path, rev: str) -> dict[str, list[str]]:
    """Return {path: lines} for every non-empty Python file at a revision."""
    entries = []
    for row in git(repo, "ls-tree", "-r", "-z", rev).decode().split("\0"):
        if row:
            meta, path = row.split("\t", 1)
            _, kind, sha = meta.split()
            if kind == "blob" and path.endswith(".py"):
                entries.append((path, sha))
    data = git(repo, "cat-file", "--batch", stdin="".join(f"{s}\n" for _, s in entries).encode())
    files, pos = {}, 0
    for path, _ in entries:
        newline = data.index(b"\n", pos)
        size = int(data[pos:newline].split()[2])
        text = data[newline + 1 : newline + 1 + size].decode("utf-8", "replace")
        pos = newline + size + 2
        if text.strip():
            files[path] = text.replace("\r\n", "\n").split("\n")
    return files


def functions(lines: list[str]) -> list[Function]:
    """Return every function and method, outermost first."""
    spans = []

    def visit(node: ast.AST, scope: list[str]) -> None:
        for child in ast.iter_child_nodes(node):
            inner = scope
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                inner = [*scope, child.name]
                if not isinstance(child, ast.ClassDef):
                    start = min([child.lineno, *(d.lineno for d in child.decorator_list)])
                    spans.append((".".join(inner), start, child.end_lineno))
            visit(child, inner)

    visit(ast.parse("\n".join(lines)), [])
    found = []
    for name, start, end in spans:
        nested = {n for _, s, e in spans if start < s and e <= end for n in range(s, e + 1)}
        own = {n for n in range(start, end + 1) if lines[n - 1].strip()} - nested
        found.append(Function(name, start, end, frozenset(own)))
    return found
