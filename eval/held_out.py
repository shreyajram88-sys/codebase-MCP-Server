"""The one-time held-out evaluation. Refuses to run again once its results exist.

    python -m eval.held_out

Fixed before the first run:

- Methods: BM25, embeddings alone, and the hybrid with EMBEDDING_WEIGHT, exactly as developed.
- Keep rule: the hybrid's recall at 4,000 tokens beats BM25 by at least 5 points, and the 95%
  interval of that difference excludes zero, over all 50 questions.
- Everything else in the report, including other budgets and subsets, is secondary.
"""

import json
import sys
from collections.abc import Sequence

from codebase_mcp.semantic import EMBEDDING_WEIGHT, MODEL
from eval.benchmark import BUDGETS, table
from eval.corpus import EVAL_DIR
from eval.embeddings import Cache, Embedder, evaluate
from eval.questions_io import QUESTIONS, load
from eval.scoring import mean_with_interval

RESULT = EVAL_DIR / "results" / "held_out.json"
PRIMARY_BUDGET = 4000
MINIMUM_GAIN = 0.05


def differences(scores: dict, method: str, budget: int) -> list[float]:
    metric = f"recall@{budget}"
    return [a - b for a, b in zip(scores[method][metric], scores["BM25"][metric], strict=True)]


def passes(gains: Sequence[float]) -> bool:
    mean, low, _ = mean_with_interval(gains)
    return mean >= MINIMUM_GAIN and low > 0


def report(questions: list[dict], scores: dict) -> str:
    verdict = "PASS" if passes(differences(scores, "hybrid", PRIMARY_BUDGET)) else "FAIL"
    text = [
        "# Held-out evaluation",
        "",
        f"`{MODEL}`, embedding weight {EMBEDDING_WEIGHT}, on {len(questions)} held-out questions.",
        "Run once with `python -m eval.held_out`, which refuses to run again.",
        "Brackets are 95% bootstrap intervals over questions. Every method ranks test files last.",
        "",
        f"**Keep rule: {verdict}.** Set before the run: the hybrid must gain at least 5 points",
        f"over BM25 at {PRIMARY_BUDGET:,} tokens, with an interval that excludes zero.",
        "",
        "| Gain over BM25 | Budget | Gain | Better / worse / same | Meets the rule |",
        "|---|---|---|---|---|",
    ]
    for method in ("hybrid", "embeddings"):
        for budget in BUDGETS:
            gains = differences(scores, method, budget)
            mean, low, high = mean_with_interval(gains)
            better, worse = sum(g > 0 for g in gains), sum(g < 0 for g in gains)
            primary = " (primary)" if (method, budget) == ("hybrid", PRIMARY_BUDGET) else ""
            text.append(
                f"| {method} | {budget:,}{primary} | {mean:+.3f} ({low:+.3f} to {high:+.3f}) "
                f"| {better} / {worse} / {len(gains) - better - worse} "
                f"| {'yes' if passes(gains) else 'no'} |"
            )
    second = set(json.loads((QUESTIONS / "lock_2.json").read_text(encoding="utf-8"))["held_out"])
    groups = {
        "All": lambda q: True,
        "First lock: before any embedding result": lambda q: q["id"] not in second,
        "Second lock: after the development results": lambda q: q["id"] in second,
        "Handwritten": lambda q: q["source"] == "handwritten",
        "Commits": lambda q: q["source"] != "handwritten",
    }
    for label, belongs in groups.items():
        keep = [i for i, q in enumerate(questions) if belongs(q)]
        text += ["", f"## {label} ({len(keep)} questions)", "", table(scores, list(scores), keep)]
        text += ["", "Gain over BM25:", "", table(scores, list(scores)[1:], keep, "BM25")]
    return "\n".join([*text, ""])


def main() -> None:
    if RESULT.exists():
        sys.exit(f"Already run once: see {RESULT.name}.")
    questions = load(held_out=True)
    scores, rows = evaluate(questions, Cache(Embedder()))
    raw = {"questions": [q["id"] for q in questions], "scores": scores, "answers": rows}
    with RESULT.open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(raw, indent=1) + "\n")
    text = report(questions, scores)
    RESULT.with_suffix(".md").write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
