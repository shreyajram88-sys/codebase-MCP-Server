"""Show why keyword search missed each development answer. Uses no model.

python -m eval.misses
"""

import json
import re
import sqlite3
import sys
from collections import defaultdict
from collections.abc import Callable
from statistics import fmean

from codebase_mcp import index, search
from codebase_mcp.text import match_expression
from eval.baselines import Range
from eval.corpus import EVAL_DIR
from eval.questions_io import load, open_question
from eval.scoring import fill, is_found, lines_needed
from eval.tokens import count

BUDGET = 4000
REASONS = ("vocabulary", "ranking", "not described")


def examine(question: dict) -> list[dict]:
    """One row per answer: what it shares with the query and how far down it ranks."""
    files, answers = open_question(question)
    db = sqlite3.connect(":memory:")
    index.create_tables(db)
    for path in sorted(files):
        index.add_file(db, path, "", "\n".join(files[path]).encode())
    ranked = [Range(h.path, h.start, h.end) for h in search.rank(db, question["query"])]
    shown = fill(ranked, files, BUDGET)
    words = re.findall(r'"(\w+)"', match_expression(question["query"]))
    total = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
    spread = {
        w: db.execute(
            "SELECT count(*) FROM chunks_fts WHERE chunks_fts MATCH ?", (f'"{w}"',)
        ).fetchone()[0]
        for w in words
    }
    rows = []
    for path, function in answers:
        inside = [
            r
            for r in ranked
            if r.path == path and function.own_lines & {*range(r.start, r.end + 1)}
        ]
        matched = [
            w
            for w in words
            if db.execute(
                "SELECT 1 FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid "
                "JOIN files f ON f.id = c.file_id WHERE chunks_fts MATCH ? AND f.path = ? "
                "AND c.start_line <= ? AND c.end_line >= ?",
                (f'"{w}"', path, function.end, function.start),
            ).fetchone()
        ]
        earlier = ranked[: ranked.index(inside[0])] if inside else []
        before = sum(count(line) for r in earlier for line in files[r.path][r.start - 1 : r.end])
        rows.append(
            {
                "id": question["id"],
                "query": question["query"],
                "answer": f"{path}::{function.name}",
                "found": is_found((path, function), shown),
                "rank": ranked.index(inside[0]) + 1 if inside else None,
                "tokens_before": before if inside else None,
                "matched": {w: round(spread[w] / total, 3) for w in matched},
                "unmatched": [w for w in words if w not in matched],
                "answer_tokens": sum(count(files[path][n - 1]) for n in function.own_lines),
                "lines_needed": lines_needed(function),
                "lines_shown": sum((path, n) in shown for n in function.own_lines),
            }
        )
    db.close()
    return rows


def upper_bound(rows: list[dict], fixed: Callable[[dict], bool]) -> tuple[float, float]:
    """Mean recall now, and if every missed answer that `fixed` accepts were found."""
    questions = defaultdict(list)
    for row in rows:
        questions[row["id"]].append(row)
    now = [fmean(r["found"] for r in group) for group in questions.values()]
    then = [fmean(r["found"] or fixed(r) for r in group) for group in questions.values()]
    return fmean(now), fmean(then)


def report(rows: list[dict]) -> str:
    missed = [r for r in rows if not r["found"]]
    groups = {
        "All": rows,
        "Commits": [r for r in rows if not r["id"].startswith("hw-")],
        "Handwritten": [r for r in rows if r["id"].startswith("hw-")],
    }
    text = [
        "# Why keyword search missed answers",
        "",
        f"Development questions, {BUDGET:,} tokens. {len(missed)} of {len(rows)} answers were missed.",
        "Regenerate with `python -m eval.misses`.",
        "",
        "The reasons in `eval/miss_labels.json` are one reader's judgement, made after seeing",
        "the results:",
        "",
        "- **vocabulary:** the function does what the question describes, in other words.",
        "- **ranking:** it shares useful words with the question but came too late or was cut off.",
        "- **not described:** the commit changed it, but the question gives no hint of it.",
        "",
        "| Questions | Reason | Missed | Of those, no shared word |",
        "|---|---|---|---|",
    ]
    for name, group in groups.items():
        for reason in REASONS:
            kind = [r for r in group if r["reason"] == reason]
            text.append(
                f"| {name} | {reason} | {len(kind)} | {sum(not r['matched'] for r in kind)} |"
            )
    text += [
        "",
        "## The most that fixing a reason could gain",
        "",
        "Mean recall if every such miss were found and nothing else were lost. Real gains are smaller.",
        "",
        "| Questions | Now | Vocabulary, no shared word | All vocabulary | All ranking |",
        "|---|---|---|---|---|",
    ]
    for name, group in groups.items():
        now, strict = upper_bound(group, lambda r: r["reason"] == "vocabulary" and not r["matched"])
        _, loose = upper_bound(group, lambda r: r["reason"] == "vocabulary")
        _, ranking = upper_bound(group, lambda r: r["reason"] == "ranking")
        text.append(f"| {name} | {now:.2f} | {strict:.2f} | {loose:.2f} | {ranking:.2f} |")
    return "\n".join([*text, ""])


def main() -> None:
    rows = [row for question in load() for row in examine(question)]
    labels = json.loads((EVAL_DIR / "miss_labels.json").read_text(encoding="utf-8"))
    for row in rows:
        row["reason"] = None if row["found"] else labels[row["id"]][row["answer"]]
    results = EVAL_DIR / "results"
    (results / "misses.json").write_text(
        json.dumps(rows, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    text = report(rows)
    (results / "misses.md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
