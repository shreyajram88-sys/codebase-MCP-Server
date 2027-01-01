"""Experiment: does adding local embeddings beat keyword search? Development questions only.

    python -m eval.embeddings

Needs Ollama running with the model pulled. EMBEDDING_WEIGHT was chosen on the development
questions; everything else was fixed before the first scored run.
"""

import hashlib
import http.client
import json
import sqlite3
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence

import numpy as np

from codebase_mcp import index, search
from codebase_mcp.search import Hit
from codebase_mcp.text import is_test
from eval.baselines import Files, Range
from eval.benchmark import BUDGETS, METRICS, table
from eval.corpus import EVAL_DIR
from eval.questions_io import load, open_question
from eval.scoring import file_reciprocal_rank, fill, is_found, recall

MODEL = "qwen3-embedding:0.6b"
# The model card's query format. Documents get no prefix.
QUERY = "Instruct: Given a question about a codebase, retrieve the code that answers it\nQuery:"
RRF_K = 60  # the constant from the original RRF paper, not tuned
# Plain RRF (weight 1) favours chunks found by both searches, which buries the ones that share
# no word with the question: the very ones embeddings are for.
EMBEDDING_WEIGHT = 2
BATCH = 32
CONTEXT = 4096  # tokens; a chunk is at most about 1,000
CACHE = EVAL_DIR / "embeddings.db"  # ignored by git, safe to delete

Vectors = np.ndarray  # one float32 row per text, each of length 1


class Embedder:
    """Unit-length vectors from the local Ollama server."""

    def __init__(self) -> None:
        # Not "localhost", which can cost seconds on Windows while IPv6 is tried first.
        self.connection = http.client.HTTPConnection("127.0.0.1", 11434, timeout=300)

    def embed(self, texts: Sequence[str]) -> Vectors:
        body = {
            "model": MODEL,
            "input": list(texts),
            "truncate": False,
            "keep_alive": "10m",
            "options": {"num_ctx": CONTEXT},
        }
        self.connection.request("POST", "/api/embed", json.dumps(body))
        reply = json.loads(self.connection.getresponse().read())
        if "embeddings" not in reply:
            raise RuntimeError(f"Ollama: {reply.get('error', reply)}")
        return np.array(reply["embeddings"], dtype=np.float32)

    def unload(self) -> None:
        self.connection.request("POST", "/api/embed", json.dumps({"model": MODEL, "keep_alive": 0}))
        self.connection.getresponse().read()

    def embed_all(self, texts: Sequence[str]) -> list[np.ndarray]:
        """Batches of similar length, because a batch is as slow as its longest text."""
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        vectors: list = [None] * len(texts)
        for start in range(0, len(order), BATCH):
            batch = order[start : start + BATCH]
            for i, vector in zip(batch, self.embed([texts[i] for i in batch]), strict=True):
                vectors[i] = vector
        return vectors


class Cache:
    """Revisions share most of their code, so each distinct text is embedded once."""

    def __init__(self, embedder: Embedder) -> None:
        self.embedder = embedder
        self.db = sqlite3.connect(CACHE)
        self.db.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, vector BLOB)")

    def get(self, texts: Sequence[str]) -> Vectors:
        keys = [hashlib.sha256(f"{MODEL}\0{t}".encode()).hexdigest() for t in texts]
        known = {
            key: row[0]
            for key in set(keys)
            if (row := self.db.execute("SELECT vector FROM vectors WHERE key=?", (key,)).fetchone())
        }
        missing = {k: t for k, t in zip(keys, texts, strict=True) if k not in known}
        made = self.embedder.embed_all(list(missing.values()))
        for key, vector in zip(missing, made, strict=True):
            known[key] = vector.tobytes()
            self.db.execute("INSERT INTO vectors VALUES (?, ?)", (key, known[key]))
        self.db.commit()
        return np.stack([np.frombuffer(known[key], dtype=np.float32) for key in keys])


def chunk_texts(db: sqlite3.Connection) -> tuple[list[Hit], list[str]]:
    rows = db.execute(
        "SELECT f.path, c.symbol, c.start_line, c.end_line, c.body FROM chunks c "
        "JOIN files f ON f.id = c.file_id ORDER BY f.path, c.start_line"
    ).fetchall()
    return [Hit(*r[:4]) for r in rows], [f"{r[0]} {r[1]}\n{r[4]}" for r in rows]


def by_similarity(query: np.ndarray, hits: Sequence[Hit], vectors: Vectors) -> list[Hit]:
    return [hits[i] for i in np.argsort(-(vectors @ query), kind="stable")]


def tests_last(hits: Iterable[Hit]) -> list[Hit]:
    hits = list(hits)
    tests = {path for path in {h.path for h in hits} if is_test(path)}
    return [h for h in hits if h.path not in tests] + [h for h in hits if h.path in tests]


