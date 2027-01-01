"""Run the MCP server, or `python -m codebase_mcp index PATH` to build an index."""

import argparse
import os
import sys
from pathlib import Path

from codebase_mcp.index import Index, IndexingError
from codebase_mcp.server import build_server


def main() -> int:
    parser = argparse.ArgumentParser(prog="codebase_mcp")
    parser.add_argument(
        "--repo",
        type=Path,
        # Claude Code sets this variable to the folder it was opened in.
        default=Path(os.environ.get("CLAUDE_PROJECT_DIR") or "."),
        help="the repository to serve (default: the open project, or the current folder)",
    )
    commands = parser.add_subparsers(dest="command")
    index = commands.add_parser("index", help="build or update the index of a git repository")
    index.add_argument("path", type=Path)
    arguments = parser.parse_args()
    if arguments.command != "index":
        build_server(Index(arguments.repo)).run()
        return 0
    target = Index(arguments.path)
    try:
        report = target.refresh()
    except IndexingError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{report}\n{target.database}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
