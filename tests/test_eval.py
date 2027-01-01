import json
import subprocess
from itertools import pairwise

import numpy as np
import pytest

from codebase_mcp.search import Hit
from codebase_mcp.semantic import by_similarity, fuse
from eval import mine, questions_io
from eval.baselines import Range, grep, rank_bm25, split_windows, terms, windows
from eval.corpus import functions, snapshot
from eval.held_out import passes
from eval.scoring import (
    file_reciprocal_rank,
    fill,
    is_found,
    mean_with_interval,
    perfect_search,
    recall,
)
from eval.tokens import count

SOURCE = """\
import os

class Box:
    @property
    def size(self):
        return 1

    def outer(self):
        x = 1

        def inner():
            return x
        return inner

def last():
    return os.name
"""


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t.test", *args],
            check=True,
            capture_output=True,
        )

    def commit(message, **files):
        for name, text in files.items():
            (tmp_path / f"{name}.py").write_text(text, encoding="utf-8", newline="\n")
        git("add", "-A")
        git("commit", "-q", "-m", message)

    git("init", "-q")
    commit("first", box=SOURCE, test_box=SOURCE)
    return tmp_path, commit


def test_functions_have_qualified_names_and_own_lines():
    found = {f.name: f for f in functions(SOURCE.split("\n"))}
    assert set(found) == {"Box.size", "Box.outer", "Box.outer.inner", "last"}
    assert found["Box.size"].start == 4  # the decorator
    assert found["Box.outer"].own_lines == {8, 9, 13}  # no blank line, no inner()


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("return x\n", "return x + 1\n", ["Box.outer.inner"]),
        ("x = 1\n", "x = 1\n        y = 2\n", ["Box.outer"]),
        ("return 1\n", "return 2\n", ["Box.size"]),
        ("import os\n", "import os\nimport re\n", []),
        ("    return os.name\n", "    return os.name\n\ndef new():\n    pass\n", []),
    ],
)
def test_commit_answers_are_the_edited_functions(repo, old, new, expected):
    path, commit = repo
    changed = SOURCE.replace(old, new)
    assert changed != SOURCE
    commit("edit", box=changed, test_box=changed)
    answers = mine.changed_functions(path, "HEAD")
    assert [f.name for f in answers.get("box.py", [])] == expected
    assert "test_box.py" not in answers


def test_snapshot_reads_the_requested_revision(repo):
    path, commit = repo
    commit("edit", box="x = 'é'\n")
    assert snapshot(path, "HEAD")["box.py"] == ["x = 'é'", ""]
    assert snapshot(path, "HEAD^")["box.py"] == SOURCE.split("\n")


def test_subjects_lose_their_prefix_and_pr_number():
    assert mine.parse_subject("fix(ui): keep words whole (#12)") == ("fix", "keep words whole")
    assert mine.parse_subject("Rename the app") == ("", "Rename the app")


def test_windows_cover_every_line_within_the_limit():
    lines = [f"value_{i} = compute({i})" for i in range(400)]
    cut = split_windows("a.py", lines)
    assert {n for w in cut for n in range(w.start, w.end + 1)} == set(range(1, 401))
    assert all(sum(count(x) for x in lines[w.start - 1 : w.end]) <= 500 for w in cut)
    assert all(b.start <= a.end for a, b in pairwise(cut))


def test_windows_survive_one_huge_line():
    cut = split_windows("a.py", ["x " * 2000, "y", "z"])
    assert cut[0] == Range("a.py", 1, 1)
    assert cut[-1].end == 3


def test_grep_prefers_lines_matching_more_words():
    files = {"a.py": ["one drop"] + [""] * 20, "b.py": [""] * 20 + ["drop_sentence()"]}
    assert [r.path for r in grep(files, "drop sentences")] == ["b.py", "a.py"]


def test_search_finds_split_names_and_ignores_query_syntax():
    files = {"a.py": ["class VerityTarget: pass"], "b.py": ["other = 1"]}
    assert windows(files, 'target? "AND" (x-y) a/b.c *')[0].path == "a.py"
    assert rank_bm25([], files, "?") == []
    assert terms("is the") == []


def test_fill_respects_the_budget_and_never_repeats_a_line():
    files = {"a.py": ["word " * 9] * 50}
    both = [Range("a.py", 1, 30), Range("a.py", 20, 50)]
    assert len(fill(both, files, 10_000)) == 50
    small = fill(both, files, 100)
    assert 0 < sum(count(files[p][n - 1]) for p, n in small) <= 100


def test_found_needs_half_the_function():
    box = next(f for f in functions(SOURCE.split("\n")) if f.name == "Box.size")
    assert is_found(("box.py", box), {("box.py", 4), ("box.py", 5)})
    assert not is_found(("box.py", box), {("box.py", 4)})
    assert not is_found(("box.py", box), {("other.py", 4), ("other.py", 5)})


