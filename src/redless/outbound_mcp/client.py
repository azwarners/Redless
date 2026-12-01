"""Synchronous bridge to short-lived FastMCP HTTP client sessions."""

import asyncio
import json
import os
import threading

from .config import RemoteTool


class OutboundToolError(RuntimeError):
    pass


class MCPTools:
    def __init__(self, catalog: dict[str, RemoteTool], allowed: frozenset[str], cancellation: threading.Event):
        self.catalog = {name: spec for name, spec in catalog.items() if name in allowed}
        self.cancellation = cancellation
        self.definitions: list[dict] = []

    @staticmethod
    def _client(spec: RemoteTool):
        from fastmcp import Client
        token = os.environ.get(spec.token_env) if spec.token_env else None
        if spec.token_env and not token:
            raise OutboundToolError("configured MCP credential is missing")
        return Client(spec.url, auth=token, timeout=spec.timeout_seconds)

    def _check(self):
        if self.cancellation.is_set():
            raise OutboundToolError("task cancellation requested")

    async def _discover(self, alias: str, spec: RemoteTool) -> dict:
        async with self._client(spec) as client:
            tools = await client.list_tools()
            tool = next((tool for tool in tools if tool.name == spec.remote_name), None)
            if tool is None:
                raise OutboundToolError("configured MCP tool was not found")
            schema = tool.inputSchema
            if not isinstance(schema, dict) or schema.get("type") != "object":
                raise OutboundToolError("MCP tool requires an object input schema")
            return {"type": "function", "function": {
                "name": alias, "description": tool.description or alias, "parameters": schema,
            }}

    def discover(self) -> list[dict]:
        for alias, spec in self.catalog.items():
            self._check()
            try:
                self.definitions.append(asyncio.run(asyncio.wait_for(
                    self._discover(alias, spec), spec.timeout_seconds)))
            except Exception:
                raise OutboundToolError(f"MCP discovery failed for {alias}") from None
        return self.definitions

    async def _invoke(self, spec: RemoteTool, arguments: dict):
        async with self._client(spec) as client:
            return await client.call_tool(spec.remote_name, arguments)

    def execute(self, alias: str, arguments: dict) -> dict:
        self._check()
        if alias not in self.catalog or not isinstance(arguments, dict):
            raise OutboundToolError("external tool not authorized or invalid arguments")
        if len(json.dumps(arguments, allow_nan=False)) > 100000:
            raise OutboundToolError("MCP arguments exceed size limit")
        spec = self.catalog[alias]
        try:
            result = asyncio.run(asyncio.wait_for(self._invoke(spec, arguments), spec.timeout_seconds))
            # Only structured/text data is forwarded. Binary resources are omitted.
            structured = getattr(result, "structured_content", None)
            text = [item.text for item in result.content if getattr(item, "type", None) == "text"]
            output = json.dumps({"structured": structured, "text": text}, ensure_ascii=False)
            if len(output) > spec.max_output_chars:
                output = output[:spec.max_output_chars] + "\n[external result truncated]"
            return {"output": output, "returncode": 1 if getattr(result, "is_error", False) else 0,
                    "exception_info": None}
        except Exception:
            # Do not retry a potentially side-effecting remote call, or leak transport secrets.
            return {"output": "External tool failed or timed out; remote outcome may be unknown.",
                    "returncode": 1, "exception_info": "MCP call failed"}
