"""Keep secrets out of the index.

Files are filtered and redacted before anything is stored, so the database, the embeddings and
the tools never see the original value. Detection is by known formats and telling names. A
secret with neither, such as a random string called `x`, is not recognised.
"""

import re
from pathlib import PurePath

MARK = "[REDACTED]"
_SECRET_FOLDERS = {".aws", ".azure", ".gnupg", ".kube", ".ssh"}

_TOKEN = re.compile(
    r"""(?<![A-Za-z0-9])(?:
      (?:AKIA|ASIA)[A-Z0-9]{16}                            # AWS key id
    | gh[pousr]_[A-Za-z0-9]{30,} | github_pat_\w{30,}      # GitHub
    | glpat-[\w-]{20,}                                     # GitLab
    | sk-[\w-]{20,}                                        # OpenAI, Anthropic and others
    | (?:sk|rk)_(?:live|test)_\w{16,} | whsec_\w{16,}      # Stripe
    | xox[a-z]-[\w-]{10,} | xapp-[\w-]{10,}                # Slack
    | AIza[\w-]{35}                                        # Google
    | hf_[A-Za-z0-9]{30,} | npm_[A-Za-z0-9]{30,} | pypi-[\w-]{50,}
    | eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]*                   # JSON Web Token
    )""",
    re.VERBOSE | re.ASCII,
)
_SLACK_HOOK = re.compile(r"(hooks\.slack\.com/services/)[\w/-]+", re.ASCII)
_URL_PASSWORD = re.compile(r"(://[^\s:/@'\"]{0,100}:)([^\s/@'\"{}<>$%]{1,200})(?=@)")

_PRIVATE_KEY = re.compile(
    r"(-----BEGIN [A-Z ]{0,30}PRIVATE KEY(?: BLOCK)?-----)(.{0,20000}?)"
    r"(?=-----END [A-Z ]{0,30}PRIVATE KEY|-----BEGIN |\Z)",
    re.DOTALL,
)
_KEY_DATA = re.compile(
    r"[A-Za-z0-9+/=]{20,}"
    # The short last line of a key. Words such as `return` have no capital, digit or "=".
    r"|^(?P<before>[ \t]*[\"']?)(?=[a-z/+]*[A-Z0-9=])[A-Za-z0-9+/=]+(?=(?:\\n)?[\"']?[ \t,)]*\r?$)",
    re.MULTILINE,
)

_NAME = r"(?P<name>[\w-]{0,60}?(?P<kind>passw(?:or)?d|passphrase|pwd|secret|token|credentials?|"
_NAME += r"(?:api|access|private|secret|auth|account|encryption|signing)[_-]?key))"
_VALUE = r"[rbfuRBFU]{0,2}(?P<quote>\"{3}|'{3}|\"|')(?P<value>[^\s\"']{6,2000})(?P=quote)"
_ASSIGNED = re.compile(
    rf"(?<![\w-]){_NAME}"
    r"(?:[\"']?\]?[ \t]*(?::[ \t]*[\w.\[\]| ]{1,40})?[ \t]*(?::=|==?|:)[ \t]*\(?\s{0,80}"
    r"|[\"'][ \t]*,\s{0,80})"  # getenv("DB_PASSWORD", "default")
    rf"{_VALUE}",
    re.IGNORECASE | re.ASCII,
)


def is_secret_path(path: str) -> bool:
    """Files that exist to hold secrets, whatever they contain."""
    parts = PurePath(path.lower()).parts
    return parts[-1].startswith(".env") or not _SECRET_FOLDERS.isdisjoint(parts)


def redact(source: bytes) -> bytes:
    """Replace secret values. Every line stays where it was, so line numbers remain right."""
    code = source.decode("latin-1")  # one character per byte, so nothing is lost
    code = _PRIVATE_KEY.sub(lambda m: m[1] + _KEY_DATA.sub(_hide_key_data, m[2]), code)
    code = _TOKEN.sub(MARK, code)
    code = _SLACK_HOOK.sub(rf"\1{MARK}", code)
    code = _URL_PASSWORD.sub(rf"\1{MARK}", code)
    return _ASSIGNED.sub(_hide_value, code).encode("latin-1")


def _hide_key_data(match: re.Match) -> str:
    return (match["before"] or "") + MARK


def _hide_value(match: re.Match) -> str:
    value = match["value"]
    if MARK in value or value.startswith(("http://", "https://", "$", "{", "<", "%")):
        return match[0]
    password = match["kind"].lower().startswith("pass") or match["kind"].lower() == "pwd"
    random = len(value) >= 12 and re.search(r"\d", value) and re.search(r"[A-Za-z]", value)
    if not (password or random or len(value) >= 32):
        return match[0]  # an ordinary word, such as token = "bearer"
    start = match.start("value") - match.start()
    return match[0][:start] + MARK + match[0][start + len(value) :]
