import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from nicegui import ui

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
        self.service = UserConfigService.load(self.repository)
        self.settings = ModelSettings(self.ui, self.service)

        self.assertTrue(
            self.settings.save(
                "open_router", " key ", [" model-a ", "model-b", "existing", "model-a"],
                overwrite=True,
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

    def test_existing_key_is_preserved_unless_overwrite_is_selected(self):
        self.assertTrue(self.settings.save("open_router", "old", ["first"]))
        self.assertTrue(self.settings.save("open_router", "", ["second"]))
        self.assertTrue(self.settings.save("open_router", "ignored", ["third"]))
        self.assertEqual(self.repository.load().model[AvailableSource.OPEN_ROUTER].api_key, "old")

        self.assertFalse(self.settings.save("open_router", " ", ["first"], overwrite=True))
        self.assertEqual(self.repository.load().model[AvailableSource.OPEN_ROUTER].api_key, "old")
        self.assertTrue(self.settings.save("open_router", "new", ["first"], overwrite=True))
        self.assertEqual(self.repository.load().model[AvailableSource.OPEN_ROUTER].api_key, "new")

    def test_dialog_prepopulates_models_and_resets_key_replacement_on_reopen(self):
        self.assertTrue(self.settings.save("open_router", "secret", ["first", "second"]))
        settings = ModelSettings(ui, self.service)
        dialog = settings.render()
        self.addCleanup(dialog.delete)
        elements = list(dialog.descendants())
        models = next(element for element in elements if getattr(element, "label", None) == "Models")
        api_key = next(element for element in elements if getattr(element, "label", None) == "API key")
        overwrite = next(
            element for element in elements
            if getattr(element, "text", None) == "Overwrite existing API key"
        )
        warning = next(
            element for element in elements
            if "old key will be lost forever" in str(getattr(element, "text", ""))
        )

        dialog.open()
        self.assertEqual(models.value, ["first", "second"])
        self.assertTrue(overwrite.visible)
        self.assertTrue(warning.visible)
        self.assertFalse(api_key.visible)
        self.assertNotEqual(api_key.value, "secret")

        overwrite.value = True
        self.assertTrue(api_key.visible)
        api_key.value = "unsaved"
        models.value = ["first"]
        dialog.close()
        self.assertTrue(self.settings.save("open_router", "", ["third"]))
        dialog.open()
        self.assertEqual(models.value, ["first", "second", "third"])
        self.assertFalse(overwrite.value)
        self.assertFalse(api_key.visible)
        self.assertEqual(api_key.value, "")

    def test_dialog_requires_a_key_for_an_unconfigured_source(self):
        dialog = ModelSettings(ui, self.service).render()
        self.addCleanup(dialog.delete)
        elements = list(dialog.descendants())
        api_key = next(element for element in elements if getattr(element, "label", None) == "API key")
        overwrite = next(
            element for element in elements
            if getattr(element, "text", None) == "Overwrite existing API key"
        )
        warning = next(
            element for element in elements
            if "old key will be lost forever" in str(getattr(element, "text", ""))
        )

        dialog.open()
        self.assertTrue(api_key.visible)
        self.assertFalse(overwrite.visible)
        self.assertFalse(warning.visible)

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
