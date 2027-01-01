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
OUTLINES = {"verity-rag": "src/api/app.py", "optitrace": "backend/src/optitrace/video/stream.py"}


async def measure(name: str, folder: Path) -> str:
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "codebase_mcp", "--repo", str(folder / name)],
        # Keeps the temporary index out of the real home folder.
        env={**os.environ, "USERPROFILE": str(folder), "HOME": str(folder)},
    )
    queries = [q["query"] for q in load()] * ROUNDS
    calls = {
        "search_code": [{"query": query} for query in queries],
        "get_symbol": [{"name": "__init__"}] * 40,
        "get_file_outline": [{"path": OUTLINES[name]}] * 40,
    }
    cells = []
    async with Client(stdio_client(server)) as client:
        await client.call_tool("search_code", {"query": "warm up"})
        for tool, arguments in calls.items():
            times = []
            for argument in arguments:
                started = time.perf_counter()
                result = await client.call_tool(tool, argument)
                times.append((time.perf_counter() - started) * 1000)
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
    text = "\n".join(
        [
            "# Search speed",
            "",
            "Milliseconds per call, median / p95. Regenerate with `python -m eval.search_speed`.",
            "",
            "| Repo | search_code | get_symbol | get_file_outline |",
            "|---|---|---|---|",
            *rows,
            "",
            "Measured by an MCP client talking to a real server process. Every call first checks",
            "all files for changes. Warm disk cache, i7-14650HX, Windows 11.",
            "",
        ]
    )
    (EVAL_DIR / "results" / "search_speed.md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
