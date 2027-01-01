"""Token counts. cl100k_base is a stand-in: Claude's own tokenizer is not public."""

from functools import cache

import tiktoken

_ENCODING = tiktoken.get_encoding("cl100k_base")


@cache
def count(line: str) -> int:
    """Tokens in one line, including its newline."""
    return len(_ENCODING.encode_ordinary(line + "\n"))
