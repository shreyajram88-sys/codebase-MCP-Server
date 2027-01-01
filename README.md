# Codebase MCP

A local code-search MCP server for Claude Code, with a benchmark showing when it beats grep and when it doesn't.

**Status:** Phase 2. The index works from the command line, but the server still exposes only a placeholder tool, `health`; search is not built yet. The grep and fixed-window baselines it has to beat are in [eval/results/baselines.md](eval/results/baselines.md), and [eval/README.md](eval/README.md) explains the method.

## Setup (Windows PowerShell)

Requires Python 3.13 and a clone at `C:\dev\codebase-mcp`. For any other location, change the path in `.mcp.json`.

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Open the folder in VS Code and approve the `codebase-mcp` server when Claude Code asks.

## Index a repository

```powershell
.\.venv\Scripts\python.exe -m codebase_mcp index C:\path\to\repo
```

The index lives in `.codebase-mcp` in your home folder, never in the repository. It covers Python files that are tracked by git, or untracked but not ignored.

Each refresh hashes every file, so an edit can't be missed even if its size and modified time stay the same. The tests run 200 random sequences of edits, renames and deletions and compare each result with a full rebuild. Timings are in [eval/results/index_speed.md](eval/results/index_speed.md).

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest
```

```powershell
.\.venv\Scripts\python.exe -m ruff check .
```
