"""Run the MCP server, or `python -m codebase_mcp index PATH` to build an index."""

import argparse
import sys
from pathlib import Path

from codebase_mcp.index import Index, IndexingError
from codebase_mcp.server import server


def main() -> int:
    parser = argparse.ArgumentParser(prog="codebase_mcp")
    commands = parser.add_subparsers(dest="command")
    index = commands.add_parser("index", help="build or update the index of a git repository")
    index.add_argument("path", type=Path)
    arguments = parser.parse_args()
    if arguments.command != "index":
        server.run()
        return 0
    try:
        target = Index(arguments.path)
        report = target.refresh()
    except IndexingError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{report}\n{target.database}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
