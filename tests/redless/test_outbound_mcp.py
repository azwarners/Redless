import json
import threading
from types import SimpleNamespace

import pytest

from minisweagent.models.utils.actions_toolcall import NativeToolSelection, parse_toolcall_actions
from redless.outbound_mcp.client import MCPTools, OutboundToolError
from redless.outbound_mcp.config import RemoteTool, validate_tool_names


def test_catalog_rejects_unknown_and_colliding_names():
    spec = RemoteTool(url="http://localhost:8765/mcp", remote_name="search")
    assert validate_tool_names(["mcp_search"], {"mcp_search": spec}) == {"mcp_search"}
    with pytest.raises(ValueError):
        validate_tool_names(["mcp_other"], {"mcp_search": spec})
    with pytest.raises(ValueError):
        validate_tool_names([], {"bash": spec})


def test_advertise_and_parse_only_selected_external_tools():
    model = NativeToolSelection()
    model.set_allowed_tools([])
    model.set_external_tools([{"type": "function", "function": {"name": "mcp_search"}}])
    request = {"tools": ["stale"], "tool_choice": "required"}
    model.apply_tool_selection(request)
    assert len(request["tools"]) == 1
    assert "tool_choice" not in request
    call = SimpleNamespace(id="1", function=SimpleNamespace(name="mcp_search", arguments='{"query":"x"}'))
    actions = parse_toolcall_actions([call], format_error_template="{{ error }}",
                                     external_names=model.external_tool_names())
    assert actions == [{"tool": "mcp_search", "arguments": {"query": "x"}, "tool_call_id": "1"}]


def test_dispatch_allowlist_and_argument_isolation(monkeypatch):
    spec = RemoteTool(url="http://localhost/mcp", remote_name="search")
    tools = MCPTools({"mcp_search": spec, "mcp_other": spec}, frozenset({"mcp_search"}), threading.Event())

    async def invoke(spec, args):
        assert args == {"query": "hello", "tool": "bash"}
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="answer")],
                               structured_content=None, is_error=False)

    monkeypatch.setattr(tools, "_invoke", invoke)
    assert json.loads(tools.execute("mcp_search", {"query": "hello", "tool": "bash"})["output"])["text"] == ["answer"]
    with pytest.raises(OutboundToolError):
        tools.execute("mcp_other", {})
    tools.cancellation.set()
    with pytest.raises(OutboundToolError):
        tools.execute("mcp_search", {})


def test_real_fastmcp_discovery_and_call(monkeypatch):
    fastmcp = pytest.importorskip("fastmcp")
    server = fastmcp.FastMCP("fixture")

    @server.tool
    def echo(query: str) -> str:
        return query

    spec = RemoteTool(url="http://localhost/mcp", remote_name="echo")
    tools = MCPTools({"mcp_echo": spec}, frozenset({"mcp_echo"}), threading.Event())
    monkeypatch.setattr(tools, "_client", lambda spec: fastmcp.Client(server))
    assert tools.discover()[0]["function"]["name"] == "mcp_echo"
    assert "hello" in tools.execute("mcp_echo", {"query": "hello"})["output"]
