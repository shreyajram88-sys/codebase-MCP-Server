"""Time the index on temporary clones, so that the real repositories are never edited.

python -m eval.index_speed
"""

import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from codebase_mcp.index import Index
from eval.corpus import EVAL_DIR, repo_path

COLD_RUNS = 5
WARM_RUNS = 40


def summary(times: list[float]) -> str:
    p95 = statistics.quantiles(times, n=20, method="inclusive")[-1]
    return f"{statistics.median(times):.0f} / {p95:.0f}"


def measure(name: str, folder: Path) -> str:
    clone = folder / name
    command = ["git", "clone", "-q", "--no-hardlinks", str(repo_path(name)), str(clone)]
    subprocess.run(command, check=True)
    Index(clone, folder / f"{name}-warm-up.db").refresh()

    cold = [
        Index(clone, folder / f"{name}-{run}.db").refresh().elapsed_ms for run in range(COLD_RUNS)
    ]
    index = Index(clone, folder / f"{name}-0.db")
    report = index.refresh()
    unchanged = [index.refresh().elapsed_ms for _ in range(WARM_RUNS)]

    edited = max(clone.rglob("*.py"), key=lambda p: p.stat().st_size)
    original = edited.read_bytes()
    one_file = []
    for run in range(WARM_RUNS):
        edited.write_bytes(original + f"\nedit_{run} = {run}\n".encode())
        result = index.refresh()
        if (result.added, result.changed, result.removed) != (0, 1, 0):
            raise RuntimeError(f"expected one changed file, got {result}")
        one_file.append(result.elapsed_ms)
    return f"| {name} | {report.files} | {' | '.join(map(summary, (cold, unchanged, one_file)))} |"


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        rows = [measure(name, Path(folder)) for name in ("verity-rag", "optitrace")]
    text = "\n".join(
        [
            "# Index speed",
            "",
            "Milliseconds, median / p95. Regenerate with `python -m eval.index_speed`.",
            "",
            "| Repo | Files | Cold index | Nothing changed | Largest file edited |",
            "|---|---|---|---|---|",
            *rows,
            "",
            f"{COLD_RUNS} cold runs and {WARM_RUNS} of each other kind, on temporary clones.",
            "Warm disk cache, i7-14650HX, Windows 11. Every run hashes all files.",
            "",
        ]
    )
    (EVAL_DIR / "results" / "index_speed.md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
