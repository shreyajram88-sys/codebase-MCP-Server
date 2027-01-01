"""Text preparation shared by the index and the evaluation baselines."""

import re


def split_identifiers(text: str) -> str:
    """Append the parts of compound names: "VerityTarget" also becomes "Verity Target"."""
    parts = []
    for name in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)):
        pieces = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)
        if len(pieces) > 1:
            parts += pieces
    return f"{text}\n{' '.join(sorted(parts))}"
