"""MCP tools. Never write to stdout here: it carries the protocol."""

from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from codebase_mcp import search
from codebase_mcp.index import Index, IndexingError

INSTRUCTIONS = """\
Searches the Python code of one git repository. Results always match the files on disk.
Use search_code to find code by behaviour, get_symbol when you know a name, and
get_file_outline to see what a file defines. Use grep for exact strings or other languages."""

Budget = Annotated[int, Field(ge=200, le=8000, description="Most tokens of code to return.")]
READ_ONLY = ToolAnnotations(read_only_hint=True)


def build_server(index: Index) -> MCPServer:
    server = MCPServer("codebase-mcp", version=version("codebase-mcp"), instructions=INSTRUCTIONS)

    @contextmanager
    def fresh() -> Iterator:
        """A connection to the index, updated to match the files first."""
        try:
            index.refresh()
        except IndexingError as error:
            raise ToolError(str(error)) from error
        with index.connect() as db:
            yield db

    def relative(path: str) -> str:
        """Accept absolute paths and backslashes. The result is only looked up in the index."""
        given = Path(path)
        if given.is_absolute() and given.is_relative_to(index.root):
            given = given.relative_to(index.root)
        return given.as_posix()

    @server.tool(annotations=READ_ONLY, structured_output=False)
    def search_code(query: str, token_budget: Budget = 2000) -> str:
        """Find code by what it does, in plain words or by name. Returns the best-matching
        functions and classes with their code, most relevant first."""
        with fresh() as db:
            hits = search.rank(db, query)
            return search.render(db, hits, token_budget) or "No matches. Try other words."

    @server.tool(annotations=READ_ONLY, structured_output=False)
    def get_symbol(name: str, path: str | None = None, token_budget: Budget = 2000) -> str:
        """Get every definition of a function, method or class, with its code. The name may be
        qualified, such as "Index.search". Give a path to choose between files."""
        with fresh() as db:
            hits = search.find_symbol(db, name.strip(), relative(path) if path else None)
            if not hits:
                raise ToolError(f"No symbol named {name!r}. Try search_code.")
            listing = ""
            if len(hits) > 1:
                places = [f"{h.path}:{h.start} {h.symbol}" for h in hits]
                listing = "\n".join([f"{len(hits)} definitions:", *places[:30]]) + "\n\n"
            room = token_budget - int(len(listing.encode()) / search.BYTES_PER_TOKEN)
            return (listing + search.render(db, hits, room)).strip()

    @server.tool(annotations=READ_ONLY, structured_output=False)
    def get_file_outline(path: str) -> str:
        """List the classes and functions in one Python file, with line ranges but no bodies."""
        with fresh() as db:
            entries = search.outline(db, relative(path))
            if entries is None:
                raise ToolError(f"{path!r} is not an indexed Python file in this repository.")
            lines = [f"{'  ' * d}{sig}  [{start}-{end}]" for d, start, end, sig in entries]
            return "\n".join(lines) or "This file defines no classes or functions."

    return server
