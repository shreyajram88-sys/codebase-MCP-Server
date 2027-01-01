# Codebase MCP

A local code-search MCP server for Claude Code, with a benchmark showing when it beats grep and when it doesn't.

**Status:** Phase 3. Keyword search and three tools work with Claude Code. Embeddings, security testing and an agent comparison are still to come.

## Results so far

Share of the correct functions found within a token budget, on 52 development questions:

| Method | 1,000 tokens | 2,000 tokens | 4,000 tokens |
|---|---|---|---|
| grep | 12% | 22% | 37% |
| Fixed 500-token windows | 23% | 33% | 44% |
| **This server** | 20% | 36% | 47% |

- **Against grep:** better at 2,000 and 4,000 tokens, where the 95% confidence intervals exclude zero.
- **Against fixed windows:** no measurable difference. Splitting code along its syntax has not improved recall so far.
- **Speed:** `search_code` takes about 220 ms at p95 on a 163-file repository, including a check of every file for changes. An earlier run on the same laptop measured 160 ms.

All three rows rank test files last, which helps each of them, because test files never count as answers. Results without that, the intervals and the raw scores are in [eval/results](eval/results). [eval/README.md](eval/README.md) explains the method. Another 20 questions are held out and have not been scored.

## Tools

| Tool | What it returns |
|---|---|
| `search_code(query, token_budget)` | The best-matching functions and classes with their code |
| `get_symbol(name, path)` | Every definition of a name, such as `Index.search` |
| `get_file_outline(path)` | The signatures and line ranges in a file, without bodies |

The server reads one repository, chosen when it starts. Callers can't add another, and paths are looked up in the index, never opened from disk.

## Setup (Windows PowerShell)

Requires Python 3.13 and a clone at `C:\dev\codebase-mcp`. For any other location, change the path in `.mcp.json`.

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

To use it on a project, copy `.mcp.json` into that project's root, open the project in VS Code and approve the `codebase-mcp` server when Claude Code asks. It serves whichever project is open. To choose another, add `"--repo", "C:\\path\\to\\repo"` to `args`.

## Indexing

The tools update the index themselves. To build it ahead of time:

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
