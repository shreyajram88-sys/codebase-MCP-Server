# Search results

Development questions only. The 20 held-out questions have not been scored.
Regenerate with `python -m eval.benchmark`.

Brackets are 95% bootstrap intervals over questions. Test files never count as answers,
so "tests last" helps every method partly by design. Compare like with like.

## All (52 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.10 (0.04 to 0.17) | 0.19 (0.10 to 0.28) | 0.24 (0.15 to 0.33) | 0.40 (0.31 to 0.49) |
| fixed windows | 0.12 (0.05 to 0.19) | 0.21 (0.12 to 0.30) | 0.33 (0.24 to 0.44) | 0.44 (0.35 to 0.54) |
| structured search | 0.15 (0.08 to 0.24) | 0.21 (0.12 to 0.30) | 0.35 (0.24 to 0.46) | 0.45 (0.36 to 0.54) |
| grep, tests last | 0.12 (0.06 to 0.19) | 0.22 (0.13 to 0.31) | 0.37 (0.27 to 0.48) | 0.50 (0.41 to 0.60) |
| fixed windows, tests last | 0.23 (0.14 to 0.33) | 0.33 (0.23 to 0.43) | 0.44 (0.34 to 0.55) | 0.62 (0.52 to 0.72) |
| structured search, tests last | 0.20 (0.12 to 0.29) | 0.36 (0.25 to 0.47) | 0.47 (0.36 to 0.58) | 0.67 (0.57 to 0.77) |
| perfect search | 0.91 (0.87 to 0.95) | 0.99 (0.97 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |

## Commits (34 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.05 (0.02 to 0.09) | 0.12 (0.06 to 0.20) | 0.18 (0.11 to 0.26) | 0.46 (0.34 to 0.58) |
| fixed windows | 0.07 (0.03 to 0.12) | 0.16 (0.09 to 0.24) | 0.27 (0.18 to 0.38) | 0.49 (0.37 to 0.61) |
| structured search | 0.09 (0.04 to 0.14) | 0.14 (0.08 to 0.21) | 0.28 (0.18 to 0.39) | 0.50 (0.39 to 0.62) |
| grep, tests last | 0.08 (0.04 to 0.13) | 0.15 (0.09 to 0.23) | 0.29 (0.19 to 0.40) | 0.56 (0.44 to 0.69) |
| fixed windows, tests last | 0.18 (0.09 to 0.27) | 0.27 (0.18 to 0.37) | 0.35 (0.25 to 0.46) | 0.64 (0.53 to 0.76) |
| structured search, tests last | 0.13 (0.07 to 0.20) | 0.26 (0.16 to 0.37) | 0.38 (0.27 to 0.49) | 0.67 (0.55 to 0.78) |
| perfect search | 0.86 (0.80 to 0.92) | 0.98 (0.96 to 0.99) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |

## Handwritten (18 questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| grep | 0.19 (0.03 to 0.39) | 0.31 (0.11 to 0.53) | 0.33 (0.14 to 0.56) | 0.30 (0.18 to 0.44) |
| fixed windows | 0.19 (0.03 to 0.39) | 0.31 (0.11 to 0.53) | 0.44 (0.25 to 0.67) | 0.36 (0.22 to 0.52) |
| structured search | 0.28 (0.11 to 0.50) | 0.33 (0.11 to 0.56) | 0.47 (0.25 to 0.69) | 0.36 (0.23 to 0.49) |
| grep, tests last | 0.19 (0.03 to 0.39) | 0.33 (0.14 to 0.56) | 0.53 (0.31 to 0.75) | 0.39 (0.26 to 0.54) |
| fixed windows, tests last | 0.33 (0.14 to 0.53) | 0.44 (0.25 to 0.67) | 0.61 (0.39 to 0.81) | 0.58 (0.39 to 0.76) |
| structured search, tests last | 0.33 (0.14 to 0.53) | 0.56 (0.33 to 0.78) | 0.64 (0.42 to 0.83) | 0.68 (0.49 to 0.86) |
| perfect search | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) | 1.00 (1.00 to 1.00) |

## structured search, minus grep (all questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| structured search | 0.05 (-0.03 to 0.14) | 0.02 (-0.08 to 0.13) | 0.11 (0.01 to 0.22) | 0.05 (-0.04 to 0.14) |

## structured search, minus fixed windows (all questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| structured search | 0.04 (-0.02 to 0.11) | -0.00 (-0.08 to 0.08) | 0.01 (-0.10 to 0.13) | 0.01 (-0.06 to 0.07) |

## structured search, tests last, minus grep, tests last (all questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| structured search, tests last | 0.08 (-0.01 to 0.18) | 0.14 (0.05 to 0.25) | 0.09 (0.01 to 0.18) | 0.17 (0.07 to 0.27) |

## structured search, tests last, minus fixed windows, tests last (all questions)

| Method | recall@1000 | recall@2000 | recall@4000 | file MRR |
|---|---|---|---|---|
| structured search, tests last | -0.03 (-0.11 to 0.05) | 0.03 (-0.09 to 0.15) | 0.02 (-0.05 to 0.11) | 0.05 (-0.00 to 0.11) |
