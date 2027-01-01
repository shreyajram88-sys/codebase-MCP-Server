# Embedding experiment

`qwen3-embedding:0.6b` on the 52 development questions. The 20 held-out questions have
not been scored. Regenerate with `python -m eval.embeddings`.

Brackets are 95% bootstrap intervals over questions. Every method ranks test files last.

## All (52 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| BM25 | 0.20 (0.12 to 0.29) | 0.36 (0.25 to 0.47) | 0.47 (0.36 to 0.58) | 0.67 (0.57 to 0.77) |
| embeddings | 0.36 (0.26 to 0.47) | 0.48 (0.37 to 0.59) | 0.61 (0.50 to 0.71) | 0.71 (0.61 to 0.80) |
| hybrid | 0.40 (0.29 to 0.51) | 0.49 (0.38 to 0.59) | 0.66 (0.57 to 0.75) | 0.77 (0.69 to 0.86) |

Gain over BM25:

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| embeddings | 0.16 (0.05 to 0.27) | 0.12 (0.03 to 0.22) | 0.14 (0.05 to 0.25) | 0.03 (-0.08 to 0.14) |
| hybrid | 0.20 (0.09 to 0.31) | 0.13 (0.06 to 0.21) | 0.20 (0.11 to 0.29) | 0.10 (0.01 to 0.19) |

## Handwritten (18 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| BM25 | 0.33 (0.14 to 0.53) | 0.56 (0.33 to 0.78) | 0.64 (0.42 to 0.83) | 0.68 (0.49 to 0.86) |
| embeddings | 0.70 (0.51 to 0.89) | 0.83 (0.67 to 0.97) | 0.92 (0.78 to 1.00) | 0.76 (0.60 to 0.91) |
| hybrid | 0.71 (0.51 to 0.89) | 0.79 (0.59 to 0.94) | 0.87 (0.73 to 0.97) | 0.73 (0.57 to 0.87) |

Gain over BM25:

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| embeddings | 0.37 (0.11 to 0.60) | 0.28 (0.03 to 0.53) | 0.28 (0.11 to 0.50) | 0.08 (-0.13 to 0.29) |
| hybrid | 0.38 (0.12 to 0.62) | 0.23 (0.06 to 0.43) | 0.23 (0.06 to 0.43) | 0.04 (-0.14 to 0.22) |

## Commits (34 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| BM25 | 0.13 (0.07 to 0.20) | 0.26 (0.16 to 0.37) | 0.38 (0.27 to 0.49) | 0.67 (0.55 to 0.78) |
| embeddings | 0.18 (0.10 to 0.26) | 0.30 (0.20 to 0.40) | 0.45 (0.34 to 0.56) | 0.67 (0.56 to 0.79) |
| hybrid | 0.23 (0.14 to 0.33) | 0.33 (0.23 to 0.43) | 0.55 (0.45 to 0.66) | 0.80 (0.69 to 0.90) |

Gain over BM25:

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| embeddings | 0.04 (-0.02 to 0.13) | 0.04 (-0.02 to 0.09) | 0.07 (-0.03 to 0.16) | 0.01 (-0.12 to 0.13) |
| hybrid | 0.10 (0.01 to 0.20) | 0.07 (0.02 to 0.12) | 0.18 (0.09 to 0.28) | 0.13 (0.03 to 0.24) |

## What happened to each kind of miss (4,000 tokens)

Reasons come from `eval/miss_labels.json`. The first row is what BM25 already found.

| Under BM25 | Answers | Found by embeddings | Found by hybrid |
|---|---|---|---|
| found | 64 | 54 | 60 |
| missed: vocabulary | 30 | 16 | 12 |
| missed: ranking | 20 | 10 | 13 |
| missed: not described | 56 | 6 | 3 |
