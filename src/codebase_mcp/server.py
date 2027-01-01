"""MCP tools. Never write to stdout here: it carries the protocol."""

from importlib.metadata import version

from mcp.server import MCPServer
from pydantic import BaseModel

VERSION = version("codebase-mcp")

server = MCPServer("codebase-mcp", version=VERSION)


class Health(BaseModel):
    status: str
    version: str


@server.tool()
def health() -> Health:
    """Check that the codebase-mcp server is running and report its version."""
    return Health(status="ok", version=VERSION)
