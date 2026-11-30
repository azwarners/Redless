import threading

import pytest

from minisweagent.environments.local import LocalEnvironment
from minisweagent.models.llama_cpp_model import LlamaCppModel
from minisweagent.models.litellm_model import LitellmModel
from redless.contracts import TaskRequest
from redless.executor import RedlessExecutor, ToolAuthorizationError, _CancellationAwareEnvironment
from redless.fixture import FixtureExecutor


@pytest.mark.parametrize(("model_class",), [(LlamaCppModel,), (LitellmModel,)])
def test_native_advertisement_preserves_legacy_and_filters_explicit_policy(model_class):
    model = model_class(model_name="local")
    assert {t["function"]["name"] for t in model.tool_definitions()} == {
        "bash", "read_text", "replace_text", "create_text"
    }
    model.set_allowed_tools(["read_text"])
    request = {"tools": [{"untrusted": True}], "tool_choice": "required"}
    model.apply_tool_selection(request)
    assert [t["function"]["name"] for t in request["tools"]] == ["read_text"]
    assert "tool_choice" not in request
    model.set_allowed_tools([])
    model.apply_tool_selection(request)
    assert request == {}


def test_dispatch_denies_implicit_bash_and_writes(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("original")
    env = _CancellationAwareEnvironment(LocalEnvironment(cwd=str(tmp_path)), threading.Event(), frozenset({"read_text"}))
    assert env.execute_text({"tool": "read_text", "path": "source.txt", "start_line": 1, "end_line": 1})["ok"]
    with pytest.raises(ToolAuthorizationError):
        env.execute({"command": "touch forbidden"})
    with pytest.raises(ToolAuthorizationError):
        env.execute({"tool": "read_text", "command": "touch forbidden"})
    with pytest.raises(ToolAuthorizationError):
        env.execute_text({"tool": "replace_text", "path": "source.txt", "old_text": "original", "new_text": "changed"})
    with pytest.raises(ToolAuthorizationError):
        env.execute_text({"tool": "create_text", "path": "forbidden", "content": "changed"})
    assert source.read_text() == "original"
    assert not (tmp_path / "forbidden").exists()


def test_bash_opt_in_and_empty_policy(tmp_path):
    local = LocalEnvironment(cwd=str(tmp_path))
    allowed = _CancellationAwareEnvironment(local, threading.Event(), frozenset({"bash"}))
    assert allowed.execute({"command": "printf ok > permitted"})["returncode"] == 0
    assert (tmp_path / "permitted").read_text() == "ok"
    denied = _CancellationAwareEnvironment(local, threading.Event(), frozenset())
    with pytest.raises(ToolAuthorizationError):
        denied.execute({"command": "touch forbidden"})
    with pytest.raises(ToolAuthorizationError):
        denied.execute_text({"tool": "read_text", "path": "permitted", "start_line": 1, "end_line": 1})
    assert not (tmp_path / "forbidden").exists()


@pytest.mark.parametrize(("names", "code"), [
    (None, "tool_policy_denied"),
    (["bash"], "tool_policy_denied"),
    (["unknown"], "invalid_tool_policy"),
    (["read_text", "read_text"], "invalid_tool_policy"),
])
def test_admin_ceiling_and_invalid_requests_fail_before_workspace(tmp_path, names, code):
    target = tmp_path / "workspace"
    request = TaskRequest(run_id="denied", task="test", workspace={"mode": "create", "path": str(target)},
                          execution_policy={"allowed_tools": names})
    result = RedlessExecutor(max_allowed_tools=["read_text"]).execute(request, threading.Event())
    assert result.state == "failed"
    assert result.error.code == code
    assert not target.exists()


def test_fixture_does_not_claim_enforcement(tmp_path):
    request = TaskRequest(run_id="fixture", task="test", workspace={"mode": "existing", "path": str(tmp_path)},
                          execution_policy={"allowed_tools": []})
    result = FixtureExecutor().execute(request, threading.Event())
    assert result.error.code == "unsupported_execution_policy"
    assert not list(tmp_path.iterdir())


class ScriptedNativeModel(LlamaCppModel):
    def query(self, messages, **kwargs):
        assert [t["function"]["name"] for t in self.tool_definitions()] == ["read_text"]
        return {"role": "assistant", "content": "", "extra": {"actions": [{"command": "touch forbidden"}]}}


def test_executor_denies_model_emitted_hidden_tool(tmp_path):
    request = TaskRequest(run_id="hidden", task="test", workspace={"mode": "existing", "path": str(tmp_path)},
                          execution_policy={"allowed_tools": ["read_text"]})
    executor = RedlessExecutor(
        max_allowed_tools=["read_text"],
        model_factory=lambda **kwargs: ScriptedNativeModel(model_name="local"),
        config_loader=lambda profile: {
            "model": {"model_class": "llama_cpp"},
            "environment": {"environment_class": "local"},
            "agent": {"system_template": "test", "instance_template": "{{task}}"},
        },
    )
    result = executor.execute(request, threading.Event())
    assert result.state == "failed"
    assert result.error.code == "tool_policy_denied"
    assert not (tmp_path / "forbidden").exists()
