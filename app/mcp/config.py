"""Load trusted stdio server definitions before starting any subprocesses."""

import sys
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

DEFAULT_CONFIG = Path("configs/mcp_servers.json")

ServerName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9]{0,23}$")]
Command = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ServerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: ServerName
    command: Command
    args: list[str] = Field(default_factory=list)
    approved: bool = False
    ask_by_default: bool = False

    @property
    def executable(self) -> str:
        return sys.executable if self.command == "{python}" else self.command


class MCPConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    servers: list[ServerConfig]


def load_mcp_config(path: Path | None = None) -> list[ServerConfig]:
    config_path = DEFAULT_CONFIG if path is None else path
    try:
        raw = config_path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        if path is None:
            return []
        raise ValueError(f"MCP config not found: {config_path}") from error
    except (OSError, UnicodeError) as error:
        raise ValueError(f"Could not read MCP config: {config_path}") from error

    try:
        config = MCPConfig.model_validate_json(raw)
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(map(str, item['loc'])) or 'config'}: {item['msg']}"
            for item in error.errors(include_input=False)
        )
        raise ValueError(f"Invalid MCP config {config_path}: {details}") from error

    names = {server.name for server in config.servers}
    if len(names) != len(config.servers):
        raise ValueError(f"Duplicate server names in MCP config: {config_path}")
    return config.servers
