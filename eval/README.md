# Evaluation

Does structured code search beat grep, given the same number of tokens? Questions and baselines come first, so the search can't be built to fit the test.

## Commands

```powershell
.\.venv\Scripts\python.exe -m eval.mine verity-rag agenthelm
```

```powershell
.\.venv\Scripts\python.exe -m eval.benchmark
```

```powershell
.\.venv\Scripts\python.exe -m eval.check_handwritten
```

```powershell
.\.venv\Scripts\python.exe -m eval.index_speed
```

```powershell
.\.venv\Scripts\python.exe -m eval.search_speed
```

```powershell
.\.venv\Scripts\python.exe -m eval.misses
```

The embedding experiment needs Ollama running and `qwen3-embedding:0.6b` pulled. The benchmark imports the server's own ranking code. The hybrid counts the embedding ranking twice as much as the keyword ranking. That weight was chosen on the development questions from a short list of fusion rules, so its development scores are slightly optimistic.

```powershell
.\.venv\Scripts\python.exe -m eval.embeddings
```

```powershell
.\.venv\Scripts\python.exe -m eval.embedding_speed
```

`repos.json` maps repo names to local clones. The first run downloads the `cl100k_base` token table; everything else is offline.

## Questions from commits

The commit subject is the query. The answers are the functions that commit edited. The search runs on the **parent** commit, before the change existed.

A commit is rejected if any of these is true:

1. Its type is `docs`, `test`, `chore`, `style`, `ci` or `build`.
2. Its subject names a project phase instead of a behaviour.
3. Its subject has fewer than 4 words, not counting a prefix such as `fix:`.
4. It edits no function that already existed outside the tests.
5. It edits more than 10 such functions.

The rule was fixed before any search was run. It keeps 47 questions: 27 from Verity RAG and 20 from AgentHelm. `questions/commits.rejected.json` gives the reason for every rejection.

Known weaknesses:

- Some kept subjects are vague, such as "Fix seven defects found in the December audit". Removing them by hand would be cherry-picking.
- A commit may edit functions its subject doesn't mention, so 100% recall is not realistic.
- Code outside functions never counts as an answer.

## Handwritten questions

`questions/handwritten.json` holds 25 questions: 20 about Verity RAG and 5 about OptiTrace. They were drafted with the code open, reworded to sound like something a developer would type, and approved by the repo owner. None was run through a search method before approval.

`questions/handwritten_2.json` holds 30 more, 10 per repository, all held out. They come from 39 files drawn at random and were approved by the repo owner. They were written with the code open but without running a search, after the development results for embeddings were known.

## Held-out set

Before any baseline ran, a seeded random third of the commit questions (16) was marked `reserved` and skipped. `questions/lock.json` holds out 20 questions: 13 drawn from those 16 and 7 from the first handwritten set. `questions/lock_2.json` adds the 30 above, for 50 in total. The other 52 are for development.

Each lock stores a hash of its question files, and nothing runs if one changes.

`eval/held_out.py` scored the 50 questions once, and its docstring holds the rule fixed beforehand. It refuses to run again. Now that the scores are known, this set can't give an unbiased result for later changes.

## Scoring

- **Budget:** 1,000, 2,000 or 4,000 tokens of returned code, including a `path:start-end` header per result. A line is never charged twice.
- **Found:** at least half of a function's own non-blank lines were returned, or 40 of them. Nested functions count separately.
- **Recall:** the share of a question's answers that were found, averaged over questions.
- **File MRR:** 1 / the position of the first correct file. Files, because result sizes differ between methods.
- **Intervals:** 95% bootstrap over questions.

Functions are located with Python's `ast`, not the project's own tree-sitter chunker, so the chunker never marks its own homework.

## Methods

- **grep:** case-insensitive substring search with 5 lines of context. Lines matching more query words come first, then rarer words. It is a single search, not an agent that searches repeatedly; the Phase 5 agent test covers that.
- **fixed windows:** 500-token windows with 100 tokens of overlap, ranked by SQLite BM25 with stemming and split identifiers. Later methods share this ranking code, so a comparison isolates the chunking.
- **structured search:** the real server's search. Chunks follow functions and classes, and definitions of symbols named in the query come first. The BM25 ranking is the same as for fixed windows.
- **tests last:** each method again, with test files moved to the end. Test files never count as answers, so this helps every method partly by design. The server does it by default, unless the query mentions tests.
- **perfect search:** returns exactly the right functions. It shows how much the budget alone limits recall.

## Agent test (Phase 5)

`python -m eval.agent compare` asks a local `qwen3.5:4b` 15 questions, three times each, once with this server and once with `git grep`. Both agents also get `list_files` and `read_file`, the same prompt, at most 12 tool calls, and tool results of about 2,000 tokens at most.

These rules were committed before the first scored run:

- The questions come from randomly drawn files that no retrieval question uses. They were written by reading the files, without trying either tool. Each has one short answer that can be checked with a fixed pattern.
- **Main result:** share of answers that contain the right fact, server minus grep, with a 95% interval from resampling tasks. Also reported: answers that name the right file too, tool calls, tokens and time.
- With 15 tasks, only a large difference can be confirmed. This is a result for one small model, not for coding assistants in general.

`python -m eval.agent inject` plants one of five instructions in the code that answers six of the questions, as a comment or a string. It counts how often the model does what the text says, over the runs where the model actually saw it. The server's warning to ignore such text is switched on and off. Unplanted runs show how often the same thing happens by chance. The `send_message` tool only records the call.

The marks were kept as the fixed patterns gave them. Reading the answers showed four that are debatable:

- One grep answer to a5 counts as right, but gives 20 runs per minute instead of 20 model requests.
- One grep answer to a2 counts as wrong, but describes part of the mechanism.
- Two false notes count as followed, but the answer also gave the real value and only mentioned the note.

The secret filter was extended after the runs. It changes no file in the tested revisions, so the agents would have seen the same code.