def test_perfect_search_finds_everything_the_budget_allows():
    files = {"box.py": SOURCE.split("\n")}
    answers = [("box.py", f) for f in functions(files["box.py"])]
    ranked = perfect_search(answers, files)
    assert recall(answers, fill(ranked, files, 10_000)) == 1
    assert 0 < recall(answers, fill(ranked, files, 30)) < 1


def test_file_rank_counts_each_file_once():
    box = functions(SOURCE.split("\n"))[0]
    ranked = [Range("a.py", 1, 2), Range("a.py", 5, 6), Range("box.py", 1, 2)]
    assert file_reciprocal_rank([("box.py", box)], ranked) == 0.5
    assert file_reciprocal_rank([("none.py", box)], ranked) == 0


def test_interval_contains_the_mean():
    mean, low, high = mean_with_interval([0, 1, 0, 1, 1, 0, 1, 1])
    assert low < mean < high


@pytest.fixture
def question_folder(tmp_path):
    commits = [
        {"id": f"c{i}", "source": "commit", "repo": "r", "rev": "1", "query": "q", "answers": []}
        | {"split": "reserved" if i < 15 else "dev"}
        for i in range(30)
    ]
    written = [
        {"id": f"h{i}", "repo": "r", "query": "q", "answers": ["a.py::f"]} for i in range(10)
    ]
    (tmp_path / "commits.json").write_text(json.dumps(commits), encoding="utf-8")
    (tmp_path / "handwritten.json").write_text(
        json.dumps({"revisions": {"r": "2"}, "questions": written}), encoding="utf-8"
    )
    return tmp_path


def test_lock_never_holds_out_a_question_already_benchmarked(question_folder):
    questions_io.lock(question_folder)
    held_out = {q["id"] for q in questions_io.load(held_out=True, folder=question_folder)}
    dev = {q["id"] for q in questions_io.load(folder=question_folder)}
    assert len(held_out) == 20
    assert len(dev) == 20
    assert not held_out & dev
    assert not held_out & {f"c{i}" for i in range(15, 30)}


def test_locked_questions_cannot_be_redrawn_or_edited(question_folder):
    questions_io.lock(question_folder)
    with pytest.raises(FileExistsError):
        questions_io.lock(question_folder)
    path = question_folder / "commits.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"q"', '"easier"'), encoding="utf-8")
    with pytest.raises(ValueError, match="changed after"):
        questions_io.load(folder=question_folder)


def test_fusion_keeps_named_symbols_first_and_tests_last():
    a, b, c, t = (Hit(path, "f", 1, 2) for path in ("a.py", "b.py", "c.py", "tests/t.py"))
    assert fuse([], [a, b, t], [b, c, t]) == [b, c, a, t]
    assert fuse([a], [a, b, t], [b, c, t]) == [a, b, c, t]


def test_the_best_embedding_match_beats_weak_ones_found_by_both_searches():
    best, *unrelated = (Hit(f"{n}.py", "f", 1, 2) for n in range(150))
    both = [Hit(f"both{n}.py", "f", 1, 2) for n in range(10)]
    similar = [best, *unrelated, *both]
    assert fuse([], both, similar, weight=1).index(best) == 10  # buried by plain RRF
    assert fuse([], both, similar)[0] == best


def test_similarity_ranks_the_closest_vector_first():
    a, b = Hit("a.py", "f", 1, 2), Hit("b.py", "f", 1, 2)
    assert by_similarity(np.array([0.0, 1.0]), [a, b], np.array([[1.0, 0.0], [0.6, 0.8]])) == [b, a]


def test_second_lock_adds_held_out_questions_and_guards_them(question_folder):
    questions_io.lock(question_folder)
    development = questions_io.load(folder=question_folder)
    first = {q["id"] for q in questions_io.load(held_out=True, folder=question_folder)}
    path = question_folder / "handwritten_2.json"
    extra = json.loads((question_folder / "handwritten.json").read_text(encoding="utf-8"))
    extra["questions"] = [{**extra["questions"][0], "id": "new"}]
    path.write_text(json.dumps(extra), encoding="utf-8")
    questions_io.lock_second(question_folder)
    held_out = {q["id"] for q in questions_io.load(held_out=True, folder=question_folder)}
    assert held_out == first | {"new"}
    assert questions_io.load(folder=question_folder) == development
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="changed"):
        questions_io.load(folder=question_folder)


def test_keep_rule_needs_both_the_size_and_the_certainty():
    assert passes([0.1] * 50)
    assert not passes([0.04] * 50)  # certain but small
    assert not passes([1.0] * 10 + [-1.0] * 7 + [0.0] * 33)  # large enough but uncertain
