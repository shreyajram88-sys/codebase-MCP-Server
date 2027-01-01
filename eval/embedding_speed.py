"""Time what embeddings would add on OptiTrace: indexing, one edited file and each query.

python -m eval.embedding_speed
"""

import sqlite3
import sys
import time
from collections import defaultdict

from codebase_mcp import index, search
from eval.corpus import EVAL_DIR, repo_path, snapshot
from eval.embeddings import MODEL, QUERY, Embedder, by_similarity, chunk_texts, fuse, tests_last
from eval.index_speed import summary
from eval.questions_io import load

INDEX_RUNS = 2
LOAD_RUNS = 3
QUERY_ROUNDS = 4
FILE_RUNS = 10


def milliseconds(started: float) -> float:
    return (time.perf_counter() - started) * 1000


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
        vectors = embedder.embed_all(texts)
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
            f"{len(added)} queries with the model loaded and the vectors in memory. Ollama unloads an",
            "idle model, so the first query after a break also pays the load time.",
            "",
        ]
    )
    (EVAL_DIR / "results" / "embedding_speed.md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
