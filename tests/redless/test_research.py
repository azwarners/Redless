import sys
from types import SimpleNamespace

import pytest

from redless.temporal import clock_context, TEMPORAL_INSTRUCTIONS
from redless.research.search import web_search


def test_clock_timezone():
    clock = clock_context("America/Phoenix")
    assert clock["local_time"].endswith("-07:00")
    assert clock["timezone"] == "America/Phoenix"
    assert clock["utc_time"].endswith("+00:00")


def test_timestamp_is_captured_once_per_assignment(monkeypatch):
    from copy import deepcopy
    from minisweagent.agents.default import DefaultAgent
    from minisweagent.environments.local import LocalEnvironment
    from minisweagent.models.llama_cpp_model import LlamaCppModel

    times = iter([
        {"weekday": "Monday", "local_time": "2026-11-30T12:00:00-07:00",
         "utc_time": "2026-11-30T19:00:00+00:00", "timezone": "America/Phoenix"},
        {"weekday": "Monday", "local_time": "2026-11-30T13:00:00-07:00",
         "utc_time": "2026-11-30T20:00:00+00:00", "timezone": "America/Phoenix"},
    ])
    monkeypatch.setattr("redless.temporal.clock_context", lambda tz: next(times))
    model = LlamaCppModel(model_name="fixture")
    requests = []

    def query(messages):
        requests.append(deepcopy(messages))
        final = len(requests) != 1
        return {"role": "assistant", "content": "answer" if final else "working",
                "extra": {"is_final": final, "final_text": "answer" if final else "", "actions": []}}

    monkeypatch.setattr(model, "query", query)
    agent = DefaultAgent(model=model, env=LocalEnvironment(),
                         system_template="Static instructions", instance_template="{{task}}",
                         timezone="America/Phoenix")
    agent.run("first assignment")
    agent.run("second assignment")
    assert requests[0][:2] == requests[1][:2]
    assert requests[0][0] == requests[2][0]
    assert requests[0][0]["content"] == "Static instructions\n\n" + TEMPORAL_INSTRUCTIONS
    assert requests[0][1]["content"].startswith("[Redless runtime metadata — assignment start]")
    assert "12:00:00" in requests[0][1]["content"]
    assert "13:00:00" in requests[2][1]["content"]
    assert requests[0][1]["content"].endswith("first assignment")
    assert requests[2][1]["content"].endswith("second assignment")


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
