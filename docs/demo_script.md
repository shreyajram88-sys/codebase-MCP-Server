# Demo video script

55 seconds, about 135 spoken words. Read at a normal pace.

## Script

| Time | On screen | Voiceover | Caption |
|---|---|---|---|
| 0:00–0:10 | README title and results table | "This is Codebase MCP: local code search for AI assistants. It works with different models, and checks every file for changes before each answer." | Local code search for AI assistants. Checks for changes before every answer. |
| 0:10–0:25 | `demo\live_edit.py`, played at 2x speed | "I ask which files are skipped because they hold secrets, and it finds the function. I edit that function and ask again. The answer already has the new code, in about a fifth of a second." | Edit, ask, updated answer: about 200 ms (video at 2x) |
| 0:25–0:38 | Claude Code calling `search_code` | "Here it is in Claude Code, on a different project. I ask where we limit failed login attempts. It calls search code, and the first result is the right function: Accounts attempt." | `search_code` → `Accounts._attempt` |
| 0:38–0:55 | `demo_benchmark_results.png`, then the planted instructions table in the README | "On held-out questions, it found eighty percent of the right code. Keywords found sixty-three. A small local model went from eighty-four to a hundred percent right, with about half the tokens. But it followed false notes planted in code in nine of twenty-four runs." | 63% → 80% code found · 84% → 100% right (`qwen3.5:4b`) · 53% fewer tokens · False notes followed: 9 of 24 |

These are small tests on my own projects, so keep "held-out questions" and "small local model" in the voiceover.

## Before recording

1. Turn on Do Not Disturb and close anything private. Check that no email address, user folder or notification is visible.
2. Use a large terminal font, about 18 pt, in `C:\dev\codebase-mcp`.
3. Start Ollama and run the demo once, so the embedding model is loaded.
4. Build the index of the project you will ask about. Without it, the first search matches keywords only.

```powershell
.\.venv\Scripts\python.exe -m codebase_mcp index C:\path\to\project
```

5. Add the [Claude Code config](../README.md#connect-your-assistant) to that project, open it in Claude Code, and allow the server when asked.

## Recording

Record each part as its own clip, then join them. `Win + Alt + R` starts and stops Xbox Game Bar, which records one window. OBS can record any part of the screen.

**Live edit.** This takes about 30 seconds, so play it at 2x and keep "video at 2x" in the caption.

```powershell
.\.venv\Scripts\python.exe demo\live_edit.py
```

**Claude Code.** Name the server in the question. In testing, Claude Code used its own search when it wasn't named.

```text
Use codebase-mcp: where do we limit failed login attempts? Answer in two sentences.
```

If a search takes longer than the script says, say the time on screen.

## Adding it to the README

Edit `README.md` on GitHub, drag `demo.mp4` into the editor, and put the link it creates on its own line in place of the hidden `<!-- VIDEO: ... -->` line under "Demo Video". GitHub then shows a player. Keep the file under 10 MB, which has been the limit for free accounts. If the editor won't take it, drop it into the comment box of a new issue, copy the link, and close the page without posting.
