from typing import Protocol

from pydantic import BaseModel


class SourceConfig(BaseModel):
    src_url: str
    completions_api: str


class APIConfig(BaseModel):
    open_router: SourceConfig

    def get_source_config(self, source: str) -> SourceConfig:
        return getattr(self, source)


class AppConfig(BaseModel):
    api: APIConfig


class AppConfigRepository(Protocol):
    def load(self) -> AppConfig: ...
