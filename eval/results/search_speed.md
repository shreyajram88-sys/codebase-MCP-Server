# Search speed

Milliseconds per call, median / p95. Regenerate with `python -m eval.search_speed`.

## Keywords only (`--no-embeddings`)

| Repo | search_code | get_symbol | get_file_outline |
|---|---|---|---|
| verity-rag | 115 / 147 | 121 / 152 | 121 / 140 |
| optitrace | 149 / 169 | 124 / 140 | 124 / 159 |

## search_code with embeddings

| Repo | Situation | Time | Used embeddings |
|---|---|---|---|
| verity-rag | Warm | 132 / 159 | 104 of 104 |
| verity-rag | Right after an edit | 227 / 263 | 30 of 30 |
| verity-rag | Ollama stopped | 128 / 141 | 0 of 40 |
| verity-rag | First search ever, keywords only | 1157 | 0 of 1 |
| verity-rag | First search, Ollama stopped | 1135 | 0 of 1 |
| verity-rag | Until embeddings were ready | 28 s | |
| optitrace | Warm | 158 / 180 | 104 of 104 |
| optitrace | Right after an edit | 280 / 309 | 30 of 30 |
| optitrace | Ollama stopped | 133 / 158 | 0 of 40 |
| optitrace | First search ever, keywords only | 1149 | 0 of 1 |
| optitrace | First search, Ollama stopped | 1156 | 0 of 1 |
| optitrace | Until embeddings were ready | 43 s | |

Measured by an MCP client talking to a real server process. Every call first checks
all files for changes. Warm disk cache, i7-14650HX, RTX 5060 Laptop GPU, Windows 11.
