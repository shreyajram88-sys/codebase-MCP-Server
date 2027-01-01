# Baseline results

Development questions only. The 20 held-out questions have not been scored.
Regenerate with `python -m eval.benchmark`.

## All (52 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.10 (0.04 to 0.17) | 0.19 (0.10 to 0.28) | 0.24 (0.15 to 0.33) | 0.40 (0.31 to 0.49) |
| fixed windows | 0.12 (0.05 to 0.19) | 0.21 (0.12 to 0.30) | 0.33 (0.24 to 0.44) | 0.44 (0.35 to 0.54) |
| perfect search | 0.91 (0.87 to 0.95) | 0.99 (0.97 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |
| *fixed windows minus grep* | 0.02 (-0.05 to 0.08) | 0.02 (-0.08 to 0.12) | 0.10 (-0.01 to 0.21) | 0.04 (-0.04 to 0.13) |

## Commits (34 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.05 (0.02 to 0.09) | 0.12 (0.06 to 0.20) | 0.18 (0.11 to 0.26) | 0.46 (0.34 to 0.58) |
| fixed windows | 0.07 (0.03 to 0.12) | 0.16 (0.09 to 0.24) | 0.27 (0.18 to 0.38) | 0.49 (0.37 to 0.61) |
| perfect search | 0.86 (0.80 to 0.92) | 0.98 (0.96 to 0.99) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |
| *fixed windows minus grep* | 0.02 (-0.02 to 0.07) | 0.04 (-0.06 to 0.13) | 0.09 (-0.02 to 0.21) | 0.03 (-0.10 to 0.16) |

## Handwritten (18 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.19 (0.03 to 0.39) | 0.31 (0.11 to 0.53) | 0.33 (0.14 to 0.56) | 0.30 (0.18 to 0.44) |
| fixed windows | 0.19 (0.03 to 0.39) | 0.31 (0.11 to 0.53) | 0.44 (0.25 to 0.67) | 0.36 (0.22 to 0.52) |
| perfect search | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |
| *fixed windows minus grep* | 0.00 (-0.17 to 0.17) | 0.00 (-0.22 to 0.22) | 0.11 (-0.14 to 0.36) | 0.07 (-0.02 to 0.16) |

Brackets are 95% bootstrap intervals over questions.
