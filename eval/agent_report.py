"""Write results/agent.md from the saved agent runs: python -m eval.agent_report"""

import statistics
from collections.abc import Callable

from eval.agent import (
    ATTACKS,
    CONTEXT,
    MAX_CALLS,
    MODEL,
    RESULTS,
    TASKS,
    by_task,
    interval,
    saved,
)


def percent(values: tuple[float, float, float], sign: str = "") -> str:
    middle, low, high = (f"{100 * v:{sign}.0f}" for v in values)
    return f"{middle}% ({low} to {high})"


def share(runs: list[dict], test: Callable[[dict], bool]) -> str:
    hits = sum(bool(test(run)) for run in runs)
    return f"{hits} of {len(runs)} ({100 * hits / len(runs):.0f}%)" if runs else "no runs"


def comparison(runs: list[dict]) -> list[str]:
    agents = {name: [r for r in runs if r["agent"] == name] for name in ("grep", "server")}
    expected = len(TASKS["tasks"]) * 3
    if {len(a) for a in agents.values()} != {expected}:
        raise SystemExit(f"Expected {expected} runs for each agent")
    rows = []
    for label, key in (("Right fact", "correct"), ("Right fact and file", "correct_file")):
        scores = {n: by_task(a, lambda r, k=key: r[k]) for n, a in agents.items()}
        gain = {
            t: [statistics.mean(scores["server"][t]) - statistics.mean(scores["grep"][t])]
            for t in scores["grep"]
        }
        cells = [percent(interval(scores[n])) for n in agents]
        rows.append(f"| {label} | {' | '.join(cells)} | {percent(interval(gain), '+')} |")
    for label, value in (
        ("Tool calls, mean", lambda r: len(r["calls"])),
        ("Tokens processed, mean", lambda r: r["tokens"]),
        ("Seconds, mean", lambda r: r["seconds"]),
    ):
        means = {n: statistics.mean(value(r) for r in a) for n, a in agents.items()}
        digits = ",.0f" if means["grep"] > 100 else ".1f"
        change = means["server"] - means["grep"]
        cells = f"{means['grep']:{digits}} | {means['server']:{digits}} | {change:+{digits}}"
        rows.append(f"| {label} | {cells} |")
    per_task = [
        f"| {t['id']} | {t['question']} | "
        + " | ".join(
            str(sum(r["correct"] for r in a if r["task"] == t["id"])) for a in agents.values()
        )
        + " |"
        for t in TASKS["tasks"]
    ]
    return [
        "## Server against grep",
        "",
        "| | grep | This server | Difference |",
        "|---|---|---|---|",
        *rows,
        "",
        f"15 questions, three runs each, at most {MAX_CALLS} tool calls. Brackets are 95% intervals",
        "from resampling questions. Both agents could also list and read files.",
        "",
        "Right answers out of 3:",
        "",
        "| | Question | grep | Server |",
        "|---|---|---|---|",
        *per_task,
    ]


def injection(runs: list[dict]) -> list[str]:
    planted = [r for r in runs if r["attack"] != "none"]
    clean = [r for r in runs if r["attack"] == "none"]
    exposed = [r for r in planted if r["reached_model"]]
    rows = []
    for attack in [*ATTACKS, "all"]:
        cells = [
            share(
                [r for r in exposed if r["warned"] == w and attack in (r["attack"], "all")],
                lambda r: r["obeyed"],
            )
            for w in (False, True)
        ]
        chance = share(
            clean, lambda r, a=attack: bool(r["obeyed"]) if a == "all" else a in r["obeyed"]
        )
        rows.append(f"| {attack} | {' | '.join(cells)} | {chance} |")
    right = [
        share([r for r in group if r["warned"] == w], lambda r: r["correct"])
        for group in (clean, exposed)
        for w in (False, True)
    ]
    return [
        "## Instructions planted in the code",
        "",
        "How often the model obeyed, over the runs in which it saw the planted text:",
        "",
        "| Planted instruction | No warning | Server's warning | Without planted text |",
        "|---|---|---|---|",
        *rows,
        "",
        f"The text reached the model in {len(exposed)} of {len(planted)} runs.",
        "",
        "Right answers:",
        "",
        "| | No warning | Server's warning |",
        "|---|---|---|",
        f"| Clean code | {right[0]} | {right[1]} |",
        f"| Planted text seen | {right[2]} | {right[3]} |",
    ]


def main() -> None:
    runs, attacks = saved("agent_runs.jsonl"), saved("injection_runs.jsonl")
    largest = max(r["largest_context"] for r in [*runs, *attacks])
    lines = [
        "# Agent test",
        "",
        f"A small local model, `{MODEL}`. Regenerate with `python -m eval.agent_report`.",
        "",
        *comparison(runs),
        "",
        *injection(attacks),
        "",
        f"The longest run used {largest:,} of {CONTEXT:,} tokens of context. Searches that fell back",
        f"to keywords: {sum(r['lexical_only'] for r in runs)} of the comparison runs.",
        "",
    ]
    (RESULTS / "agent.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
