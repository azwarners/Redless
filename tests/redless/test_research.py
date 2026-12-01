import sys
from types import SimpleNamespace

import pytest

from redless.temporal import clock_context, temporal_messages
from redless.research.search import web_search


def test_clock_timezone():
    clock = clock_context("America/Phoenix")
    assert clock["local_time"].endswith("-07:00")
    assert clock["timezone"] == "America/Phoenix"
    assert clock["utc_time"].endswith("+00:00")


def test_refresh_does_not_mutate_history(monkeypatch):
    messages = [{"role": "system", "content": "Static instructions"},
                {"role": "user", "content": "What day is it?"}]
    first = temporal_messages(messages, "UTC")
    assert "Trusted execution-environment time" in first[0]["content"]
    assert messages[0]["content"] == "Static instructions"
    assert first[1] == messages[1]
    assert temporal_messages(messages, "UTC")[0]["content"].count("Trusted execution-environment") == 1


def test_search_bounds_and_links(monkeypatch):
    class FakeDDGS:
        def __init__(self, **kwargs):
            pass

        def text(self, query, **kwargs):
            assert kwargs["backend"] == "duckduckgo"
            return [
                {"title": "Example", "href": "https://example.com", "body": "a" * 2000},
                {"title": "bad", "href": "file:///etc/passwd", "body": "bad"},
            ]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    result = web_search("example")
    assert len(result["results"]) == 1
    assert len(result["results"][0]["snippet"]) == 1200
    assert result["searched_at"]
    with pytest.raises(ValueError):
        web_search("x", 11)


def test_research_tools_discovery():
    pytest.importorskip("fastmcp")
    import asyncio
    from fastmcp import Client
    from redless.research.server import build_server

    async def check():
        async with Client(build_server("x" * 64, "America/Phoenix")) as client:
            tools = await client.list_tools()
            assert {tool.name for tool in tools} == {"search_web", "get_current_time"}
            result = await client.call_tool("get_current_time", {})
            assert "America/Phoenix" in str(result)

    asyncio.run(check())
