"""Administrator-owned configuration for the MCP gateway and workers."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from minisweagent.models.utils.actions_toolcall import validate_native_tools


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lane: str = Field(min_length=1, max_length=128)
    model_profile: str = Field(min_length=1)
    allowed_tools: list[str]
    description: str = ""

    @field_validator("allowed_tools")
    @classmethod
    def check_tools(cls, value: list[str]) -> list[str]:
        validate_native_tools(value)
        return value


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    database: Path
    workspace_root: Path
    profiles: dict[str, Profile]
    clients: dict[str, list[str]]
    max_task_chars: int = Field(default=100000, ge=1, le=1000000)

    @model_validator(mode="after")
    def check_config(self):
        if not self.profiles or not self.clients:
            raise ValueError("configure at least one profile and client")
        for client, profiles in self.clients.items():
            if not client.strip() or not profiles or set(profiles) - self.profiles.keys():
                raise ValueError("invalid client or profile assignment")
        for path in (self.database, self.workspace_root):
            if not path.is_absolute():
                raise ValueError("database and workspace_root must be absolute paths")
        return self


def load_settings(path: Path) -> Settings:
    return Settings.model_validate_json(path.read_text(encoding="utf-8"))
