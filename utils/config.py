from interface.app_config import AppConfig
from service.app_config_service import AppConfigService


def get_app_config() -> AppConfig:
    return AppConfigService().load()


APP_CONFIG = get_app_config()
