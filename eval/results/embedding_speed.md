# Embedding speed on OptiTrace

`qwen3-embedding:0.6b` on an RTX 5060 Laptop GPU. Regenerate with `python -m eval.embedding_speed`.

| Step | Time |
|---|---|
| Embed all 1,893 chunks | 34 s and 35 s |
| Median file re-embedded (9 chunks), median / p95 | 153 / 166 ms |
| Largest file re-embedded (43 chunks), median / p95 | 851 / 868 ms |
| Load the model into the GPU | 7.3 s, 9.1 s, 7.1 s |
| Embed one query, median / p95 | 26 / 42 ms |
| Compare with every chunk and fuse, median / p95 | 44 / 48 ms |
| **Added to each warm query, median / p95** | **71 / 88 ms** |

208 queries with the model loaded and the vectors in memory. Ollama unloads an
idle model, so the first query after a break also pays the load time.
