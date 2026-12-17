from interface.user_config import (
    AvailableSource,
    ModelConfig,
    SourceModelConfig,
    UserConfig,
    UserConfigRepository,
)
from repository.user_config_repository import FileUserConfigRepository
from interface.mcp_server import McpServer


class UserConfigService:
    def __init__(
        self,
        config: UserConfig,
        repository: UserConfigRepository | None = None,
    ):
        self.config = config
        self.repository = repository if repository is not None else FileUserConfigRepository()

    @classmethod
    def load(cls, repository: UserConfigRepository | None = None) -> "UserConfigService":
        repository = repository if repository is not None else FileUserConfigRepository()
        return cls(repository.load(), repository)

    def is_any_source_configured(self) -> bool:
        return any(self.config.model.values())

    def get_model_config(self, source: str, model_name: str) -> ModelConfig | None:
        return next(
            (
                model
                for model in self.config.model[AvailableSource(source)].models
                if model.model_name == model_name
            ),
            None,
        )

    def get_api_key(self, source: str) -> str | None:
        source_config = self.config.model.get(AvailableSource(source))
        return source_config.api_key if source_config else None

    def get_list_models_with_source(self) -> list[tuple[AvailableSource, str]]:
        return [
            (source, model.model_name)
            for source, source_config in self.config.model.items()
            for model in source_config.models
        ]

    def save_models(self, source: AvailableSource, api_key: str, names: list[str]) -> None:
        config = self.repository.load().model_copy(deep=True)
        source_config = config.model.get(source)
        existing_models = source_config.models if source_config else []
        existing_names = {model.model_name for model in existing_models}
        new_models = [
            ModelConfig(model_name=name) for name in names if name not in existing_names
        ]
        config.model[source] = SourceModelConfig(
            api_key=api_key, models=[*existing_models, *new_models]
        )
        self.repository.save(config)
        self.config.model = config.model

    def save_mcp_server(self, server: McpServer) -> None:
        config = self.repository.load().model_copy(deep=True)
        if any(existing.name == server.name for existing in config.mcp_servers):
            raise ValueError("An MCP server with this name already exists.")
        config.mcp_servers.append(server)
        self.repository.save(config)
        self.config.mcp_servers = config.mcp_servers
