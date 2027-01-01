"""Turn commits into questions: the subject asks, the functions it changed answer.

The selection rule is documented in eval/README.md. It was fixed before any
search method was run. Do not adjust it to improve a result.
"""

import json
import random
import re
import sys
from pathlib import Path

from codebase_mcp.text import is_test
from eval.corpus import EVAL_DIR, Function, functions, git, repo_path, snapshot

SKIPPED_TYPES = {"docs", "test", "chore", "style", "ci", "build"}
MIN_WORDS = 4
MAX_ANSWERS = 10
RESERVED_FRACTION = 1 / 3
SEED = 20270101

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")


def parse_subject(subject: str) -> tuple[str, str]:
    """Split "fix(ui): keep words whole (#12)" into ("fix", "keep words whole")."""
    subject = re.sub(r"\s*\(#\d+\)$", "", subject.strip())
    match = re.match(r"^(\w+)(?:\([^)]*\))?!?:\s*(.+)$", subject)
    return (match[1].lower(), match[2]) if match else ("", subject)


def changed_functions(repo: Path, rev: str) -> dict[str, list[Function]]:
    """Return the non-test functions, as they stood in the parent, that a commit edited."""
    diff = git(repo, "diff", "-U0", "-M", "--no-color", "--no-ext-diff", f"{rev}^", rev, "--")
    touched: dict[str, list[tuple[int, int]]] = {}
    path = None
    in_hunks = False
    for line in diff.decode("utf-8", "replace").split("\n"):
        if line.startswith("diff --git "):
            path, in_hunks = None, False
        elif not in_hunks and line.startswith("--- a/"):
            path = line[6:].rstrip("\t\r")
        elif hunk := HUNK.match(line):
            in_hunks = True
            if path and path.endswith(".py") and not is_test(path):
                touched.setdefault(path, []).append((int(hunk[1]), int(hunk[2] or 1)))
    if not touched:
        return {}

    parent = snapshot(repo, f"{rev}^")
    answers = {}
    for path, hunks in touched.items():
        if path not in parent:
            continue
        edited = [
            f
            for f in functions(parent[path])
            if any(edits(f, start, count) for start, count in hunks)
        ]
        if edited:
            answers[path] = edited
    return answers


def edits(function: Function, start: int, count: int) -> bool:
    if count:
        return not function.own_lines.isdisjoint(range(start, start + count))
    # A pure insertion after line `start` belongs to the function around both neighbours.
    return start in function.own_lines and start < function.end


def rejection(kind: str, query: str, answers: int) -> str | None:
    if kind in SKIPPED_TYPES:
        return f"type is {kind}"
    if re.match(r"phase \d", query, re.IGNORECASE):
        return "names a project phase, not a behaviour"
    if len(query.split()) < MIN_WORDS:
        return f"fewer than {MIN_WORDS} words"
    if not answers:
        return "changes no existing non-test function"
    if answers > MAX_ANSWERS:
        return f"changes more than {MAX_ANSWERS} functions ({answers})"
    return None


def mine(name: str) -> tuple[list[dict], list[dict]]:
    repo = repo_path(name)
    log = git(repo, "log", "--reverse", "--no-merges", "--min-parents=1", "--format=%H%x09%s")
    questions, rejected = [], []
    for row in log.decode("utf-8").splitlines():
        rev, subject = row.split("\t", 1)
        kind, query = parse_subject(subject)
        answers = changed_functions(repo, rev)
        reason = rejection(kind, query, sum(map(len, answers.values())))
        if reason:
            rejected.append({"commit": rev[:10], "subject": subject, "reason": reason})
            continue
        parent = git(repo, "rev-parse", f"{rev}^").decode().strip()
        questions.append(
            {
                "id": f"{name}-{rev[:7]}",
                "source": "commit",
                "repo": name,
                "rev": parent,
                "query": query,
                "answers": [
                    {"path": p, "symbol": f.name, "start": f.start, "end": f.end}
                    for p, fs in sorted(answers.items())
                    for f in fs
                ],
            }
        )
    return questions, rejected


def reserve(questions: list[dict]) -> None:
    """Set aside a random third, so nobody sees results on possible held-out questions."""
    ids = sorted(q["id"] for q in questions)
    chosen = set(random.Random(SEED).sample(ids, round(len(ids) * RESERVED_FRACTION)))
    for question in questions:
        question["split"] = "reserved" if question["id"] in chosen else "dev"


def main() -> None:
    questions, rejected = [], []
    for name in sys.argv[1:] or ["verity-rag"]:
        kept, dropped = mine(name)
        questions += kept
        rejected += dropped
        sys.stderr.write(f"{name}: kept {len(kept)}, rejected {len(dropped)}\n")
    reserve(questions)
    for filename, rows in (("commits.json", questions), ("commits.rejected.json", rejected)):
        text = json.dumps(rows, indent=2, ensure_ascii=False) + "\n"
        (EVAL_DIR / "questions" / filename).write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
