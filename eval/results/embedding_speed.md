# Embedding speed on OptiTrace

`qwen3-embedding:0.6b` on an RTX 5060 Laptop GPU. Regenerate with `python -m eval.embedding_speed`.

| Step | Time |
|---|---|
| Embed all 1,893 chunks | 34 s and 34 s |
| Median file re-embedded (9 chunks), median / p95 | 156 / 189 ms |
| Largest file re-embedded (43 chunks), median / p95 | 840 / 913 ms |
| Load the model into the GPU | 7.0 s, 7.1 s, 7.3 s |
| Embed one query, median / p95 | 38 / 41 ms |
| Compare with every chunk and fuse, median / p95 | 7 / 8 ms |
| **Added to each warm query, median / p95** | **45 / 48 ms** |

| Whole query, including the freshness check | Median / p95 |
|---|---|
| BM25 | 128 / 162 ms |
| hybrid | 134 / 165 ms |

104 queries with the model loaded and the vectors in memory. Ollama unloads an
idle model, so the first query after a break also pays the load time.
