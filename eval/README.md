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

The embedding experiment needs Ollama running and `qwen3-embedding:0.6b` pulled. The server itself doesn't use embeddings. The hybrid counts the embedding ranking twice as much as the keyword ranking. That weight was chosen on the development questions from a short list of fusion rules, so its development scores are slightly optimistic.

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

`questions/handwritten_2.json` is a draft of 30 more, 10 per repository, meant to join the held-out set. They come from 39 files drawn at random. They were written with the code open but without running a search, after the first embedding results were known. No command scores them yet.

## Held-out set

Before any baseline ran, a seeded random third of the commit questions (16) was marked `reserved` and skipped. `questions/lock.json` holds the final 20 held-out questions: 13 drawn from those 16 and 7 from the handwritten set. The other 52 are for development.

The lock also stores a hash of both question files, and the benchmark refuses to run if either changes. The held-out questions are scored once, at the end.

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
