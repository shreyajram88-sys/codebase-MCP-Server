"""The setup instructions in the README must work as written."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

README = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
CLIENTS = ("Gemini CLI", "Claude Code", "Cursor")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def project(tmp_path):
    path = tmp_path / "project"
    path.mkdir()
    subprocess.run(["git", "-C", str(path), "init", "-q"], check=True)
    (path / "a.py").write_text("def greet(): pass\n")
    return path


@pytest.mark.anyio
@pytest.mark.parametrize("client_name", CLIENTS)
async def test_the_config_for_each_client_starts_the_server(client_name, project, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(project.parent))
    monkeypatch.setenv("HOME", str(project.parent))
    block = re.search(rf"\*\*{client_name}\*\*:.*?```json\n(.*?)```", README, re.DOTALL)[1]
    entry = json.loads(block)["mcpServers"]["codebase-mcp"]
    assert entry["command"] == r"C:\dev\codebase-mcp\.venv\Scripts\python.exe"
    args = [str(project) if arg == r"C:\path\to\project" else arg for arg in entry["args"]]
    assert str(project) in args
    async with Client(stdio_client(StdioServerParameters(command=sys.executable, args=args))) as c:
        result = await c.call_tool("get_symbol", {"name": "greet"})
    assert "a.py:1-1 greet" in result.content[0].text


def test_links_to_files_lead_somewhere():
    for target in re.findall(r"\]\((?!https?:|#)([^)]+)\)", README):
        assert (Path(__file__).parent.parent / target).exists(), target
