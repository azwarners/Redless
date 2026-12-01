"""Independent worker using the existing Redless executor and public contracts."""

import argparse
import os
import re
import signal
import threading
from pathlib import Path

from hoogetzwutnext import Job, JobQueue, Outcome, Worker

from redless.outbound_mcp.config import validate_tool_names
from redless.contracts import TaskRequest
from redless.executor import RedlessExecutor
from redless.job_api.config import Settings, load_settings


class RedlessBackend:
    def __init__(self, settings: Settings):
        self.settings = settings

    def execute(self, job: Job, cancellation: threading.Event) -> Outcome:
        payload = job.payload
        try:
            profile = self.settings.profiles[payload["profile"]]
            if payload["profile"] not in self.settings.clients.get(payload["owner"], []):
                raise ValueError("profile no longer authorized")
            if job.lane != profile.lane or not validate_tool_names(payload["allowed_tools"], self.settings.external_tools) <= set(profile.allowed_tools):
                raise ValueError("lane or tools no longer authorized")
            if not re.fullmatch(r"[0-9a-f]{32}", job.id):
                raise ValueError("invalid job ID")
            if not isinstance(payload["task"], str) or not payload["task"].strip() or len(payload["task"]) > self.settings.max_task_chars:
                raise ValueError("invalid task")
        except (KeyError, TypeError, ValueError):
            return Outcome("failed", {"error": {"code": "job_policy_denied", "message": "Queued job failed current policy validation"}})

        root = self.settings.workspace_root.resolve()
        root.mkdir(parents=True, exist_ok=True)
        run = root / job.id
        run.mkdir(mode=0o700, exist_ok=False)
        request = TaskRequest(
            run_id=job.id, task=payload["task"],
            workspace={"mode": "create", "path": str(run / "workspace")},
            model={"profile": profile.model_profile},
            execution_policy={"allowed_tools": payload["allowed_tools"]},
            destinations={"trajectory_path": str(run / "trajectory.json"), "result_path": str(run / "result.json")},
            required_capabilities=["native_tool_allowlist"],
        )
        result = RedlessExecutor(max_allowed_tools=profile.allowed_tools,
                                 external_tools=self.settings.external_tools,
                                 timezone_name=self.settings.timezone).execute(request, cancellation)
        state = result.state
        if result.error and result.error.code == "inference_stop_unconfirmed":
            state = "uncertain"
        return Outcome(state, result.model_dump(mode="json"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute queued Redless tasks")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--worker-id", required=True)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("run as an unprivileged service account, never root")
    settings = load_settings(args.config)
    if args.lane not in {profile.lane for profile in settings.profiles.values()}:
        parser.error("unknown execution lane")
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    Worker(JobQueue(settings.database), RedlessBackend(settings),
           worker_id=args.worker_id, lane=args.lane).run_forever(stop)
