"""Check that every handwritten answer names exactly one real function. Runs no search.

python -m eval.check_handwritten
"""

import json
import sys
from collections import Counter

from eval.corpus import EVAL_DIR, functions, repo_path, snapshot

KINDS = {"behaviour", "bug", "change", "symbol"}


def problems(draft: dict) -> list[str]:
    files = {repo: snapshot(repo_path(repo), rev) for repo, rev in draft["revisions"].items()}
    found = []
    for name, uses in Counter(q["id"] for q in draft["questions"]).items():
        if uses > 1:
            found.append(f"{name}: id used {uses} times")
    for question in draft["questions"]:
        if question["kind"] not in KINDS:
            found.append(f"{question['id']}: unknown kind {question['kind']}")
        if not question["answers"]:
            found.append(f"{question['id']}: no answers")
        for answer in question["answers"]:
            path, symbol = answer.split("::")
            lines = files[question["repo"]].get(path)
            matches = [f for f in functions(lines) if f.name == symbol] if lines else []
            if len(matches) != 1:
                found.append(f"{question['id']}: {answer} matches {len(matches)} functions")
    return found


def main() -> int:
    path = EVAL_DIR / "questions" / "handwritten.draft.json"
    draft = json.loads(path.read_text(encoding="utf-8"))
    found = problems(draft)
    kinds = dict(Counter(q["kind"] for q in draft["questions"]))
    sys.stdout.write("\n".join([*found, f"{len(draft['questions'])} questions {kinds}"]) + "\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
