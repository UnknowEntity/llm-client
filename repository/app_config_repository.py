import json
import shutil

from interface.app_config import AppConfig
from utils.path import get_save_dir

APP_CONFIG_NAME = "app.config.json"


class FileAppConfigRepository:
    def load(self) -> AppConfig:
        app_config = get_save_dir() / APP_CONFIG_NAME
        if not app_config.exists():
            shutil.copy("config/app.config.json", app_config)
        with open(app_config, "r") as f:
            return AppConfig.model_validate(json.load(f))
