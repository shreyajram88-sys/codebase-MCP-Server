# Codebase MCP

A local code-search server for AI coding assistants, with a benchmark showing when it beats grep and when it doesn't. It speaks the Model Context Protocol (MCP), so it isn't tied to one model or vendor: use it with Gemini CLI, Claude Code, Cursor or any other client that can start a local MCP server.

**Status:** Phase 4. Keyword search and three tools work. Embeddings have been tested but aren't in the server yet. Security testing and an agent comparison are still to come.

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

### Embeddings: promising, not in the server yet

Combining keyword search with a local embedding model (`qwen3-embedding:0.6b` through Ollama) raised recall at 4,000 tokens from 47% to 66%. The weight that combines them was chosen on these same 52 questions, so expect a smaller gain on new ones. In a prototype with the model loaded, a whole query took 165 ms at p95, against 162 ms without embeddings. Details are in [embeddings.md](eval/results/embeddings.md) and [embedding_speed.md](eval/results/embedding_speed.md).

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
