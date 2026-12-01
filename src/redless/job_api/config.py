"""Administrator-owned configuration for the MCP gateway and workers."""

from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

from redless.outbound_mcp.config import RemoteTool, validate_tool_names


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lane: str = Field(min_length=1, max_length=128)
    model_profile: str = Field(min_length=1)
    allowed_tools: list[str]
    description: str = ""


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    database: Path
    workspace_root: Path
    profiles: dict[str, Profile]
    clients: dict[str, list[str]]
    timezone: str = "UTC"
    external_tools: dict[str, RemoteTool] = Field(default_factory=dict)
    max_task_chars: int = Field(default=100000, ge=1, le=1000000)

    @model_validator(mode="after")
    def check_config(self):
        if not self.profiles or not self.clients:
            raise ValueError("configure at least one profile and client")
        try:
            ZoneInfo(self.timezone)
        except (KeyError, ValueError) as exc:
            raise ValueError("invalid IANA timezone") from exc
        validate_tool_names([], self.external_tools)
        for profile in self.profiles.values():
            validate_tool_names(profile.allowed_tools, self.external_tools)
        for client, profiles in self.clients.items():
            if not client.strip() or not profiles or set(profiles) - self.profiles.keys():
                raise ValueError("invalid client or profile assignment")
        for path in (self.database, self.workspace_root):
            if not path.is_absolute():
                raise ValueError("database and workspace_root must be absolute paths")
        return self


def load_settings(path: Path) -> Settings:
    return Settings.model_validate_json(path.read_text(encoding="utf-8"))
