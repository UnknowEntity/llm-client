from interface.app_config import AppConfig, AppConfigRepository
from repository.app_config_repository import FileAppConfigRepository


class AppConfigService:
    def __init__(self, repository: AppConfigRepository | None = None):
        self.repository = repository if repository is not None else FileAppConfigRepository()

    def load(self) -> AppConfig:
        return self.repository.load()
