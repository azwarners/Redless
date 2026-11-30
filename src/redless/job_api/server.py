"""Thin FastMCP adapter. Never starts inference or exposes raw queue records."""

import argparse
import json
import os
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.server.auth import StaticTokenVerifier
from fastmcp.server.dependencies import get_access_token

from redless.job_api.config import load_settings
from redless.job_api.service import JobService


def build_server(service: JobService, *, tokens: dict[str, str] | None = None,
                 local_client: str | None = None) -> FastMCP:
    if (tokens is None) == (local_client is None):
        raise ValueError("choose HTTP tokens or an explicit local client")
    if local_client is not None and local_client not in service.settings.clients:
        raise ValueError("unknown local client")
    if tokens is not None:
        if not tokens or any(len(token) < 32 or client not in service.settings.clients
                             for token, client in tokens.items()):
            raise ValueError("configure strong tokens for known clients")
        auth = StaticTokenVerifier(tokens={
            token: {"client_id": client, "scopes": []} for token, client in tokens.items()
        })
    else:
        auth = None
    mcp = FastMCP("Redless", auth=auth)

    def caller() -> str:
        if local_client is not None:
            return local_client
        token = get_access_token()
        if token is None or token.client_id not in service.settings.clients:
            raise PermissionError("authentication required")
        return token.client_id

    @mcp.tool
    def list_profiles() -> list[dict]:
        """Discover authorized execution profiles and their available native tools."""
        return service.list_profiles(caller())

    @mcp.tool
    def submit_task(task: str, profile: str, allowed_tools: list[str]) -> dict:
        """Queue a task and return immediately. Use an explicit tool list, possibly empty."""
        return service.submit_task(caller(), task, profile, allowed_tools)

    @mcp.tool
    def get_task_status(task_id: str) -> dict:
        """Check a previously submitted task without waiting for inference."""
        return service.get_task_status(caller(), task_id)

    @mcp.tool
    def get_task_result(task_id: str) -> dict:
        """Retrieve the saved outcome; result is null until available."""
        return service.get_task_result(caller(), task_id)

    @mcp.tool
    def cancel_task(task_id: str) -> dict:
        """Request cancellation; running execution may take time to stop."""
        return service.cancel_task(caller(), task_id)

    @mcp.tool
    def list_tasks(limit: int = 20) -> list[dict]:
        """List your recent tasks from the latest 1000 queue records."""
        return service.list_tasks(caller(), limit)

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the Redless job interface")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--transport", choices=["http", "stdio"], default="http")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--local-client")
    args = parser.parse_args()
    service = JobService(load_settings(args.config))
    if args.transport == "stdio":
        if not args.local_client:
            parser.error("stdio requires --local-client")
        build_server(service, local_client=args.local_client).run(transport="stdio")
    else:
        if args.local_client:
            parser.error("--local-client is only for stdio")
        tokens = json.loads(os.environ.get("REDLESS_MCP_TOKENS", "{}"))
        if not isinstance(tokens, dict):
            parser.error("REDLESS_MCP_TOKENS must be a JSON object")
        build_server(service, tokens=tokens).run(transport="http", host=args.host, port=args.port)
