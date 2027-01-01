"""Time the tools through a real server process, freshness check included.

python -m eval.search_speed
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import anyio
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from eval.corpus import EVAL_DIR, repo_path
from eval.index_speed import summary
from eval.questions_io import load

ROUNDS = 2
EDITS = 30
OUTLINES = {"verity-rag": "src/api/app.py", "optitrace": "backend/src/optitrace/video/stream.py"}


# The server with a port where nothing listens, which is how a stopped Ollama looks.
WITHOUT_OLLAMA = "import codebase_mcp.semantic as s; s.PORT = 1; import codebase_mcp.__main__ as m"


def milliseconds(started: float) -> float:
    return (time.perf_counter() - started) * 1000


async def search(client: Client, query: str) -> tuple[float, bool]:
    """Time one search, and tell whether it used embeddings."""
    started = time.perf_counter()
    result = await client.call_tool("search_code", {"query": query})
    taken = milliseconds(started)
    if result.is_error:
        raise RuntimeError(result.content[0].text)
    return taken, "lexical_only" not in result.content[0].text


def server(folder: Path, name: str, *options: str, ollama: bool = True) -> StdioServerParameters:
    start = ["-m", "codebase_mcp"] if ollama else ["-c", f"{WITHOUT_OLLAMA}; m.main()"]
    return StdioServerParameters(
        command=sys.executable,
        args=[*start, "--repo", str(folder / name), *options],
        # Keeps the temporary index out of the real home folder.
        env={**os.environ, "USERPROFILE": str(folder), "HOME": str(folder)},
    )


async def measure_hybrid(name: str, folder: Path) -> list[str]:
    """First use, warm searches, searches right after an edit, and a stopped Ollama."""
    queries = [q["query"] for q in load()] * ROUNDS
    repo = folder / name
    async with Client(stdio_client(server(folder, name))) as client:
        started = time.perf_counter()
        first, _ = await search(client, queries[0])
        while not (await search(client, queries[0]))[1]:
            await anyio.sleep(0.2)
        ready = milliseconds(started) / 1000
        warm = [await search(client, query) for query in queries]
        edited = []
        paths = sorted(repo.rglob("*.py"), key=lambda p: p.stat().st_size)
        middle = paths[len(paths) // 2 - EDITS // 2 :][:EDITS]
        for path, query in zip(middle, queries, strict=False):
            # Shifts nothing but the first chunk, so this is the usual small edit.
            path.write_bytes(path.read_bytes() + b"\n\nADDED_BY_SPEED_TEST = 1\n")
            edited.append(await search(client, query))
    async with Client(stdio_client(server(folder, name, ollama=False))) as client:
        stopped_first, _ = await search(client, queries[0])
        stopped = [await search(client, query) for query in queries[:40]]
    rows = []
    for label, calls in (
        ("Warm", warm),
        ("Right after an edit", edited),
        ("Ollama stopped", stopped),
    ):
        used = sum(hybrid for _, hybrid in calls)
        rows.append(
            f"| {name} | {label} | {summary([t for t, _ in calls])} | {used} of {len(calls)} |"
        )
    rows.append(f"| {name} | First search ever, keywords only | {first:.0f} | 0 of 1 |")
    rows.append(f"| {name} | First search, Ollama stopped | {stopped_first:.0f} | 0 of 1 |")
    return [*rows, f"| {name} | Until embeddings were ready | {ready:.0f} s | |"]


async def measure(name: str, folder: Path) -> str:
    queries = [q["query"] for q in load()] * ROUNDS
    calls = {
        "search_code": [{"query": query} for query in queries],
        "get_symbol": [{"name": "__init__"}] * 40,
        "get_file_outline": [{"path": OUTLINES[name]}] * 40,
    }
    cells = []
    async with Client(stdio_client(server(folder, name, "--no-embeddings"))) as client:
        await client.call_tool("search_code", {"query": "warm up"})
        for tool, arguments in calls.items():
            times = []
            for argument in arguments:
                started = time.perf_counter()
                result = await client.call_tool(tool, argument)
                times.append(milliseconds(started))
                if result.is_error:
                    raise RuntimeError(result.content[0].text)
            cells.append(summary(times))
    return f"| {name} | {' | '.join(cells)} |"


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for name in OUTLINES:
            command = ["git", "clone", "-q", "--no-hardlinks", str(repo_path(name)), name]
            subprocess.run(command, cwd=folder, check=True)
        rows = [anyio.run(measure, name, Path(folder)) for name in OUTLINES]
        hybrid = [row for name in OUTLINES for row in anyio.run(measure_hybrid, name, Path(folder))]
    text = "\n".join(
        [
            "# Search speed",
            "",
            "Milliseconds per call, median / p95. Regenerate with `python -m eval.search_speed`.",
            "",
            "## Keywords only (`--no-embeddings`)",
            "",
            "| Repo | search_code | get_symbol | get_file_outline |",
            "|---|---|---|---|",
            *rows,
            "",
            "## search_code with embeddings",
            "",
            "| Repo | Situation | Time | Used embeddings |",
            "|---|---|---|---|",
            *hybrid,
            "",
            "Measured by an MCP client talking to a real server process. Every call first checks",
            "all files for changes. Warm disk cache, i7-14650HX, RTX 5060 Laptop GPU, Windows 11.",
            "",
        ]
    )
    (EVAL_DIR / "results" / "search_speed.md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
