import threading

import pytest

pytest.importorskip("hoogetzwutnext")

from redless.job_api.config import Settings
from redless.job_api.service import JobService
from redless.job_api.worker import RedlessBackend


@pytest.fixture
def service(tmp_path):
    return JobService(Settings(
        database=tmp_path / "queue.db", workspace_root=tmp_path / "runs",
        profiles={"research": {"lane": "cpu", "model_profile": "slow_local.yaml", "allowed_tools": ["read_text"]}},
        clients={"rosie": ["research"], "claudia": ["research"]},
    ))


def test_submit_and_access_control(service):
    job = service.submit_task("rosie", "research", "research", [])
    task_id = job["task_id"]
    assert job["state"] == "queued"
    assert service.get_task_result("rosie", task_id)["result"] is None
    assert service.list_tasks("claudia") == []
    for method in (service.get_task_status, service.get_task_result, service.cancel_task):
        with pytest.raises(PermissionError):
            method("claudia", task_id)
    with pytest.raises(PermissionError):
        service.submit_task("rosie", "run", "research", ["bash"])
    assert service.cancel_task("rosie", task_id)["state"] == "cancelled"


def test_worker_revalidates_revoked_permissions(service):
    job = service.submit_task("rosie", "research", "research", ["read_text"])
    claimed = service.queue.claim("worker", lane="cpu")
    service.settings.profiles["research"].allowed_tools.clear()
    outcome = RedlessBackend(service.settings).execute(claimed, threading.Event())
    assert outcome.state == "failed"
    assert outcome.result["error"]["code"] == "job_policy_denied"
    assert not service.settings.workspace_root.exists()
    assert claimed.id == job["task_id"]


@pytest.mark.asyncio
async def test_mcp_tool_discovery_and_submission(service):
    pytest.importorskip("fastmcp")
    from fastmcp import Client
    from redless.job_api.server import build_server

    async with Client(build_server(service, local_client="rosie")) as client:
        assert {tool.name for tool in await client.list_tools()} == {
            "list_profiles", "submit_task", "get_task_status", "get_task_result", "cancel_task", "list_tasks"
        }
        await client.call_tool("submit_task", {"task": "hello", "profile": "research", "allowed_tools": []})
    assert len(service.list_tasks("rosie")) == 1
