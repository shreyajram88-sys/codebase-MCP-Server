"""Edit a function while the server runs, then ask about it again.

    python demo/live_edit.py                       # about 30 seconds
    python demo/live_edit.py --fast                # without the pauses
    python demo/live_edit.py --record demo.gif     # needs: pip install pillow

It starts the real server on a temporary copy of this repository, so nothing of yours changes.
The times shown are measured during the run. Only the pauses between steps are added.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import anyio
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

REPO = Path(__file__).resolve().parent.parent
FILE = "src/codebase_mcp/redaction.py"
QUESTION = "which files are skipped because they hold secrets?"
OLD = 'parts[-1].startswith(".env")'
NEW = 'parts[-1].startswith((".env", ".netrc"))'

COLORS = {
    "title": ("1;36", "#56b6c2"),
    "command": ("1;37", "#ffffff"),
    "code": ("0", "#abb2bf"),
    "old": ("31", "#e06c75"),
    "new": ("1;32", "#98c379"),
    "note": ("33", "#e5c07b"),
}
Line = tuple[str, str]  # the kind of line, a key of COLORS, and its text


class Show:
    """Writes lines to the terminal, and remembers when each one appeared."""

    def __init__(self, fast: bool) -> None:
        self.fast = fast
        self.lines: list[Line] = []
        self.frames: list[tuple[int, float]] = []  # lines visible, and seconds to hold them

    def add(self, kind: str, text: str, hold: float = 0) -> None:
        self.lines.append((kind, text))
        self.frames.append((len(self.lines), hold))
        start, end = (f"\033[{COLORS[kind][0]}m", "\033[0m") if sys.stdout.isatty() else ("", "")
        sys.stdout.write(f"{start}{text}{end}\n")
        sys.stdout.flush()
        if not self.fast:
            time.sleep(hold)


async def search(client: Client) -> tuple[list[str], str]:
    """The best match, and a line about how long the search took."""
    started = time.perf_counter()
    result = await client.call_tool("search_code", {"query": QUESTION, "token_budget": 2000})
    taken = (time.perf_counter() - started) * 1000
    text = result.content[0].text
    how = "by words" if "lexical_only:" in text else "by words and meaning"
    return text.split("\n\n")[0].splitlines(), f"{taken:.0f} ms, searched {how}"


def prepare(folder: Path) -> tuple[Path, int, StdioServerParameters]:
    """A copy of this repository, already indexed, as the demo is about what an edit does."""
    copy = folder / "project"
    clone = ["git", "clone", "-q", "--no-hardlinks", str(REPO), str(copy)]
    subprocess.run(clone, check=True)
    shutil.rmtree(copy / "demo")  # or a search by words finds the question in this script
    env = {**os.environ, "USERPROFILE": str(folder), "HOME": str(folder)}
    command = [sys.executable, "-m", "codebase_mcp", "index", str(copy)]
    subprocess.run(command, env=env, check=True, capture_output=True)
    arguments = ["-m", "codebase_mcp", "--repo", str(copy)]
    server = StdioServerParameters(command=sys.executable, args=arguments, env=env)
    return copy / FILE, len(list(copy.rglob("*.py"))), server


async def play(show: Show, path: Path, files: int, server: StdioServerParameters) -> None:
    async with Client(stdio_client(server)) as client:
        for _ in range(20):  # let the embedding model load, if there is one
            if "meaning" in (await search(client))[1]:
                break
            await anyio.sleep(0.5)

        show.add("title", f"Codebase MCP: a live server on {files} Python files", 2.5)
        show.add("code", "")
        show.add("title", "1. Ask in plain words")
        show.add("command", f'> search_code("{QUESTION}")', 1.5)
        before, note = await search(client)
        for line in before:
            show.add("code", f"  {line}")
        show.add("note", f"  {note}", 6)

        show.add("code", "")
        show.add("title", f"2. Edit that function in {FILE}", 1)
        source = path.read_text(encoding="utf-8")
        if source.count(OLD) != 1:
            raise SystemExit(f"{FILE} has changed, so this demo needs a new edit.")
        show.add("old", f"  - {OLD}", 1)
        show.add("new", f"  + {NEW}", 1)
        path.write_text(source.replace(OLD, NEW), encoding="utf-8", newline="\n")
        show.add("code", "  Saved. Nothing else tells the server.", 4)

        show.add("code", "")
        show.add("title", "3. Ask the same question at once")
        show.add("command", f'> search_code("{QUESTION}")', 1.5)
        after, note = await search(client)
        for line in after:
            show.add("new" if NEW in line else "code", f"  {line}")
        show.add("note", f"  {note}", 5)
        show.add("code", "")
        if not any(NEW in line for line in after):
            raise SystemExit("The edit is missing from the answer.")
        show.add("title", "The answer has the edit. Every file is checked before each answer.", 6)


def record(show: Show, output: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype("consola.ttf", 18)
    wide, high, margin = font.getlength("x"), 24, 20
    width = int(max(len(text) for _, text in show.lines) * wide) + 2 * margin
    size = (width, len(show.lines) * high + 2 * margin)
    canvas = Image.new("RGB", size, "#1e2127")
    draw = ImageDraw.Draw(canvas)
    images, durations = [], []
    drawn = 0
    for visible, hold in show.frames:
        for number in range(drawn, visible):
            kind, text = show.lines[number]
            draw.text((margin, margin + number * high), text, COLORS[kind][1], font)
        drawn = visible
        if hold:
            images.append(canvas.quantize(32))
            durations.append(int(hold * 1000))
    images[0].save(
        output, save_all=True, append_images=images[1:], duration=durations, loop=0, optimize=True
    )
    seconds, kilobytes = sum(durations) / 1000, output.stat().st_size / 1024
    sys.stdout.write(f"{output}: {seconds:.0f} seconds, {kilobytes:.0f} KB, {size}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Edit a function, then ask about it again.")
    parser.add_argument("--fast", action="store_true", help="leave out the pauses")
    parser.add_argument("--record", type=Path, metavar="GIF", help="also save an animation")
    arguments = parser.parse_args()
    show = Show(fast=arguments.fast or arguments.record is not None)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        anyio.run(play, show, *prepare(Path(folder)))
    if arguments.record:
        record(show, arguments.record)


if __name__ == "__main__":
    main()
