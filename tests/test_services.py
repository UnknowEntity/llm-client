import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from interface.app_config import APIConfig, AppConfig, SourceConfig
from interface.user_config import AvailableSource, UserConfig
from repository.app_config_repository import FileAppConfigRepository
from service.app_config_service import AppConfigService
from service.user_config_service import UserConfigService


class ServiceTests(unittest.TestCase):
    def test_main_initializes_page_services(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "repository.app_config_repository.get_save_dir",
                return_value=Path(directory),
            ):
                import main

        config, api, chat = Mock(), Mock(), Mock()
        with (
            patch.object(main.UserConfigService, "load", return_value=config),
            patch.object(main, "LLMApiService", return_value=api) as api_class,
            patch.object(main, "McpServiceService") as mcp_class,
            patch.object(main, "ChatService", return_value=chat) as chat_class,
            patch.object(main, "ChatPage") as page_class,
            patch.object(main.ui, "run") as run,
            patch.dict(main.app.native.window_args, {"maximized": False}),
        ):
            main.main()
            api_class.assert_called_once_with(user_config=config, api_config=main.APP_CONFIG.api)
            chat_class.assert_called_once_with(api, mcp_class.return_value)
            page_class.assert_called_once_with(main.ui, config, chat, mcp_class.return_value)
            page_class.return_value.render.assert_called_once_with()
            self.assertTrue(main.app.native.window_args["maximized"])
            run.assert_called_once_with(native=True)

    def test_app_config_service_uses_repository(self):
        config = AppConfig(api=APIConfig(open_router=SourceConfig(
            src_url="https://example.test", completions_api="/chat"
        )))
        repository = Mock(spec=FileAppConfigRepository)
        repository.load.return_value = config
        self.assertIs(AppConfigService(repository).load(), config)
        repository.load.assert_called_once_with()

    def test_app_config_file_is_initialized_and_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("repository.app_config_repository.get_save_dir", return_value=Path(directory)):
                service = AppConfigService()
                first = service.load()
                saved = Path(directory) / "app.config.json"
                self.assertTrue(saved.exists())
                with patch("repository.app_config_repository.shutil.copy") as copy:
                    self.assertEqual(service.load(), first)
                    copy.assert_not_called()

    def test_save_failure_does_not_mutate_shared_config(self):
        config = UserConfig(model={})
        repository = Mock()
        repository.load.return_value = config
        repository.save.side_effect = OSError("disk full")
        service = UserConfigService(config, repository)
        with self.assertRaises(OSError):
            service.save_models(AvailableSource.OPEN_ROUTER, "key", ["model"])
        self.assertEqual(config.model, {})


if __name__ == "__main__":
    unittest.main()
