# Codebase MCP

A local code-search server for AI coding assistants, with a benchmark showing when it beats grep and when it doesn't. It speaks the Model Context Protocol (MCP), so it isn't tied to one model or vendor: use it with Gemini CLI, Claude Code, Cursor or any other client that can start a local MCP server.

**Status:** Phase 4 done. Search combines keywords with a local embedding model. Everything runs on your machine, and it falls back to keywords when Ollama isn't available. Security testing and an agent comparison are still to come.

## Results

Share of the correct functions found within a token budget, on 50 questions that were locked away and scored once. Brackets are 95% confidence intervals.

| Method | 1,000 tokens | 2,000 tokens | 4,000 tokens |
|---|---|---|---|
| Keywords only (BM25) | 29% (17 to 41) | 45% (32 to 58) | 63% (52 to 75) |
| Embeddings only | 61% (48 to 74) | 64% (52 to 76) | 76% (65 to 86) |
| **This server: both combined** | 58% (44 to 70) | 64% (52 to 76) | **80% (70 to 89)** |

- **The rule, set before the run:** ship embeddings only if the combination gains at least 5 points over keywords at 4,000 tokens, with an interval that excludes zero. It gained 16 points (8 to 26).
- **The caveat:** 30 of the 50 questions were written after the development results were known. On the other 20, the gain was 9 points (1 to 21).
- **Against grep:** on 52 separate development questions, keyword search alone found 47% at 4,000 tokens, against 37% for grep and 44% for fixed 500-token windows. The difference from fixed windows is too small to measure.

### Speed

`search_code` through a real server process, including a check of every file for changes, on a 163-file repository:

| Situation | Median / p95 |
|---|---|
| Embeddings ready | 158 / 180 ms |
| Right after a file is edited | 280 / 309 ms |
| Ollama stopped (keywords only) | 133 / 158 ms |

Measured with an RTX 5060 Laptop GPU. Embeddings haven't been timed on a CPU.

Every method ranks test files last, because they never count as answers. Full results are in [eval/results](eval/results): [held-out](eval/results/held_out.md), [development](eval/results/embeddings.md), [against grep](eval/results/search.md) and [speed](eval/results/search_speed.md). [eval/README.md](eval/README.md) explains the method.

## How search works

1. Every file is hashed, and changed ones are re-indexed, before each answer.
2. Keyword search (SQLite FTS5) and embedding search (`qwen3-embedding:0.6b`) each rank the code.
3. The two rankings are merged, with embeddings counting double. Exact symbol names always come first.

Each vector is stored under a hash of the exact code it was made from, so edited code can't be matched through an old vector.

A search waits at most one second for Ollama. If embeddings aren't ready, it returns keyword results that end with `lexical_only` and the reason. That happens when Ollama is stopped, while the model loads, and the first time a project is searched: embedding 1,900 chunks takes about 40 seconds in the background.

## Tools

| Tool | What it returns |
|---|---|
| `search_code(query, token_budget)` | The best-matching functions and classes with their code |
| `get_symbol(name, path)` | Every definition of a name, such as `Index.search` |
| `get_file_outline(path)` | The signatures and line ranges in a file, without bodies |

The server reads one repository, chosen when it starts. Callers can't add another, and paths are looked up in the index, never opened from disk.

## Setup (Windows PowerShell)

Requires Python 3.13 and a clone at `C:\dev\codebase-mcp`. For any other location, change the path in the config below.

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

For search by meaning, install [Ollama](https://ollama.com) and download the model (639 MB). Without it, the server still works with keywords only.

```powershell
ollama pull qwen3-embedding:0.6b
```

Then add the server to your client. `--repo` is the project to search.

```json
{
  "mcpServers": {
    "codebase-mcp": {
      "command": "C:\\dev\\codebase-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "codebase_mcp", "--repo", "C:\\path\\to\\project"]
    }
  }
}
```

| Client | Put it in | Tested? |
|---|---|---|
| Gemini CLI | `.gemini/settings.json` in the project, or `~/.gemini/settings.json` for every project | Not yet |
| Claude Code | `.mcp.json` in the project | Yes |
| Cursor | `.cursor/mcp.json` in the project | Not yet |
| Any other MCP client | Its own config, with the same command and arguments | Protocol tests only |

If the settings file already exists, add `codebase-mcp` to its `mcpServers` instead of replacing the file.

Without `--repo`, the server uses the project Claude Code has open, or the folder it was started in. So with Claude Code you can copy this repository's [.mcp.json](.mcp.json) into any project unchanged.

## Indexing

The tools update the index themselves. To build it ahead of time, embeddings included:

```powershell
.\.venv\Scripts\python.exe -m codebase_mcp index C:\path\to\repo
```

To skip embeddings, add `"--no-embeddings"` to `args`.

The index lives in `.codebase-mcp` in your home folder, never in the repository. It covers Python files that are tracked by git, or untracked but not ignored.

Each refresh hashes every file, so an edit can't be missed even if its size and modified time stay the same. The tests run 200 random sequences of edits, renames and deletions and compare each result with a full rebuild. Timings are in [eval/results/index_speed.md](eval/results/index_speed.md).

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest
```

```powershell
.\.venv\Scripts\python.exe -m ruff check .
```
