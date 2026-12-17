from interface.user_config import UserConfig
from utils.path import get_save_dir

USER_CONFIG_NAME = "user.config.json"


class FileUserConfigRepository:
    def load(self) -> UserConfig:
        file_path = get_save_dir() / USER_CONFIG_NAME
        if not file_path.exists():
            return UserConfig(model={})
        with open(file_path, "r") as f:
            return UserConfig.model_validate_json(f.read())

    def save(self, config: UserConfig) -> None:
        file_path = get_save_dir() / USER_CONFIG_NAME
        with open(file_path, "w") as f:
            f.write(config.model_dump_json())
