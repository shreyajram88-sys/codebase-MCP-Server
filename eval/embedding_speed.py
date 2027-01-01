"""Time what embeddings would add on OptiTrace: indexing, one edited file and each query.

python -m eval.embedding_speed
"""

import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from codebase_mcp import index, search
from codebase_mcp.semantic import MODEL, QUERY, by_similarity, chunk_texts, fuse, tests_last
from eval.corpus import EVAL_DIR, repo_path, snapshot
from eval.embeddings import Embedder
from eval.index_speed import summary
from eval.questions_io import load

INDEX_RUNS = 2
LOAD_RUNS = 3
QUERY_ROUNDS = 2
FILE_RUNS = 10


def milliseconds(started: float) -> float:
    return (time.perf_counter() - started) * 1000


def whole_queries(embedder: Embedder, folder: Path) -> dict[str, list[float]]:
    """Everything the server does for a query, in turn without and with embeddings.

    The hybrid embeds the question while git checks the files, so the two waits overlap.
    """
    clone = folder / "optitrace"
    command = ["git", "clone", "-q", "--no-hardlinks", str(repo_path("optitrace")), str(clone)]
    subprocess.run(command, check=True)
    repo = index.Index(clone, folder / "index.db")
    repo.refresh()
    with repo.connect() as db:
        hits, texts = chunk_texts(db)
    vectors = np.stack(embedder.embed_all(texts))
    times = {"BM25": [], "hybrid": []}
    worker = ThreadPoolExecutor(1)
    for question in load() * QUERY_ROUNDS:
        query = question["query"]
        for name, taken in times.items():
            started = time.perf_counter()
            if name == "hybrid":
                embedded = worker.submit(embedder.embed, [QUERY + query])
            repo.refresh()
            with repo.connect() as db:
                ranked = search.rank(db, query)
                if name == "hybrid":
                    vector = embedded.result()[0]
                    similar = tests_last(by_similarity(vector, hits, vectors))
                    ranked = fuse([], ranked, similar)
                search.render(db, ranked, 2000)
            taken.append(milliseconds(started))
    return times


def main() -> None:
    embedder = Embedder()
    db = sqlite3.connect(":memory:")
    index.create_tables(db)
    for path, lines in sorted(snapshot(repo_path("optitrace"), "HEAD").items()):
        index.add_file(db, path, "", "\n".join(lines).encode())
    hits, texts = chunk_texts(db)

    loads = []
    for _ in range(LOAD_RUNS):
        embedder.unload()
        started = time.perf_counter()
        embedder.embed(["warm up"])
        loads.append(milliseconds(started))

    full = []
    for _ in range(INDEX_RUNS):
        started = time.perf_counter()
        vectors = np.stack(embedder.embed_all(texts))
        full.append(milliseconds(started) / 1000)

    by_file = defaultdict(list)
    for hit, text in zip(hits, texts, strict=True):
        by_file[hit.path].append(text)
    sizes = sorted(by_file.values(), key=len)
    edits = {}
    for label, chunks in (("Median", sizes[len(sizes) // 2]), ("Largest", sizes[-1])):
        times = []
        for _ in range(FILE_RUNS):
            started = time.perf_counter()
            embedder.embed_all(chunks)
            times.append(milliseconds(started))
        edits[label] = (len(chunks), summary(times))

    embedding, comparing, added = [], [], []
    for question in load() * QUERY_ROUNDS:
        keyword = tests_last(search.rank(db, question["query"], tests_last=False))
        started = time.perf_counter()
        query = embedder.embed([QUERY + question["query"]])[0]
        embedding.append(milliseconds(started))
        middle = time.perf_counter()
        fuse([], keyword, tests_last(by_similarity(query, hits, vectors)))
        comparing.append(milliseconds(middle))
        added.append(milliseconds(started))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        whole = whole_queries(embedder, Path(folder))

    text = "\n".join(
        [
            "# Embedding speed on OptiTrace",
            "",
            f"`{MODEL}` on an RTX 5060 Laptop GPU. Regenerate with `python -m eval.embedding_speed`.",
            "",
            "| Step | Time |",
            "|---|---|",
            f"| Embed all {len(texts):,} chunks | {' and '.join(f'{t:.0f} s' for t in full)} |",
            *(
                f"| {label} file re-embedded ({n} chunks), median / p95 | {time_} ms |"
                for label, (n, time_) in edits.items()
            ),
            f"| Load the model into the GPU | {', '.join(f'{t / 1000:.1f} s' for t in loads)} |",
            f"| Embed one query, median / p95 | {summary(embedding)} ms |",
            f"| Compare with every chunk and fuse, median / p95 | {summary(comparing)} ms |",
            f"| **Added to each warm query, median / p95** | **{summary(added)} ms** |",
            "",
            "| Whole query, including the freshness check | Median / p95 |",
            "|---|---|",
            *(f"| {name} | {summary(times)} ms |" for name, times in whole.items()),
            "",
            f"{len(added)} queries with the model loaded and the vectors in memory. Ollama unloads an",
            "idle model, so the first query after a break also pays the load time.",
            "",
        ]
    )
    (EVAL_DIR / "results" / "embedding_speed.md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
