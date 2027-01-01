"""Random Python-like text. Edits often break the syntax, as half-finished edits do."""

import random

WORDS = ("load", "save", "Index", "http_target", "parse", "VerityTarget", "é", "run")


def random_lines(rng: random.Random, depth: int = 0) -> list[str]:
    pad = "    " * depth
    lines = []
    for _ in range(rng.randint(1, 3)):
        word = rng.choice(WORDS)
        kind = rng.randint(0, 7 if depth < 3 else 3)
        if kind == 0:
            lines.append(f"{pad}{word} = {rng.randint(0, 99)}")
        elif kind == 1:
            lines.append(f"{pad}# {word} {rng.randint(0, 99)}")
        elif kind == 2:
            lines.append("")
        elif kind == 3:
            lines += [f'{pad}"""{word}', f'{pad}{rng.randint(0, 99)}"""']
        elif kind == 4:
            lines += [f"{pad}if {word}:", *random_lines(rng, depth + 1)]
        elif kind == 5:
            lines += [f"{pad}class {word}:", *random_lines(rng, depth + 1)]
        else:
            lines += [f"{pad}@{word}"] * rng.randint(0, 1)
            lines += [f"{pad}def {word}(a, b={rng.randint(0, 9)}):", *random_lines(rng, depth + 1)]
    return lines


def random_source(rng: random.Random) -> str:
    lines = [line for _ in range(rng.randint(1, 4)) for line in random_lines(rng)]
    if rng.random() < 0.1:
        lines += [f"    row_{i} = {i}" for i in range(400)]
    for _ in range(rng.randint(0, 2)):
        lines.insert(
            rng.randint(0, len(lines)), rng.choice(['"""', "def (", ")", "class X", "  ]"])
        )
    return "\n".join(lines) + rng.choice(["", "\n"])
