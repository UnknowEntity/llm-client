import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from interface.user_config import (
    AvailableSource,
    ModelConfig,
    SourceModelConfig,
    UserConfig,
)
from repository.user_config_repository import FileUserConfigRepository
from service.user_config_service import UserConfigService
from ui.components.model_settings import ModelSettings


class ModelSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        path_patch = patch(
            "repository.user_config_repository.get_save_dir",
            return_value=Path(self.temp_dir.name),
        )
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.ui = Mock()
        self.repository = FileUserConfigRepository()
        self.service = UserConfigService.load(self.repository)
        self.settings = ModelSettings(self.ui, self.service)

    def test_saves_multiple_models_and_preserves_others(self):
        existing = ModelConfig(
            model_name="existing", source=AvailableSource.OPEN_ROUTER
        )
        self.repository.save(
            UserConfig(
                model={
                    AvailableSource.OPEN_ROUTER: SourceModelConfig(
                        api_key="old", models=[existing]
                    )
                }
            )
        )

        self.assertTrue(
            self.settings.save(
                "open_router", " key ", [" model-a ", "model-b", "existing", "model-a"]
            )
        )

        saved = self.repository.load()
        self.assertEqual(saved.model[AvailableSource.OPEN_ROUTER].api_key, "key")
        self.assertEqual(
            saved.model[AvailableSource.OPEN_ROUTER].models,
            [
                existing,
                ModelConfig(model_name="model-a", source=AvailableSource.OPEN_ROUTER),
                ModelConfig(model_name="model-b", source=AvailableSource.OPEN_ROUTER),
            ],
        )

    def test_rejects_missing_values_and_invalid_source(self):
        for source, key, models in (
            ("invalid", "key", ["model"]),
            ("open_router", " ", ["model"]),
            ("open_router", "key", [" "]),
        ):
            with self.subTest(source=source, key=key, models=models):
                self.assertFalse(self.settings.save(source, key, models))
                self.ui.notify.assert_called_with(unittest.mock.ANY, type="negative")
        self.assertFalse((Path(self.temp_dir.name) / "user.config.json").exists())

    def test_save_failure_is_reported(self):
        with patch.object(self.repository, "save", side_effect=OSError("disk full")):
            with self.assertLogs("utils.logger", level="ERROR"):
                self.assertFalse(self.settings.save("open_router", "key", ["model"]))
        self.assertEqual(self.service.config.model, {})
        self.ui.notify.assert_called_with(unittest.mock.ANY, type="negative")

    def test_uses_injected_repository(self):
        repository = Mock(spec=FileUserConfigRepository)
        repository.load.return_value = UserConfig(model={})
        service = UserConfigService.load(repository)
        settings = ModelSettings(self.ui, service)

        self.assertTrue(settings.save("open_router", "key", ["model"]))

        self.assertEqual(repository.load.call_count, 2)
        repository.save.assert_called_once()
        self.assertEqual(
            service.config.model[AvailableSource.OPEN_ROUTER].api_key,
            "key",
        )

    def test_on_save_callback_runs_only_after_success(self):
        on_save = Mock()
        settings = ModelSettings(self.ui, self.service, on_save=on_save)

        self.assertFalse(settings.save("invalid", "key", ["model"]))
        on_save.assert_not_called()
        self.assertTrue(settings.save("open_router", "key", ["model"]))
        on_save.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
