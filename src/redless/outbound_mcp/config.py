"""Configuration contains endpoint references, never bearer secrets."""

import re
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from minisweagent.models.utils.actions_toolcall import NATIVE_TOOL_NAMES

ALIAS = re.compile(r"mcp_[A-Za-z0-9_-]{1,60}")


class RemoteTool(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    remote_name: str = Field(min_length=1, max_length=128)
    token_env: str | None = None
    timeout_seconds: float = Field(default=30, gt=0, le=300)
    max_output_chars: int = Field(default=12000, ge=256, le=100000)

    @field_validator("url")
    @classmethod
    def check_url(cls, value):
        parsed = urlsplit(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("MCP URL must be HTTP(S) without credentials, query or fragment")
        return value

    @field_validator("token_env")
    @classmethod
    def check_env(cls, value):
        if value is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError("invalid token environment variable")
        return value


def validate_tool_names(names: list[str], catalog: dict[str, RemoteTool]) -> frozenset[str]:
    if len(names) != len(set(names)):
        raise ValueError("duplicate tool names")
    if any(not ALIAS.fullmatch(alias) for alias in catalog):
        raise ValueError("external aliases must start with mcp_ and contain only letters, digits, underscores or hyphens")
    unknown = set(names) - NATIVE_TOOL_NAMES - catalog.keys()
    if unknown:
        raise ValueError("unknown or unconfigured tools: " + ", ".join(sorted(unknown)))
    return frozenset(names)
