"""Nothing outside the repository, and no secret, may reach the tools or the database.

Fake secrets are assembled from pieces, so that secret scanners don't report this file.
"""

import os
import subprocess
import sys

import pytest
from mcp import Client

from codebase_mcp import index as index_module
from codebase_mcp.index import Index
from codebase_mcp.redaction import MARK, redact
from codebase_mcp.semantic import chunk_texts
from codebase_mcp.server import build_server

LETTERS = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0"
KEY_LINE = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQDf" + LETTERS[:12]
BEGIN, END = ("-----" + word + " RSA PRIVATE KEY-----" for word in ("BEGIN", "END"))

# (code, the part that must disappear)
SECRETS = {
    "aws": ('x = "{}"', "AKIA" + "ABCDEFGH12345678"),
    "github": ('x = "{}"', "ghp_" + LETTERS[:36]),
    "github_fine": ('x = "{}"', "github_pat_" + LETTERS + LETTERS),
    "gitlab": ('x = "{}"', "glpat-" + LETTERS[:20]),
    "openai": ('x = "{}"', "sk-proj-" + LETTERS),
    "anthropic": ("# try {}", "sk-ant-api03-" + LETTERS),
    "stripe": ('x = "{}"', "sk_live_" + LETTERS[:24]),
    "slack": ('x = "{}"', "xoxb-" + "123456789012-" + LETTERS[:24]),
    "slack_hook": ('x = "https://hooks.slack.com/services/{}"', "T000/B000/" + LETTERS[:24]),
    "google": ('x = "{}"', "AIza" + LETTERS[:35]),
    "jwt": ('x = "{}"', "eyJhbGciOiJI.eyJzdWIiOiIx." + LETTERS[:20]),
    "url": ('x = "postgresql://me:{}@db/app"', "hunter22"),
    "password": ('password = "{}"', "correct-horse"),
    "single_quotes": ("DB_PASSWORD='{}'", "hunter22"),
    "typed": ('db_password: str = "{}"', "hunter22"),
    "default": ('def connect(password="{}"): pass', "hunter22"),
    "dictionary": ('x = {{"password": "{}"}}', "hunter22"),
    "item": ('config["password"] = "{}"', "hunter22"),
    "environment": ('x = os.getenv("DB_PASSWORD", "{}")', "hunter22"),
    "next_line": ('API_KEY = (\n    "{}"\n)', LETTERS[:20]),
    "bytes": ('SECRET_KEY = b"{}"', LETTERS[:20]),
    "comparison": ('if token == "{}": pass', LETTERS[:20]),
    "docstring": ('def f():\n    """Use api_key="{}" here."""', LETTERS[:20]),
    "escaped": (r'x = "{{\"password\": \"{}\"}}"', "hunter22"),
    "comment": ("# password: {}", "hunter22"),
    "env_text": ('"""\nAPI_KEY={}\n"""', LETTERS[:20]),
    "bearer": ('x = "Bearer {}"', LETTERS[:20]),
    "basic": ('x = "Basic {}"', "dXNlcjpodW50ZXIyMg=="),
    "other_quote": ('password = "{}"', "it's-hunter22"),
    "annotated": ('password: Annotated[str, Field()] = "{}"', "hunter22"),
    "field": ('password: str = Field(default="{}")', "hunter22"),
    "secret_str": ('password = SecretStr("{}")', "hunter22"),
    "suffix": ('password_prod = "{}"', "hunter22"),
    "connection_string": ('x = "AccountName=a;AccountKey={}"', LETTERS + "=="),
    "url_query": ('x = "https://example.com/?token={}"', LETTERS[:20]),
    "url_user": ('x = "https://{}@example.com/a.git"', LETTERS[:24]),
    "private_key": (f'K = """{BEGIN}\n{{}}\nabCD12==\n{END}"""', KEY_LINE),
    "private_key_one_line": (f'K = "{BEGIN}\\n{{}}\\n{END}"', KEY_LINE),
    "private_key_pieces": (f'K = (\n    "{BEGIN}\\n"\n    "{{}}\\n"\n    "{END}"\n)', KEY_LINE),
}

