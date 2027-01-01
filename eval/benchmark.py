"""Run every method on the development questions and write the results.

python -m eval.benchmark
"""

import json
import sqlite3
import sys
from collections.abc import Callable

from codebase_mcp import index, search
from codebase_mcp.text import is_test
from eval.baselines import Files, Range, grep, windows
from eval.corpus import EVAL_DIR
from eval.questions_io import load, open_question
from eval.scoring import file_reciprocal_rank, fill, mean_with_interval, perfect_search, recall

BUDGETS = (1000, 2000, 4000)
METRICS = [*(f"recall@{b}" for b in BUDGETS), "file MRR"]
TESTS_LAST = ", tests last"
CEILING = "perfect search"

Scores = dict[str, dict[str, list[float]]]


def structured(files: Files, query: str) -> list[Range]:
    """The real search, on an in-memory index of the files."""
    db = sqlite3.connect(":memory:")
    try:
        index.create_tables(db)
        for path in sorted(files):
            index.add_file(db, path, "", "\n".join(files[path]).encode())
        return [Range(h.path, h.start, h.end) for h in search.rank(db, query, tests_last=False)]
    finally:
        db.close()


METHODS: dict[str, Callable[[Files, str], list[Range]]] = {
    "grep": grep,
    "fixed windows": windows,
    "structured search": structured,
}


def evaluate(questions: list[dict]) -> Scores:
    """Return {method: {metric: [one score per question]}}."""
    names = [*METHODS, *(m + TESTS_LAST for m in METHODS), CEILING]
    scores: Scores = {name: {metric: [] for metric in METRICS} for name in names}
    for question in questions:
        files, answers = open_question(question)
        rankings = {name: method(files, question["query"]) for name, method in METHODS.items()}
        for name in METHODS:
            rankings[name + TESTS_LAST] = sorted(rankings[name], key=lambda r: is_test(r.path))
        rankings[CEILING] = perfect_search(answers, files)
        for name, ranked in rankings.items():
            for budget in BUDGETS:
                shown = fill(ranked, files, budget)
                scores[name][f"recall@{budget}"].append(recall(answers, shown))
            scores[name]["file MRR"].append(file_reciprocal_rank(answers, ranked))
    return scores


def table(scores: Scores, names: list[str], keep: list[int], baseline: str | None = None) -> str:
    """Scores for each name or, given a baseline, how much each name beats it by."""
    rows = [f"| Method | {' | '.join(METRICS)} |", "|---" * (len(METRICS) + 1) + "|"]
    for name in names:
        cells = []
        for metric in METRICS:
            values = [scores[name][metric][i] for i in keep]
            if baseline:
                base = [scores[baseline][metric][i] for i in keep]
                values = [v - b for v, b in zip(values, base, strict=True)]
            cells.append("{:.2f} ({:.2f} to {:.2f})".format(*mean_with_interval(values)))
        rows.append(f"| {name} | {' | '.join(cells)} |")
    return "\n".join(rows)


def report(questions: list[dict], scores: Scores) -> str:
    plain = list(METHODS)
    last = [name + TESTS_LAST for name in plain]
    everything = list(range(len(questions)))
    text = [
        "# Search results",
        "",
        "Development questions only. The 20 held-out questions have not been scored.",
        "Regenerate with `python -m eval.benchmark`.",
        "",
        "Brackets are 95% bootstrap intervals over questions. Test files never count as answers,",
        'so "tests last" helps every method partly by design. Compare like with like.',
        "",
    ]
    for label, source in [("All", ""), ("Commits", "commit"), ("Handwritten", "handwritten")]:
        keep = [i for i in everything if source in ("", questions[i]["source"])]
        names = [*plain, *last, CEILING]
        text += [f"## {label} ({len(keep)} questions)", "", table(scores, names, keep), ""]
    for group in (plain, last):
        *baselines, ours = group
        for baseline in baselines:
            text += [f"## {ours}, minus {baseline} (all questions)", ""]
            text += [table(scores, [ours], everything, baseline), ""]
    return "\n".join(text)


def main() -> None:
    questions = load()
    scores = evaluate(questions)
    text = report(questions, scores)
    results = EVAL_DIR / "results"
    (results / "search.md").write_text(text, encoding="utf-8", newline="\n")
    raw = {"questions": [q["id"] for q in questions], "scores": scores}
    (results / "search.json").write_text(
        json.dumps(raw, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
