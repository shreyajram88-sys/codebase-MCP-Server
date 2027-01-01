# Held-out evaluation

`qwen3-embedding:0.6b`, embedding weight 2, on 50 held-out questions.
Run once with `python -m eval.held_out`, which refuses to run again.
Brackets are 95% bootstrap intervals over questions. Every method ranks test files last.

**Keep rule: PASS.** Set before the run: the hybrid must gain at least 5 points
over BM25 at 4,000 tokens, with an interval that excludes zero.

| Gain over BM25 | Budget | Gain | Better / worse / same | Meets the rule |
|---|---|---|---|---|
| hybrid | 1,000 | +0.290 (+0.155 to +0.429) | 19 / 3 / 28 | yes |
| hybrid | 2,000 | +0.191 (+0.058 to +0.325) | 17 / 4 / 29 | yes |
| hybrid | 4,000 (primary) | +0.164 (+0.077 to +0.261) | 12 / 0 / 38 | yes |
| embeddings | 1,000 | +0.324 (+0.188 to +0.465) | 22 / 3 / 25 | yes |
| embeddings | 2,000 | +0.194 (+0.037 to +0.348) | 19 / 7 / 24 | yes |
| embeddings | 4,000 | +0.128 (-0.004 to +0.258) | 13 / 4 / 33 | no |

## All (50 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| BM25 | 0.29 (0.17 to 0.41) | 0.45 (0.32 to 0.58) | 0.63 (0.52 to 0.75) | 0.59 (0.48 to 0.70) |
| embeddings | 0.61 (0.48 to 0.74) | 0.64 (0.52 to 0.76) | 0.76 (0.65 to 0.86) | 0.67 (0.56 to 0.77) |
| hybrid | 0.58 (0.44 to 0.70) | 0.64 (0.52 to 0.76) | 0.80 (0.70 to 0.89) | 0.73 (0.63 to 0.82) |

Gain over BM25:

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| embeddings | 0.32 (0.19 to 0.46) | 0.19 (0.04 to 0.35) | 0.13 (-0.00 to 0.26) | 0.08 (-0.04 to 0.20) |
| hybrid | 0.29 (0.16 to 0.43) | 0.19 (0.06 to 0.33) | 0.16 (0.08 to 0.26) | 0.14 (0.04 to 0.24) |

## First lock: before any embedding result (20 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| BM25 | 0.12 (0.01 to 0.27) | 0.33 (0.15 to 0.53) | 0.62 (0.44 to 0.79) | 0.63 (0.45 to 0.79) |
| embeddings | 0.43 (0.24 to 0.62) | 0.45 (0.26 to 0.65) | 0.59 (0.40 to 0.76) | 0.60 (0.45 to 0.75) |
| hybrid | 0.39 (0.20 to 0.60) | 0.50 (0.32 to 0.68) | 0.71 (0.55 to 0.86) | 0.68 (0.53 to 0.82) |

Gain over BM25:

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| embeddings | 0.30 (0.13 to 0.49) | 0.13 (-0.08 to 0.33) | -0.03 (-0.22 to 0.14) | -0.02 (-0.23 to 0.19) |
| hybrid | 0.27 (0.10 to 0.46) | 0.17 (0.01 to 0.35) | 0.09 (0.01 to 0.21) | 0.05 (-0.13 to 0.23) |

## Second lock: after the development results (30 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| BM25 | 0.39 (0.23 to 0.56) | 0.53 (0.36 to 0.69) | 0.64 (0.48 to 0.80) | 0.56 (0.43 to 0.70) |
| embeddings | 0.73 (0.57 to 0.88) | 0.77 (0.62 to 0.90) | 0.88 (0.76 to 0.98) | 0.71 (0.58 to 0.84) |
| hybrid | 0.70 (0.53 to 0.85) | 0.73 (0.58 to 0.88) | 0.86 (0.73 to 0.96) | 0.76 (0.63 to 0.88) |

Gain over BM25:

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| embeddings | 0.34 (0.15 to 0.52) | 0.24 (0.02 to 0.46) | 0.23 (0.07 to 0.40) | 0.15 (0.00 to 0.29) |
| hybrid | 0.31 (0.12 to 0.49) | 0.21 (0.02 to 0.40) | 0.21 (0.08 to 0.35) | 0.20 (0.08 to 0.31) |

## Handwritten (37 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| BM25 | 0.37 (0.23 to 0.52) | 0.51 (0.36 to 0.66) | 0.67 (0.53 to 0.81) | 0.57 (0.45 to 0.69) |
| embeddings | 0.73 (0.58 to 0.86) | 0.76 (0.62 to 0.88) | 0.87 (0.77 to 0.97) | 0.73 (0.61 to 0.84) |
| hybrid | 0.70 (0.55 to 0.84) | 0.73 (0.59 to 0.85) | 0.87 (0.77 to 0.95) | 0.77 (0.66 to 0.88) |

Gain over BM25:

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| embeddings | 0.36 (0.19 to 0.53) | 0.25 (0.06 to 0.43) | 0.20 (0.05 to 0.35) | 0.16 (0.04 to 0.29) |
| hybrid | 0.33 (0.17 to 0.50) | 0.22 (0.05 to 0.38) | 0.20 (0.09 to 0.32) | 0.20 (0.10 to 0.31) |

## Commits (13 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| BM25 | 0.04 (0.00 to 0.11) | 0.27 (0.08 to 0.50) | 0.53 (0.31 to 0.75) | 0.64 (0.43 to 0.84) |
| embeddings | 0.27 (0.10 to 0.47) | 0.31 (0.13 to 0.52) | 0.44 (0.25 to 0.65) | 0.49 (0.33 to 0.66) |
| hybrid | 0.22 (0.05 to 0.43) | 0.38 (0.20 to 0.58) | 0.59 (0.39 to 0.79) | 0.59 (0.41 to 0.78) |

Gain over BM25:

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| embeddings | 0.23 (0.06 to 0.44) | 0.04 (-0.21 to 0.28) | -0.09 (-0.32 to 0.11) | -0.15 (-0.41 to 0.12) |
| hybrid | 0.18 (0.01 to 0.40) | 0.11 (-0.05 to 0.30) | 0.07 (0.00 to 0.15) | -0.05 (-0.27 to 0.17) |
