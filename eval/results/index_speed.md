# Index speed

Milliseconds, median / p95. Regenerate with `python -m eval.index_speed`.

| Repo | Files | Cold index | Nothing changed | Largest file edited |
|---|---|---|---|---|
| verity-rag | 81 | 757 / 758 | 168 / 173 | 241 / 251 |
| optitrace | 163 | 1187 / 1196 | 187 / 204 | 251 / 263 |

5 cold runs and 40 of each other kind, on temporary clones.
Warm disk cache, i7-14650HX, Windows 11. Every run hashes all files.
