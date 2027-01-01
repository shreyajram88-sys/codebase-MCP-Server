# Baseline results

Provisional: development questions mined from commits only.
Regenerate with `python -m eval.benchmark`.

## All (31 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.05 (0.01 to 0.10) | 0.13 (0.06 to 0.21) | 0.19 (0.12 to 0.28) | 0.45 (0.33 to 0.58) |
| fixed windows | 0.08 (0.03 to 0.13) | 0.17 (0.10 to 0.26) | 0.30 (0.19 to 0.41) | 0.51 (0.39 to 0.64) |
| perfect search | 0.86 (0.81 to 0.92) | 0.98 (0.97 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |
| *fixed windows minus grep* | 0.03 (-0.02 to 0.08) | 0.04 (-0.07 to 0.14) | 0.10 (-0.02 to 0.23) | 0.06 (-0.06 to 0.19) |

## agenthelm (15 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.05 (0.00 to 0.11) | 0.12 (0.05 to 0.20) | 0.17 (0.10 to 0.25) | 0.42 (0.23 to 0.63) |
| fixed windows | 0.09 (0.02 to 0.18) | 0.13 (0.04 to 0.23) | 0.25 (0.12 to 0.41) | 0.46 (0.27 to 0.65) |
| perfect search | 0.85 (0.76 to 0.93) | 0.98 (0.95 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |
| *fixed windows minus grep* | 0.04 (0.00 to 0.12) | 0.01 (-0.11 to 0.14) | 0.08 (-0.02 to 0.20) | 0.04 (-0.14 to 0.22) |

## verity-rag (16 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.05 (0.00 to 0.13) | 0.14 (0.03 to 0.28) | 0.22 (0.09 to 0.37) | 0.48 (0.33 to 0.65) |
| fixed windows | 0.07 (0.02 to 0.13) | 0.21 (0.09 to 0.36) | 0.34 (0.19 to 0.50) | 0.56 (0.40 to 0.74) |
| perfect search | 0.88 (0.80 to 0.95) | 0.99 (0.98 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |
| *fixed windows minus grep* | 0.02 (-0.06 to 0.10) | 0.07 (-0.11 to 0.22) | 0.12 (-0.10 to 0.33) | 0.08 (-0.10 to 0.26) |

Brackets are 95% bootstrap intervals over questions.
