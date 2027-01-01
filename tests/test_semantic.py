"""Search by meaning, with a stand-in for Ollama that knows a few synonyms."""

import json
import random
import sqlite3
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest
from mcp import Client

from codebase_mcp import semantic as semantic_module
from codebase_mcp.index import Index
from codebase_mcp.semantic import EmbeddingError, Semantic, Unavailable, chunk_texts, embed
from codebase_mcp.server import build_server

CONCEPTS = [("password", "scrypt"), ("colour", "palette"), ("upload", "multipart")]
LONG = 30.0  # patience for tests that must not depend on timing


class FakeOllama:
    def __init__(self):
        self.texts = []
        self.error = None
        self.gate = threading.Event()
        self.gate.set()

    def __call__(self, texts):
        self.gate.wait(20)
        if self.error:
            raise EmbeddingError(self.error)
        self.texts += texts
        return np.stack([self.vector(t) for t in texts])

    @staticmethod
    def vector(text):
        noise = np.random.default_rng(abs(hash(text))).random(8) * 0.01
        meaning = [float(any(word in text for word in words)) for words in CONCEPTS]
        vector = np.array([*meaning, *noise], dtype=np.float32)
        return vector / np.linalg.norm(vector)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def index(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    write(root, "auth.py", "def protect(secret):\n    return scrypt(secret)\n")
    write(root, "theme.py", "def paint():\n    return palette()\n")
    write(root, "tests/test_auth.py", "def test_protect():\n    assert scrypt('x')\n")
    return Index(root, tmp_path / "index.db")


def write(root, name, source):
    (root / name).parent.mkdir(exist_ok=True)
    (root / name).write_text(source, encoding="utf-8")


def ranked(index, semantic, query="password"):
    asked = semantic.ask(query)
    index.refresh()
    with index.connect() as db:
        return semantic.similar(db, asked)


async def call(index, semantic, query):
    async with Client(build_server(index, semantic)) as client:
        return (await client.call_tool("search_code", {"query": query})).content[0].text


@pytest.mark.anyio
async def test_finds_code_that_shares_no_word_with_the_question(index):
    text = await call(index, Semantic(index, FakeOllama(), LONG), "where are passwords kept")
    assert text.startswith("auth.py:1-2 protect")
    assert text.index("auth.py") < text.index("theme.py") < text.index("tests/test_auth.py")
    assert "lexical_only" not in text


@pytest.mark.anyio
async def test_without_ollama_keyword_results_are_labelled(index):
    ollama = FakeOllama()
    ollama.error = "Ollama is not running"
    text = await call(index, Semantic(index, ollama, LONG), "scrypt")
    assert text.startswith("auth.py:1-2 protect")
    assert text.endswith("lexical_only: Ollama is not running.")


@pytest.mark.anyio
async def test_embeddings_can_be_turned_off(index):
    assert "lexical_only" not in await call(index, None, "scrypt")


def test_a_slow_model_delays_only_the_first_search(index):
    ollama = FakeOllama()
    ollama.gate.clear()
    semantic = Semantic(index, ollama, patience=0.5)
    waits = []
    for _ in range(3):
        index.refresh()
        asked = semantic.ask("password")
        with index.connect() as db:
            started = time.perf_counter()
            with pytest.raises(Unavailable):
                semantic.similar(db, asked)
            waits.append(time.perf_counter() - started)
    assert waits[0] >= 0.4
    assert max(waits[1:]) < 0.3
    assert threading.active_count() < 10  # requests don't pile up
    ollama.gate.set()
    recovers(index, semantic)


def test_recovers_when_ollama_comes_back(index):
    ollama = FakeOllama()
    ollama.error = "Ollama is not running"
    semantic = Semantic(index, ollama, LONG)
    with pytest.raises(Unavailable, match="not running"):
        ranked(index, semantic)
    ollama.error = None
    recovers(index, semantic)


def recovers(index, semantic):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            assert ranked(index, semantic)[0].path.endswith("auth.py")
            return
        except Unavailable:
            time.sleep(0.05)
    pytest.fail("never recovered")


def test_an_edit_is_searched_at_once_and_only_it_is_embedded(index):
    ollama = FakeOllama()
    semantic = Semantic(index, ollama, LONG)
    ranked(index, semantic)
    ollama.texts.clear()
    write(index.root, "theme.py", "def receive():\n    return multipart()\n")
    assert ranked(index, semantic, "upload")[0].symbol == "receive"
    assert len(ollama.texts) == 2  # the question and the edited chunk


def test_a_new_process_reuses_stored_vectors(index):
    ranked(index, Semantic(index, FakeOllama(), LONG))
    ollama = FakeOllama()
    ranked(index, Semantic(index, ollama, LONG))
    assert len(ollama.texts) == 1  # only the question


def test_an_interrupted_build_keeps_finished_batches(index, monkeypatch):
    monkeypatch.setattr(semantic_module, "BATCH", 1)
    index.refresh()
    ollama = FakeOllama()

    def stops_after_two(texts):
        if len(ollama.texts) == 2:
            raise EmbeddingError("stopped")
        return ollama(texts)

    with pytest.raises(EmbeddingError):
        Semantic(index, stops_after_two).build()
    again = FakeOllama()
    total = Semantic(index, again).build()
    assert len(again.texts) == total - 2


def test_random_edits_never_use_an_old_vector(index):
    rng = random.Random(5)
    ollama = FakeOllama()
    semantic = Semantic(index, ollama, LONG)
    for step in range(40):
        name = f"m{rng.randrange(6)}.py"
        if rng.random() < 0.25:
            (index.root / name).unlink(missing_ok=True)
        else:
            words = rng.sample([w for pair in CONCEPTS for w in pair], 2)
            write(index.root, name, f"def f{step}():\n    return {words[0]}, {words[1]}\n")
        ranked(index, semantic)
        with index.connect() as db:
            hits, texts = chunk_texts(db)
            used_hits, used = semantic._vectors(db, time.monotonic() + LONG)
        assert used_hits == hits
        assert np.array_equal(used, np.stack([ollama.vector(t) for t in texts]))


def test_searches_at_the_same_moment_agree(index):
    semantic = Semantic(index, FakeOllama(), LONG)
    results, errors = [], []

    def work():
        try:
            results.append(ranked(index, semantic))
        except Exception as error:  # noqa: BLE001 - reported below
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    assert all(result == results[0] for result in results)


@pytest.mark.anyio
async def test_storage_failure_falls_back_to_keywords(index, monkeypatch):
    def fails(*_):
        raise sqlite3.OperationalError("database or disk is full")

    semantic = Semantic(index, FakeOllama(), LONG)
    monkeypatch.setattr(semantic, "_fill", fails)
    text = await call(index, semantic, "scrypt")
    assert text.startswith("auth.py:1-2 protect")
    assert text.endswith("lexical_only: database or disk is full.")


@pytest.mark.anyio
async def test_repository_without_python(index):
    for path in index.root.rglob("*.py"):
        path.unlink()
    text = await call(index, Semantic(index, FakeOllama(), LONG), "anything")
    assert text == "No matches. Try other words."


@pytest.mark.parametrize(
    ("status", "reply", "message"),
    [
        (404, {"error": "model not found"}, "ollama pull"),
        (500, {"error": "boom"}, "status 500"),
        (200, {"something": "else"}, "isn't embeddings"),
        (200, {"embeddings": []}, "unusable"),
        (200, None, "isn't embeddings"),
    ],
)
def test_bad_replies_become_clear_errors(monkeypatch, status, reply, message):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode() if reply else b"<html>")

        def log_message(self, *arguments):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.handle_request, daemon=True).start()
        monkeypatch.setattr(semantic_module, "PORT", server.server_port)
        with pytest.raises(EmbeddingError, match=message):
            embed(["text"])


def test_nothing_listening_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(semantic_module, "PORT", 1)
    with pytest.raises(EmbeddingError, match="not running"):
        embed(["text"])
