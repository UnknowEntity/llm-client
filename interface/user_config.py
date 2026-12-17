from enum import Enum
from typing import Protocol

from pydantic import BaseModel, Field

from interface.mcp_server import McpServer


class AvailableSource(Enum):
    # OPENAI = "openai"
    # ANTHROPIC = "anthropic"
    # AZURE = "azure"
    OPEN_ROUTER = "open_router"


class ModelConfig(BaseModel):
    model_name: str


class SourceModelConfig(BaseModel):
    api_key: str
    models: list[ModelConfig]


class UserConfig(BaseModel):
    model: dict[AvailableSource, SourceModelConfig]
    mcp_servers: list[McpServer] = Field(default_factory=list)


class UserConfigRepository(Protocol):
    def load(self) -> UserConfig: ...

    def save(self, config: UserConfig) -> None: ...
