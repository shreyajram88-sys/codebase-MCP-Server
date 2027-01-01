# Why keyword search missed answers

Development questions, 4,000 tokens. 106 of 170 answers were missed.
Regenerate with `python -m eval.misses`.

The reasons in `eval/miss_labels.json` are one reader's judgement, made after seeing
the results:

- **vocabulary:** the function does what the question describes, in other words.
- **ranking:** it shares useful words with the question but came too late or was cut off.
- **not described:** the commit changed it, but the question gives no hint of it.

| Questions | Reason | Missed | Of those, no shared word |
|---|---|---|---|
| All | vocabulary | 30 | 13 |
| All | ranking | 20 | 0 |
| All | not described | 56 | 29 |
| Commits | vocabulary | 20 | 7 |
| Commits | ranking | 20 | 0 |
| Commits | not described | 56 | 29 |
| Handwritten | vocabulary | 10 | 6 |
| Handwritten | ranking | 0 | 0 |
| Handwritten | not described | 0 | 0 |

## The most that fixing a reason could gain

Mean recall if every such miss were found and nothing else were lost. Real gains are smaller.

| Questions | Now | Vocabulary, no shared word | All vocabulary | All ranking |
|---|---|---|---|---|
| All | 0.47 | 0.57 | 0.70 | 0.56 |
| Commits | 0.38 | 0.43 | 0.53 | 0.51 |
| Handwritten | 0.64 | 0.85 | 1.00 | 0.64 |
