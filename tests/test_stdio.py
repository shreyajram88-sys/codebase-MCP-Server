"""Run the real server process and check that stdout carries only JSON-RPC."""

import json
import os
import subprocess
import sys
import threading

import pytest

REQUESTS = [
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "stdio-test", "version": "0"},
        },
    },
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "search_code", "arguments": {"query": "greet"}},
    },
]

# Same server, plus a tool body that prints without flushing.
NOISY_SERVER = """
from mcp.server import MCPServer
server = MCPServer("noisy")

@server.tool()
def search_code(query: str) -> str:
    print("stray output")
    return "ok"

server.run()
"""


def run_session(args, cwd, home):
    """Send REQUESTS, then close stdin. Return (stdout lines, stderr, exit code)."""
    proc = subprocess.Popen(
        [sys.executable, *args],
        cwd=cwd,
        # Keeps the test index out of the real home folder.
        env={**os.environ, "USERPROFILE": str(home), "HOME": str(home), "CLAUDE_PROJECT_DIR": ""},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stderr = []
    drain = threading.Thread(target=lambda: stderr.append(proc.stderr.read()))
    drain.start()
    timer = threading.Timer(20, proc.kill)
    timer.start()
    lines = []
    try:
        for request in REQUESTS:
            proc.stdin.write(json.dumps(request).encode() + b"\n")
            proc.stdin.flush()
            while "id" in request:
                line = proc.stdout.readline()
                if not line:
                    break
                lines.append(line)
                if is_reply_to(line, request["id"]):
                    break
        proc.stdin.close()
        # Output buffered by the interpreter only appears at exit.
        lines += proc.stdout.readlines()
        code = proc.wait()
    except OSError:
        code = proc.wait()
    finally:
        timer.cancel()
        proc.kill()
        drain.join()
        proc.stdout.close()
        proc.stderr.close()
    return lines, stderr[0].decode(errors="replace"), code


def is_reply_to(line, request_id):
    try:
        message = json.loads(line)
    except ValueError:
        return False
    return isinstance(message, dict) and message.get("id") == request_id


def non_protocol_lines(lines):
    bad = []
    for line in lines:
        try:
            message = json.loads(line)
        except ValueError:
            bad.append(line)
            continue
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            bad.append(line)
    return bad


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    repo = tmp_path_factory.mktemp("repo")
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    (repo / "hello.py").write_text("def greet():\n    return 1\n", encoding="utf-8")
    # An unrelated working directory: the repository is named explicitly.
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    return run_session(
        ["-m", "codebase_mcp", "--no-embeddings", "--repo", str(repo)], elsewhere, elsewhere
    )


def test_every_stdout_line_is_json_rpc(session):
    lines, stderr, _ = session
    assert lines, stderr
    assert non_protocol_lines(lines) == []


def test_tools_are_listed_and_search_works(session):
    lines, stderr, _ = session
    replies = {m["id"]: m for m in map(json.loads, lines) if "id" in m}
    assert set(replies) == {1, 2, 3}, stderr
    names = {tool["name"] for tool in replies[2]["result"]["tools"]}
    assert names == {"search_code", "get_symbol", "get_file_outline"}
    result = replies[3]["result"]
    assert not result.get("isError", False)
    assert result["content"][0]["text"] == "hello.py:1-2 greet\ndef greet():\n    return 1"


def test_any_client_can_choose_the_repository_by_working_directory(tmp_path):
    """Without --repo or Claude Code's variable, the server uses the folder it starts in."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    (repo / "hello.py").write_text("def greet():\n    return 1\n", encoding="utf-8")
    lines, _, _ = run_session(["-m", "codebase_mcp", "--no-embeddings"], repo, tmp_path)
    assert any(b"hello.py:1-2 greet" in line for line in lines)


def test_server_exits_cleanly_when_stdin_closes(session):
    _, stderr, code = session
    assert code == 0, stderr


def test_check_catches_a_buffered_print(tmp_path):
    """Guard the guard: a polluted server must be detected."""
    script = tmp_path / "noisy.py"
    script.write_text(NOISY_SERVER, encoding="utf-8")
    lines, _, _ = run_session([str(script)], tmp_path, tmp_path)
    assert [line.strip() for line in non_protocol_lines(lines)] == [b"stray output"]
