"""Independent, loopback-only read-only research MCP service."""

import argparse
import os
from zoneinfo import ZoneInfo

from fastmcp import FastMCP
from fastmcp.server.auth import StaticTokenVerifier

from redless.temporal import clock_context
from .search import web_search


def build_server(token: str, timezone_name: str = "UTC") -> FastMCP:
    if len(token) < 32:
        raise ValueError("research service requires a strong bearer token")
    ZoneInfo(timezone_name)
    server = FastMCP("Redless Research", auth=StaticTokenVerifier(tokens={
        token: {"client_id": "redless-worker", "scopes": ["research"]},
    }))

    @server.tool
    def search_web(query: str, max_results: int = 5) -> dict:
        """Search the public web. Return titles, URLs and unverified snippets."""
        return web_search(query, max_results)

    @server.tool
    def get_current_time() -> dict:
        """Read the trusted server clock in the administrator-configured timezone."""
        return clock_context(timezone_name)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local research MCP tools")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--timezone", default="UTC")
    args = parser.parse_args()
    token = os.environ.get("REDLESS_RESEARCH_TOKEN", "")
    build_server(token, args.timezone).run(transport="http", host="127.0.0.1", port=args.port)
