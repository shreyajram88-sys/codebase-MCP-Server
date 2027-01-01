"""Run every method on the questions and write the results table.

python -m eval.benchmark
"""

import json
import sys

from eval.baselines import METHODS
from eval.corpus import EVAL_DIR, functions, repo_path, snapshot
from eval.scoring import file_reciprocal_rank, fill, mean_with_interval, perfect_search, recall

BUDGETS = (1000, 2000, 4000)
CEILING = "perfect search"


def load_questions() -> list[dict]:
    """Development questions only. Reserved ones stay unseen until the held-out set is locked."""
    text = (EVAL_DIR / "questions" / "commits.json").read_text(encoding="utf-8")
    return [q for q in json.loads(text) if q["split"] == "dev"]


def resolve_answers(question: dict, files: dict[str, list[str]]) -> list:
    answers = []
    for wanted in question["answers"]:
        key = (wanted["symbol"], wanted["start"], wanted["end"])
        match = [f for f in functions(files[wanted["path"]]) if (f.name, f.start, f.end) == key]
        if len(match) != 1:
            raise ValueError(f"{question['id']}: {wanted['path']}:{wanted['symbol']} not found")
        answers.append((wanted["path"], match[0]))
    return answers


def evaluate(questions: list[dict]) -> dict[str, dict[str, list[float]]]:
    """Return {method: {metric: [one score per question]}}."""
    metrics = [f"recall@{b}" for b in BUDGETS] + ["file MRR"]
    scores = {method: {metric: [] for metric in metrics} for method in [*METHODS, CEILING]}
    for question in questions:
        files = snapshot(repo_path(question["repo"]), question["rev"])
        answers = resolve_answers(question, files)
        rankings = {m: search(files, question["query"]) for m, search in METHODS.items()}
        rankings[CEILING] = perfect_search(answers, files)
        for method, ranked in rankings.items():
            for budget in BUDGETS:
                shown = fill(ranked, files, budget)
                scores[method][f"recall@{budget}"].append(recall(answers, shown))
            scores[method]["file MRR"].append(file_reciprocal_rank(answers, ranked))
    return scores


def table(scores: dict[str, dict[str, list[float]]]) -> str:
    metrics = list(next(iter(scores.values())))
    rows = ["| Method | " + " | ".join(metrics) + " |", "|---" * (len(metrics) + 1) + "|"]

    def cells(columns):
        return " | ".join("{:.2f} ({:.2f} to {:.2f})".format(*c) for c in columns)

    for method, by_metric in scores.items():
        rows.append(f"| {method} | {cells(mean_with_interval(by_metric[m]) for m in metrics)} |")
    first, *others = METHODS
    for other in others:
        gaps = [
            mean_with_interval(
                [b - a for a, b in zip(scores[first][m], scores[other][m], strict=True)]
            )
            for m in metrics
        ]
        rows.append(f"| *{other} minus {first}* | {cells(gaps)} |")
    return "\n".join(rows)


def main() -> None:
    questions = load_questions()
    scores = evaluate(questions)
    repos = sorted({q["repo"] for q in questions})
    report = [
        "# Baseline results",
        "",
        "Provisional: development questions mined from commits only.",
        "Regenerate with `python -m eval.benchmark`.",
        "",
    ]
    for label, wanted in [("All", repos), *((r, [r]) for r in repos)]:
        keep = [i for i, q in enumerate(questions) if q["repo"] in wanted]
        part = {
            m: {k: [v[i] for i in keep] for k, v in by_metric.items()}
            for m, by_metric in scores.items()
        }
        report += [f"## {label} ({len(keep)} questions)", "", table(part), ""]
    report.append("Brackets are 95% bootstrap intervals over questions.")
    text = "\n".join(report) + "\n"
    results = EVAL_DIR / "results"
    (results / "baselines.md").write_text(text, encoding="utf-8", newline="\n")
    raw = {"questions": [q["id"] for q in questions], "scores": scores}
    (results / "baselines.json").write_text(
        json.dumps(raw, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
