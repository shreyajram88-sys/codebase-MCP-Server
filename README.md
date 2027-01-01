# Codebase MCP

A local code-search MCP server for Claude Code, with a benchmark showing when it beats grep and when it doesn't.

**Status:** Phase 1. The server exposes one placeholder tool, `health`; search is not built yet. The grep and fixed-window baselines it has to beat are in [eval/results/baselines.md](eval/results/baselines.md), and [eval/README.md](eval/README.md) explains the method.

## Setup (Windows PowerShell)

Requires Python 3.13 and a clone at `C:\dev\codebase-mcp`. For any other location, change the path in `.mcp.json`.

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Open the folder in VS Code and approve the `codebase-mcp` server when Claude Code asks.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest
```

```powershell
.\.venv\Scripts\python.exe -m ruff check .
```
