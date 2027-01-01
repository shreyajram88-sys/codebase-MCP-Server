import os
import random
import shutil
import subprocess
import sys
import threading

import pytest

from codebase_mcp import index as index_module
from codebase_mcp.index import Index, IndexingError
from tests.random_code import random_source

SEQUENCES = 200
GROUPS = 20


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def root(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    return path


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())


def contents(index):
    """Everything in the index except row ids, which depend on the order of edits."""
    with index.connect() as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('integrity-check')")
        assert (
            db.execute("SELECT rowid FROM chunks_fts ORDER BY rowid").fetchall()
            == db.execute("SELECT id FROM chunks ORDER BY id").fetchall()
        )
        return {
            "files": db.execute("SELECT path, sha256 FROM files ORDER BY path").fetchall(),
            "chunks": db.execute(
                "SELECT f.path, c.symbol, c.start_line, c.end_line, c.body, t.body FROM chunks c "
                "JOIN files f ON f.id = c.file_id JOIN chunks_fts t ON t.rowid = c.id "
                "ORDER BY f.path, c.start_line"
            ).fetchall(),
            "symbols": db.execute(
                "SELECT f.path, name, qualified, kind, start_line, end_line, signature, docstring "
                "FROM symbols s JOIN files f ON f.id = s.file_id "
                "ORDER BY f.path, start_line, end_line, qualified"
            ).fetchall(),
        }


def assert_matches_rebuild(index, scratch):
    scratch.mkdir(exist_ok=True)
    fresh = Index(index.root, scratch / "fresh.db")
    fresh.database.unlink(missing_ok=True)
    fresh.refresh()
    assert contents(index) == contents(fresh)


def random_edit(root, rng):
    names = [f"{folder}{stem}.py" for folder in ("", "pkg/", "pkg/sub/") for stem in "abcd"]
    present = [n for n in names if (root / n).is_file()]
    kind = rng.choice(
        ["write", "write", "edit", "edit", "sneaky", "rename", "delete", "folder", "ignore", "add"]
    )
    if kind == "write" or not present:
        write(root, rng.choice(names), random_source(rng))
        return
    path = root / rng.choice(present)
    if kind == "edit":
        lines = path.read_bytes().decode().split("\n")
        at = rng.randint(0, len(lines))
        lines[at : at + rng.randint(0, 5)] = random_source(rng).split("\n")[: rng.randint(0, 5)]
        path.write_bytes("\n".join(lines).encode())
    elif kind == "sneaky":  # same size and same modified time, but different content
        before = path.stat()
        data = path.read_bytes()
        path.write_bytes(data.translate(bytes.maketrans(b"0123456789", b"1234567890")))
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        assert path.stat().st_size == before.st_size
    elif kind == "rename":
        target = root / rng.choice(names)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(path, target)
    elif kind == "delete":
        path.unlink()
    elif kind == "folder":
        shutil.rmtree(root / "pkg", ignore_errors=True)
    elif kind == "ignore":
        write(root, ".gitignore", rng.choice(["", "a.py\n", "pkg/sub/\n", "pkg/\n!pkg/b.py\n"]))
    elif kind == "add":
        git(root, "add", "-A")


@pytest.mark.parametrize("group", range(GROUPS))
def test_random_edits_match_a_full_rebuild(root, tmp_path, group):
    """Together the groups run 200 sequences. Each starts from the last one's index."""
    index = Index(root, tmp_path / "index.db")
    for sequence in range(group, SEQUENCES, GROUPS):
        rng = random.Random(sequence)
        for _ in range(rng.randint(1, 4)):
            for _ in range(rng.randint(1, 4)):
                random_edit(root, rng)
            index.refresh()
        assert_matches_rebuild(index, tmp_path / "scratch")


def test_report_counts_what_changed(root, tmp_path):
    index = Index(root, tmp_path / "index.db")
    for name in ("a.py", "b.py", "c.py"):
        write(root, name, f"def {name[0]}(): pass\n")
    first = index.refresh()
    assert (first.files, first.added, first.changed, first.removed) == (3, 3, 0, 0)
    write(root, "a.py", "def other(): pass\n")
    (root / "b.py").unlink()
    write(root, "d.py", "x = 1\n")
    second = index.refresh()
    assert (second.files, second.added, second.changed, second.removed) == (3, 1, 1, 1)
    third = index.refresh()
    assert (third.added, third.changed, third.removed) == (0, 0, 0)


KILLED_MID_INDEX = """
import sys, time
from pathlib import Path
from codebase_mcp import chunker
from codebase_mcp.index import Index

real, calls = chunker.parse, 0
def parse(source):
    global calls
    calls += 1
    if calls > int(sys.argv[3]):
        sys.stdout.write("ready\\n"); sys.stdout.flush()
        time.sleep(60)
    return real(source)
chunker.parse = parse
Index(Path(sys.argv[1]), Path(sys.argv[2])).refresh()
"""


@pytest.mark.parametrize("files_done", [0, 1, 7])
@pytest.mark.parametrize("existing", [False, True], ids=["first-index", "update"])
def test_killed_process_leaves_a_usable_index(root, tmp_path, files_done, existing):
    index = Index(root, tmp_path / "index.db")
    rng = random.Random(1)
    for i in range(10):
        write(root, f"m{i}.py", random_source(rng))
    before = None
    if existing:
        index.refresh()
        before = contents(index)
        for i in range(10):
            write(root, f"m{i}.py", random_source(rng) + f"\nedited = {i}\n")

    args = [sys.executable, "-c", KILLED_MID_INDEX, root, index.database, files_done]
    process = subprocess.Popen([str(a) for a in args], stdout=subprocess.PIPE)
    try:
        assert process.stdout.readline().strip() == b"ready"
    finally:
        process.kill()
        process.wait()
        process.stdout.close()

    if existing:
        assert contents(index) == before  # nothing half-written is visible
    index.refresh()
    assert_matches_rebuild(index, tmp_path / "scratch")


def test_refreshes_at_the_same_moment_agree(root, tmp_path):
    index = Index(root, tmp_path / "index.db")
    errors = []

    def work(seed):
        try:
            for i in range(5):
                write(root, f"t{seed}.py", f"def f{i}(): return {seed}\n")
                index.refresh()
                with index.connect() as db:
                    query = "SELECT name FROM symbols JOIN files f ON f.id = file_id WHERE path = ?"
                    assert db.execute(query, (f"t{seed}.py",)).fetchall() == [(f"f{i}",)]
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert_matches_rebuild(index, tmp_path / "scratch")


def test_first_opening_at_the_same_moment(tmp_path):
    def open_new(path, barrier):
        barrier.wait()
        try:
            index_module._open(path).close()
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    errors = []
    for attempt in range(100):
        barrier = threading.Barrier(6)
        args = (tmp_path / f"{attempt}.db", barrier)
        threads = [threading.Thread(target=open_new, args=args) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    assert errors == []


def test_new_indexing_code_forces_a_rebuild(root, tmp_path, monkeypatch):
    index = Index(root, tmp_path / "index.db")
    write(root, "a.py", "def a(): pass\n")
    index.refresh()
    monkeypatch.setattr(index_module, "_fingerprint", lambda: "new version")
    assert index.refresh().added == 1
    assert index.refresh().added == 0


def test_folder_without_git_gives_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(IndexingError, match="not a git repository"):
        Index(plain, tmp_path / "index.db").refresh()


def test_default_database_is_outside_the_repository(root):
    assert not index_module.default_database(root).is_relative_to(root)
