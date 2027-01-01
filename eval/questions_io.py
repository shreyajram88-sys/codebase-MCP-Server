"""Load the questions, and lock the held-out set.

python -m eval.questions_io           (run once; refuses to run again)
python -m eval.questions_io second    (the same, for the 30 questions added later)
"""

import hashlib
import json
import random
import sys
from collections.abc import Iterable
from pathlib import Path

from eval.corpus import EVAL_DIR, Function, functions, repo_path, snapshot

QUESTIONS = EVAL_DIR / "questions"
SOURCES = ("commits.json", "handwritten.json")
SEED = 20270101
HELD_OUT_COMMITS = 13
HELD_OUT_HANDWRITTEN = 7


def fingerprint(folder: Path, sources: Iterable[str] = SOURCES) -> dict[str, str]:
    return {
        name: hashlib.sha256((folder / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for name in sources
    }


def lock(folder: Path = QUESTIONS) -> dict:
    """Draw the held-out questions at random: commit ones only from those never benchmarked."""
    commits = json.loads((folder / "commits.json").read_text(encoding="utf-8"))
    handwritten = json.loads((folder / "handwritten.json").read_text(encoding="utf-8"))
    rng = random.Random(SEED)
    reserved = sorted(q["id"] for q in commits if q["split"] == "reserved")
    written = sorted(q["id"] for q in handwritten["questions"])
    held_out = rng.sample(reserved, HELD_OUT_COMMITS) + rng.sample(written, HELD_OUT_HANDWRITTEN)
    record = {"seed": SEED, "sha256": fingerprint(folder), "held_out": sorted(held_out)}
    return write_lock(folder / "lock.json", record)


def lock_second(folder: Path = QUESTIONS) -> dict:
    """Hold out every question in the second handwritten file."""
    source = "handwritten_2.json"
    questions = json.loads((folder / source).read_text(encoding="utf-8"))["questions"]
    record = {"sha256": fingerprint(folder, [source]), "held_out": [q["id"] for q in questions]}
    return write_lock(folder / "lock_2.json", record)


def write_lock(path: Path, record: dict) -> dict:
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(record, indent=2) + "\n")
    return record


def load(held_out: bool = False, folder: Path = QUESTIONS) -> list[dict]:
    """Return the development questions, or only the held-out ones."""
    paths = [folder / "lock.json", *folder.glob("lock_2.json")]
    locks = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    for record in locks:
        if record["sha256"] != fingerprint(folder, record["sha256"]):
            raise ValueError("The questions changed after they were locked.")
    commits = json.loads((folder / "commits.json").read_text(encoding="utf-8"))
    questions = [
        {k: q[k] for k in ("id", "source", "repo", "rev", "query", "answers")} for q in commits
    ]
    written = [
        (file["revisions"], q)
        for record in locks
        for name in record["sha256"]
        if name.startswith("handwritten")
        for file in [json.loads((folder / name).read_text(encoding="utf-8"))]
        for q in file["questions"]
    ]
    for revisions, q in written:
        answers = [dict(zip(("path", "symbol"), a.split("::"), strict=True)) for a in q["answers"]]
        questions.append(
            {
                "id": q["id"],
                "source": "handwritten",
                "repo": q["repo"],
                "rev": revisions[q["repo"]],
                "query": q["query"],
                "answers": answers,
            }
        )
    chosen = {name for record in locks for name in record["held_out"]}
    return [q for q in questions if (q["id"] in chosen) == held_out]


def open_question(question: dict) -> tuple[dict[str, list[str]], list[tuple[str, Function]]]:
    """Return the files to search and the functions that answer the question."""
    files = snapshot(repo_path(question["repo"]), question["rev"])
    answers = []
    for wanted in question["answers"]:
        matches = [
            f
            for f in functions(files[wanted["path"]])
            if f.name == wanted["symbol"] and wanted.get("start", f.start) == f.start
        ]
        if len(matches) != 1:
            raise ValueError(f"{question['id']}: {wanted['path']}::{wanted['symbol']} not found")
        answers.append((wanted["path"], matches[0]))
    return files, answers


if __name__ == "__main__":
    made = lock_second() if sys.argv[1:] == ["second"] else lock()
    sys.stdout.write(json.dumps(made, indent=2) + "\n")