ORDINARY = [
    'token_type = "bearer"',
    'TOKEN_URL = "https://example.com/oauth/token"',
    'password = input("Password: ")',
    'password = os.environ["DB_PASSWORD"]',
    'password = ""',
    'password_field = "password"',
    'names = ("CURLOPT_PASSWORD", "CURLOPT_PORT")',
    "connect(password=password1, token=token2_value)",
    "# the password is checked before the token expires",
    "if a.token == b.token: pass",
    'api_key = "your-key-here"',
    'secret = f"{prefix}{suffix}{more}"',
    'key = "customer_id"',
    "def verify_password(password: str, stored: str) -> bool: ...",
    'url = f"postgresql://{user}:{password}@{host}/{name}"',
    'url = "http://localhost:11434/api"',
    "task-force-and-risk-assessment-of-long-names",
    f'BEGIN = "{BEGIN}"\nEND = "{END}"\nreturn_this_value = compute(x)',
]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def root(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    subprocess.run(["git", "-C", str(path), "init", "-q"], check=True)
    return path


@pytest.fixture
def index(root, tmp_path):
    return Index(root, tmp_path / "index.db")


def paths(index):
    with index.connect() as db:
        return [path for (path,) in db.execute("SELECT path FROM files ORDER BY path")]


def database_bytes(index):
    """Everything on disk, including deleted pages and the write-ahead log."""
    return b"".join(p.read_bytes() for p in index.database.parent.glob(index.database.name + "*"))


@pytest.mark.parametrize("kind", SECRETS)
def test_secret_is_removed_and_lines_stay_put(kind):
    template, secret = SECRETS[kind]
    source = template.format(secret).encode()
    assert secret.encode() in source
    clean = redact(source)
    assert secret.encode() not in clean
    assert MARK.encode() in clean
    assert clean.count(b"\n") == source.count(b"\n")
    assert redact(clean) == clean


@pytest.mark.parametrize("source", ORDINARY)
def test_ordinary_code_is_untouched(source):
    assert redact(source.encode()) == source.encode()


def test_redaction_keeps_other_bytes():
    source = "nom = 'caf\u00e9'\r\npassword = 'motd\u00e9passe'\r\n".encode() + b"\xff\xfe"
    assert (
        redact(source) == "nom = 'caf\u00e9'\r\npassword = '[REDACTED]'\r\n".encode() + b"\xff\xfe"
    )


@pytest.mark.parametrize(
    "text",
    [
        '"password' * 20_000,
        BEGIN * 3_000,
        "a" * 200_000,
        "# password" * 20_000,
        "A_" * 100_000,
        "://" * 50_000,
    ],
)
def test_redaction_is_not_slow_on_hostile_input(text):
    code = "import sys; from codebase_mcp.redaction import redact; redact(sys.stdin.buffer.read())"
    command = [sys.executable, "-c", code]
    result = subprocess.run(command, input=text.encode(), timeout=10, check=False)
    assert result.returncode == 0


@pytest.mark.anyio
async def test_no_secret_reaches_the_tools_the_embeddings_or_the_disk(root, index):
    for kind, (template, secret) in SECRETS.items():
        body = template.format(secret)
        (root / f"{kind}.py").write_text(f"{body}\ndef find_{kind}(): pass\n", encoding="utf-8")
    replies = []
    async with Client(build_server(index)) as client:
        for kind in SECRETS:
            for tool, arguments in (
                ("search_code", {"query": f"{kind} password key token", "token_budget": 8000}),
                ("get_symbol", {"name": f"find_{kind}"}),
                ("get_file_outline", {"path": f"{kind}.py"}),
            ):
                result = await client.call_tool(tool, arguments)
                assert not result.is_error
                replies.append(result.content[0].text)
    with index.connect() as db:
        embedded = chunk_texts(db)[1]
    everything = "\n".join([*replies, *embedded]).encode() + database_bytes(index)
    assert MARK.encode() in everything
    for kind, (_, secret) in SECRETS.items():
        assert secret.encode() not in everything, kind


def test_secrets_stored_by_an_older_version_are_erased(root, index, monkeypatch):
    secret = SECRETS["github"][1]
    (root / "a.py").write_text("\n".join(f'x{i} = "{secret}"' for i in range(500)))
    with monkeypatch.context() as patch:
        patch.setattr(index_module, "_fingerprint", lambda: "older version")
        patch.setattr(index_module.redaction, "redact", lambda source: source)
        index.refresh()
    assert secret.encode() in database_bytes(index)
    index.refresh()
    assert secret.encode() not in database_bytes(index)


@pytest.mark.parametrize("name", [".env.py", ".ENV.py", "deploy/.env.local.py", ".ssh/keys.py"])
def test_secret_files_are_left_out(root, index, name):
    (root / name).parent.mkdir(exist_ok=True)
    (root / name).write_text("A = 1\n")
    (root / "environment.py").write_text("B = 1\n")
    assert index.refresh().blocked == (name,)
    assert paths(index) == ["environment.py"]


def test_a_file_in_utf16_cannot_hide_a_secret(root, index):
    (root / "a.py").write_text('password = "hunter22"\n', encoding="utf-16")
    assert index.refresh().blocked == ("a.py",)


def link_folder(link, target):
    """A junction on Windows, which needs no special rights, and a symbolic link elsewhere."""
    if os.name == "nt":
        command = ["cmd", "/c", "mklink", "/J", str(link), str(target)]
        subprocess.run(command, check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


def test_links_cannot_leave_the_repository(root, index, tmp_path):
    for outside in (tmp_path / "outside", tmp_path / "repo-other"):  # the second shares a prefix
        outside.mkdir()
        (outside / "private.py").write_text("PRIVATE = 1\n")
        link_folder(root / outside.name, outside)
    (root / "real").mkdir()
    (root / "real" / "a.py").write_text("A = 1\n")
    link_folder(root / "inside", root / "real")
    index.refresh()
    assert not [path for path in paths(index) if "private" in path]
    assert "real/a.py" in paths(index)


def test_file_links_cannot_leave_the_repository_or_reach_secrets(root, index, tmp_path):
    (tmp_path / "private.py").write_text("PRIVATE = 1\n")
    (root / ".env").write_text("PRIVATE=1\n")
    (root / "real.py").write_text("A = 1\n")
    try:
        (root / "outside.py").symlink_to(tmp_path / "private.py")
    except OSError:
        pytest.skip("Windows allows file links only in developer mode or as administrator")
    (root / "secret.py").symlink_to(root / ".env")
    (root / "inside.py").symlink_to(root / "real.py")
    index.refresh()
    assert paths(index) == ["inside.py", "real.py"]


def test_a_folder_replaced_by_a_link_is_forgotten(root, index, tmp_path):
    (root / "pkg").mkdir()
    (root / "pkg" / "a.py").write_text("A = 1\n")
    index.refresh()
    assert paths(index) == ["pkg/a.py"]
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, capture_output=True)
    (root / "pkg").rename(tmp_path / "moved")
    (tmp_path / "moved" / "a.py").write_text("SWAPPED = 1\n")
    link_folder(root / "pkg", tmp_path / "moved")
    index.refresh()
    assert paths(index) == []


@pytest.mark.parametrize(
    ("path", "real", "allowed"),
    [
        ("a.py", "a.py", True),
        ("..a/b.py", "..a/b.py", True),
        ("a.py", "../repo2/a.py", False),
        ("a.py", "../../etc/a.py", False),
        ("config.py", ".env", False),
        ("a.py", ".git/hooks/a.py", False),
    ],
)
def test_where_a_link_leads_decides(tmp_path, path, real, allowed):
    """File links need special rights on Windows, so their rule is checked directly."""
    root = os.path.realpath(tmp_path)
    assert index_module._allowed(root, path, os.path.normpath(os.path.join(root, real))) == allowed


@pytest.mark.anyio
async def test_callers_cannot_name_a_path_outside(root, index, tmp_path):
    (tmp_path / "private.py").write_text("def hidden(): pass\n")
    (root / "a.py").write_text("def shown(): pass\n")
    hostile = [
        "../private.py",
        "..\\private.py",
        "x/../../private.py",
        str(tmp_path / "private.py"),
        f"{root}/../private.py",
        f"//?/{tmp_path}/private.py",
        "file:///private.py",
        "a.py::$DATA",
        "a.py\0",
        "%' OR 1=1 --",
        "~/private.py",
    ]
    async with Client(build_server(index)) as client:
        for path in hostile:
            result = await client.call_tool("get_file_outline", {"path": path})
            assert result.is_error, path
            result = await client.call_tool("get_symbol", {"name": "hidden", "path": path})
            assert result.is_error, path
        result = await client.call_tool("get_file_outline", {"path": str(root / "a.py")})
        assert "shown" in result.content[0].text
