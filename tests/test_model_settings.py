import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from components.model_settings import ModelSettings
from interface.user_config import AvailableSource, ModelConfig, SourceModelConfig, UserConfig


class ModelSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        path_patch = patch(
            "interface.user_config.get_save_dir", return_value=Path(self.temp_dir.name)
        )
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.ui = Mock()
        self.settings = ModelSettings(self.ui, UserConfig)

    def test_saves_multiple_models_and_preserves_others(self):
        existing = ModelConfig(
            model_name="existing", source=AvailableSource.OPEN_ROUTER
        )
        UserConfig(
            model={
                AvailableSource.OPEN_ROUTER: SourceModelConfig(
                    api_key="old", models=[existing]
                )
            }
        ).save()

        self.assertTrue(
            self.settings.save(
                "open_router", " key ", [" model-a ", "model-b", "existing", "model-a"]
            )
        )

        saved = UserConfig.load()
        self.assertEqual(saved.get_api_key("open_router"), "key")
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
        with patch.object(UserConfig, "save", side_effect=OSError("disk full")):
            with self.assertLogs("components.model_settings", level="ERROR"):
                self.assertFalse(self.settings.save("open_router", "key", ["model"]))
        self.ui.notify.assert_called_with(unittest.mock.ANY, type="negative")

    def test_uses_injected_config_class(self):
        config_class = Mock(spec=UserConfig)
        config_class.load.return_value = UserConfig(model={})
        settings = ModelSettings(self.ui, config_class)

        self.assertTrue(settings.save("open_router", "key", ["model"]))

        config_class.load.assert_called_once_with()
        self.assertEqual(
            config_class.load.return_value.model[AvailableSource.OPEN_ROUTER].api_key,
            "key",
        )


if __name__ == "__main__":
    unittest.main()
