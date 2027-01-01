import random
import subprocess
from pathlib import Path

import pytest
from mcp import Client

from codebase_mcp import search
from codebase_mcp.index import Index
from codebase_mcp.server import build_server
from eval.tokens import count

PROJECT = Path(__file__).parent.parent
FILES = {
    "app/store.py": (
        "class Store:\n"
        "    def __init__(self):\n"
        "        self.rows = []\n"
        "\n"
        "    def save_row(self, row):\n"
        '        """Write one record to disk."""\n'
        "        self.rows.append(row)\n"
    ),
    "app/net.py": (
        "class HttpClient:\n"
        "    def __init__(self):\n"
        "        self.retries = 3\n"
        "\n"
        "def fetch(url):\n"
        "    return save_row(url)\n"
    ),
    "tests/test_store.py": "def test_save_row():\n    save_row(save_row(save_row(1)))\n",
}


@pytest.fixture
def index(tmp_path):
    root = tmp_path / "repo"
    for name, text in FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    (tmp_path / "secret.py").write_text("def outside(): pass\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    made = Index(root, tmp_path / "index.db")
    made.refresh()
    return made


@pytest.fixture(scope="module")
def own_index(tmp_path_factory):
    """This project's own code, as a realistic repository."""
    made = Index(PROJECT, tmp_path_factory.mktemp("own") / "index.db")
    made.refresh()
    return made


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(index):
    async with Client(build_server(index)) as connected:
        yield connected


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    return result.is_error, result.content[0].text


def test_a_thousand_random_queries_never_crash(own_index):
    rng = random.Random(0)
    alphabet = "ab_ .*:^\"'(){}[]-+/\\?!%\0\n\té中🙂AND OR NOT NEAR"
    syntax = ["AND", "OR", "NOT", "NEAR(", '"', "*", "body:", "a.b", "x-y", "'; DROP TABLE chunks"]
    with own_index.connect() as db:
        for number in range(1000):
            if number % 2:
                query = "".join(rng.choices(alphabet, k=rng.randint(0, 40)))
            else:
                query = " ".join(rng.choices(syntax, k=rng.randint(1, 8)))
            search.render(db, search.rank(db, query), 500)
        search.rank(db, "word " * 50_000)
        search.rank(db, " ".join(f"w{i}" for i in range(50_000)))


def test_every_symbol_name_ranks_its_definition_first(own_index):
    with own_index.connect() as db:
        names = db.execute("SELECT DISTINCT name, qualified FROM symbols").fetchall()
        assert len(names) > 100
        for name, qualified in names:
            assert search.rank(db, name)[0].symbol.split(".")[-1] == name
            # Without the rule that puts test files last, which may prefer a longer name.
            assert search.rank(db, qualified, tests_last=False)[0].symbol == qualified


def test_a_name_inside_a_sentence_ranks_first(index):
    with index.connect() as db:
        assert search.rank(db, "where is save_row defined?")[0].symbol == "Store.save_row"
        assert search.rank(db, "how does HttpClient work")[0].symbol == "HttpClient"


def test_tests_rank_last_unless_asked_for(index):
    with index.connect() as db:
        paths = [hit.path for hit in search.rank(db, "save a row")]
        assert paths[-1] == "tests/test_store.py"
        assert search.rank(db, "test that we save a row")[0].path == "tests/test_store.py"


@pytest.mark.parametrize("budget", [200, 1000, 2000, 8000])
def test_output_stays_within_the_budget(own_index, budget):
    with own_index.connect() as db:
        for query in ("where are files hashed", "parse", "lock the database", "__init__"):
            text = search.render(db, search.rank(db, query), budget)
            assert 0 < sum(count(line) for line in text.split("\n")) <= budget


def test_no_line_of_code_is_shown_twice(index):
    with index.connect() as db:
        text = search.render(db, search.rank(db, "Store save_row record"), 4000)
    assert text.count("self.rows.append(row)") == 1


@pytest.mark.anyio
async def test_search_code_sees_an_edit_made_a_moment_ago(client, index):
    path = index.root / "app" / "net.py"
    path.write_text("def reconnect():\n    return 'zebra'\n", encoding="utf-8")
    failed, text = await call(client, "search_code", query="zebra")
    assert not failed
    assert text == "app/net.py:1-2 reconnect\ndef reconnect():\n    return 'zebra'"


@pytest.mark.anyio
async def test_get_symbol_lists_every_match(client):
    _, text = await call(client, "get_symbol", name="__init__")
    assert text.startswith("2 definitions:\napp/net.py:2 HttpClient.__init__\napp/store.py:2 ")
    _, text = await call(client, "get_symbol", name="Store.__init__")
    assert text.startswith("app/store.py:2-3 Store.__init__\n")
    _, text = await call(client, "get_symbol", name="__init__", path="app\\net.py")
    assert text.startswith("app/net.py:2-3 HttpClient.__init__\n")


@pytest.mark.anyio
async def test_get_file_outline(client, index):
    for path in ("app/store.py", "app\\store.py", str(index.root / "app" / "store.py")):
        failed, text = await call(client, "get_file_outline", path=path)
        assert not failed
        assert text == (
            "class Store  [1-7]\n  def __init__(self)  [2-3]\n  def save_row(self, row)  [5-7]"
        )


@pytest.mark.anyio
@pytest.mark.parametrize("path", ["../secret.py", "app/../../secret.py", "C:/Windows/win.ini", ""])
async def test_files_outside_the_repository_are_refused(client, index, path):
    failed, text = await call(client, "get_file_outline", path=path)
    assert failed
    assert "not an indexed Python file" in text
    failed, _ = await call(client, "get_file_outline", path=str(index.root.parent / "secret.py"))
    assert failed
    _, text = await call(client, "search_code", query="outside")
    assert text == "No matches. Try other words."


@pytest.mark.anyio
async def test_mistakes_get_a_useful_message(client, tmp_path, monkeypatch):
    failed, text = await call(client, "get_symbol", name="nothing_here")
    assert failed
    assert "Try search_code" in text
    failed, _ = await call(client, "search_code", query="x", token_budget=10**9)
    assert failed
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "plain"
    plain.mkdir()
    async with Client(build_server(Index(plain, tmp_path / "plain.db"))) as other:
        failed, text = await call(other, "search_code", query="x")
    assert failed
    assert "not a git repository" in text
