from enum import Enum

from pydantic import BaseModel

from utils.path import get_save_dir

USER_CONFIG_NAME = "user.config.json"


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

    @classmethod
    def load(cls) -> "UserConfig":
        file_path = get_save_dir() / USER_CONFIG_NAME
        if not file_path.exists():
            return cls(model={})

        with open(file_path, "r") as f:
            return cls.model_validate_json(f.read())

    def is_any_source_configured(self) -> bool:
        return any(self.model.values())

    def get_model_config(self, source: str, model_name: str) -> ModelConfig | None:
        return next(
            (
                model
                for model in self.model[AvailableSource(source)].models
                if model.model_name == model_name
            ),
            None,
        )

    def get_api_key(self, source: str) -> str | None:
        source_config = self.model.get(AvailableSource(source))
        if source_config:
            return source_config.api_key
        return None

    def save(self) -> None:
        file_path = get_save_dir() / USER_CONFIG_NAME
        with open(file_path, "w") as f:
            f.write(self.model_dump_json())

    def get_list_models_with_source(self) -> list[tuple[AvailableSource, str]]:
        result = []
        for source, source_config in self.model.items():
            for model in source_config.models:
                result.append((source, model.model_name))
        return result
