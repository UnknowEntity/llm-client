import json
import shutil

from interface.app_config import AppConfig
from utils.path import get_save_dir

APP_CONFIG_NAME = "app.config.json"


def get_app_config() -> AppConfig:
    app_data_dir = get_save_dir()

    app_config = app_data_dir / APP_CONFIG_NAME

    if not app_config.exists():
        shutil.copy("config/app.config.json", app_config)

    with open(app_config, "r") as f:
        config_dict = json.load(f)

    return AppConfig.from_dict(config_dict)


APP_CONFIG = get_app_config()
