"""Authorized task submission and result access; independent of FastMCP."""

from typing import Any

from hoogetzwutnext import Job, JobQueue

from redless.outbound_mcp.config import validate_tool_names
from redless.job_api.config import Settings


def status(job: Job) -> dict[str, Any]:
    return {
        "task_id": job.id, "profile": job.payload["profile"], "state": job.state,
        "submitted_at": job.submitted_at, "updated_at": job.updated_at,
    }


class JobService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.queue = JobQueue(settings.database)

    def _profiles(self, caller: str) -> list[str]:
        if caller not in self.settings.clients:
            raise PermissionError("unknown client")
        return self.settings.clients[caller]

    def list_profiles(self, caller: str) -> list[dict]:
        return [
            {"name": name, "description": self.settings.profiles[name].description,
             "allowed_tools": self.settings.profiles[name].allowed_tools}
            for name in self._profiles(caller)
        ]

    def submit_task(self, caller: str, task: str, profile: str, allowed_tools: list[str]) -> dict:
        if profile not in self._profiles(caller):
            raise PermissionError("profile not authorized")
        if not task.strip() or len(task) > self.settings.max_task_chars:
            raise ValueError("task is empty or exceeds configured size")
        selected = self.settings.profiles[profile]
        if not validate_tool_names(allowed_tools, self.settings.external_tools) <= set(selected.allowed_tools):
            raise PermissionError("tools exceed profile permissions")
        job = self.queue.submit(
            {"owner": caller, "task": task, "profile": profile, "allowed_tools": allowed_tools},
            lane=selected.lane,
        )
        return status(job)

    def _owned(self, caller: str, task_id: str) -> Job:
        self._profiles(caller)
        try:
            job = self.queue.get(task_id)
        except KeyError:
            raise PermissionError("task not found or not authorized") from None
        if job.payload.get("owner") != caller:
            raise PermissionError("task not found or not authorized")
        return job

    def get_task_status(self, caller: str, task_id: str) -> dict:
        return status(self._owned(caller, task_id))

    def get_task_result(self, caller: str, task_id: str) -> dict:
        job = self._owned(caller, task_id)
        return {**status(job), "result": job.result}

    def cancel_task(self, caller: str, task_id: str) -> dict:
        self._owned(caller, task_id)
        return status(self.queue.cancel(task_id))

    def list_tasks(self, caller: str, limit: int = 20) -> list[dict]:
        self._profiles(caller)
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        # The local queue is bounded to its latest 1000 records. Filter before returning.
        return [status(job) for job in self.queue.list(limit=1000)
                if job.payload.get("owner") == caller][:limit]
