"""Score ranked line ranges at a fixed token budget."""

import random
from collections.abc import Sequence

from eval.baselines import Files, Range
from eval.corpus import Function
from eval.tokens import count

ENOUGH_LINES = 40
RESAMPLES = 10_000

Answer = tuple[str, Function]
Lines = set[tuple[str, int]]


def fill(ranked: Sequence[Range], files: Files, budget: int) -> Lines:
    """Return the (path, line) pairs that fit, paying for a header on every range."""
    shown: Lines = set()
    spent = 0
    for item in ranked:
        fresh = [n for n in range(item.start, item.end + 1) if (item.path, n) not in shown]
        if not fresh:
            continue
        spent += count(f"{item.path}:{item.start}-{item.end}")
        for number in fresh:
            spent += count(files[item.path][number - 1])
            if spent > budget:
                return shown
            shown.add((item.path, number))
    return shown


def lines_needed(function: Function) -> int:
    """Half of the function's own lines, or 40 of them, whichever is fewer."""
    return min((len(function.own_lines) + 1) // 2, ENOUGH_LINES)


def is_found(answer: Answer, shown: Lines) -> bool:
    path, function = answer
    seen = sum((path, n) in shown for n in function.own_lines)
    return seen >= lines_needed(function)


def recall(answers: Sequence[Answer], shown: Lines) -> float:
    return sum(is_found(a, shown) for a in answers) / len(answers)


def perfect_search(answers: Sequence[Answer], files: Files) -> list[Range]:
    """Exactly the right functions, shortest first: what a flawless search would return."""

    def cost(item: Range) -> int:
        return sum(count(line) for line in files[item.path][item.start - 1 : item.end])

    return sorted((Range(path, f.start, f.end) for path, f in answers), key=cost)


def file_reciprocal_rank(answers: Sequence[Answer], ranked: Sequence[Range]) -> float:
    """1 / position of the first correct file. Files, because range sizes differ by method."""
    wanted = {path for path, _ in answers}
    for position, path in enumerate(dict.fromkeys(r.path for r in ranked), 1):
        if path in wanted:
            return 1 / position
    return 0.0


def mean_with_interval(values: Sequence[float]) -> tuple[float, float, float]:
    """Mean and 95% percentile bootstrap interval, resampling questions."""
    rng = random.Random(0)
    size = len(values)
    means = sorted(sum(rng.choices(values, k=size)) / size for _ in range(RESAMPLES))
    return sum(values) / size, means[int(RESAMPLES * 0.025)], means[int(RESAMPLES * 0.975) - 1]