def fuse(
    named: Sequence[Hit],
    keyword: Sequence[Hit],
    similar: Sequence[Hit],
    weight: float = EMBEDDING_WEIGHT,
) -> list[Hit]:
    """Weighted reciprocal rank fusion. Symbols the query names stay first, as in BM25."""
    score: dict[Hit, float] = defaultdict(float)
    for ranking, share in ((keyword, 1), (similar, weight)):
        for position, hit in enumerate(ranking, 1):
            score[hit] += share / (RRF_K + position)
    ranked = sorted(score, key=lambda h: -score[h])
    return tests_last(dict.fromkeys([*named, *ranked]))


def rankings(files: Files, query: str, cache: Cache) -> dict[str, list[Hit]]:
    db = sqlite3.connect(":memory:")
    try:
        index.create_tables(db)
        for path in sorted(files):
            index.add_file(db, path, "", "\n".join(files[path]).encode())
        hits, texts = chunk_texts(db)
        keyword = tests_last(search.rank(db, query, tests_last=False))
        named = [h for name in search._names_in(query) for h in search.find_symbol(db, name)]
    finally:
        db.close()
    similar = tests_last(by_similarity(cache.get([QUERY + query])[0], hits, cache.get(texts)))
    return {
        "BM25": keyword,
        "embeddings": similar,
        "hybrid": fuse(named, keyword, similar),
    }


def report(questions: list[dict], scores: dict, rows: list[dict]) -> str:
    names = list(scores)
    everything = range(len(questions))
    text = [
        "# Embedding experiment",
        "",
        f"`{MODEL}` on the {len(questions)} development questions.",
        "Regenerate with `python -m eval.embeddings`.",
        "",
        "Brackets are 95% bootstrap intervals over questions. Every method ranks test files last.",
        "",
    ]
    for label, source in [("All", ""), ("Handwritten", "handwritten"), ("Commits", "commit")]:
        keep = [i for i in everything if source in ("", questions[i]["source"])]
        text += [f"## {label} ({len(keep)} questions)", "", table(scores, names, keep), ""]
        text += ["Gain over BM25:", "", table(scores, names[1:], keep, "BM25"), ""]
    text += [
        "## What happened to each kind of miss (4,000 tokens)",
        "",
        "Reasons come from `eval/miss_labels.json`. The first row is what BM25 already found.",
        "",
        f"| Under BM25 | Answers | {' | '.join(f'Found by {n}' for n in names[1:])} |",
        "|---|---|---|---|",
    ]
    for reason in (None, "vocabulary", "ranking", "not described"):
        kind = [r for r in rows if r["reason"] == reason]
        found = " | ".join(str(sum(r["found"][n] for r in kind)) for n in names[1:])
        text.append(f"| {f'missed: {reason}' if reason else 'found'} | {len(kind)} | {found} |")
    return "\n".join([*text, ""])


def evaluate(questions: Sequence[dict], cache: Cache) -> tuple[dict, list[dict]]:
    """Score every method on every question, and record what happened to each answer."""
    scores: dict[str, dict[str, list[float]]] = {}
    rows = []
    for question in questions:
        files, answers = open_question(question)
        found: dict[str, list[bool]] = {}
        places: dict[str, list[int]] = {}
        for name, ranked in rankings(files, question["query"], cache).items():
            ranges = [Range(h.path, h.start, h.end) for h in ranked]
            values = scores.setdefault(name, {metric: [] for metric in METRICS})
            for budget in BUDGETS:
                shown = fill(ranges, files, budget)
                values[f"recall@{budget}"].append(recall(answers, shown))
            values["file MRR"].append(file_reciprocal_rank(answers, ranges))
            found[name] = [is_found(a, shown) for a in answers]  # at the largest budget
            places[name] = [
                next(
                    (
                        n
                        for n, r in enumerate(ranges, 1)
                        if r.path == path and f.own_lines & {*range(r.start, r.end + 1)}
                    ),
                    0,
                )
                for path, f in answers
            ]
        for i, (path, function) in enumerate(answers):
            answer = f"{path}::{function.name}"
            rows.append(
                {
                    "id": question["id"],
                    "answer": answer,
                    "found": {name: found[name][i] for name in found},
                    "rank": {name: places[name][i] for name in places},
                }
            )
    return scores, rows


def main() -> None:
    questions = load()
    results = EVAL_DIR / "results"
    misses = json.loads((results / "misses.json").read_text(encoding="utf-8"))
    reasons = {(r["id"], r["answer"]): r["reason"] for r in misses}
    scores, rows = evaluate(questions, Cache(Embedder()))
    rows = [{**r, "reason": reasons[r["id"], r["answer"]]} for r in rows]
    raw = {"questions": [q["id"] for q in questions], "scores": scores, "answers": rows}
    (results / "embeddings.json").write_text(
        json.dumps(raw, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    text = report(questions, scores, rows)
    (results / "embeddings.md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
