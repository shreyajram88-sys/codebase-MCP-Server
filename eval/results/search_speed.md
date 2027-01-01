# Search speed

Milliseconds per call, median / p95. Regenerate with `python -m eval.search_speed`.

| Repo | search_code | get_symbol | get_file_outline |
|---|---|---|---|
| verity-rag | 187 / 199 | 183 / 194 | 180 / 187 |
| optitrace | 209 / 221 | 201 / 207 | 194 / 208 |

Measured by an MCP client talking to a real server process. Every call first checks
all files for changes. Warm disk cache, i7-14650HX, Windows 11.
