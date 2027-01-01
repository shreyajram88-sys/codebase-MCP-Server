"""Run the MCP server, or `python -m codebase_mcp index PATH` to build an index."""

import argparse
import os
import sys
from pathlib import Path

from codebase_mcp.index import Index, IndexingError
from codebase_mcp.semantic import EmbeddingError, Semantic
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
    parser.add_argument(
        "--no-embeddings",
        action="store_true",
        help="search by keywords only, without Ollama",
    )
    commands = parser.add_subparsers(dest="command")
    index = commands.add_parser("index", help="build or update the index of a git repository")
    index.add_argument("path", type=Path)
    arguments = parser.parse_args()
    if arguments.command != "index":
        repo = Index(arguments.repo)
        build_server(repo, None if arguments.no_embeddings else Semantic(repo)).run()
        return 0
    target = Index(arguments.path)
    try:
        report = target.refresh()
    except IndexingError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    sys.stdout.write(f"{report}\n{target.database}\n")
    if not arguments.no_embeddings:
        try:
            sys.stdout.write(f"{Semantic(target).build()} chunks have embeddings\n")
        except EmbeddingError as error:
            sys.stderr.write(f"No embeddings, so searches will use keywords only: {error}.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
