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
from service.user_config_service import UserConfigService
from ui.pages.chat import ChatPage


class PromptInputTests(unittest.TestCase):
    def test_selects_first_model_with_source(self):
        source = AvailableSource.OPEN_ROUTER
        config = UserConfigService(
            UserConfig(
                model={
                    source: SourceModelConfig(
                        api_key="key",
                        models=[
                            ModelConfig(model_name="first"),
                            ModelConfig(model_name="second"),
                        ],
                    )
                }
            )
        )
        prompt = ChatPage(ui, config, Mock(messages=[]))
        prompt.render()

        self.assertIsNotNone(prompt.model_select)
        self.assertEqual(prompt.model_select.value, (source.value, "first"))
        self.assertEqual(
            prompt.model_select.options,
            {
                (source.value, "first"): "Open Router · first",
                (source.value, "second"): "Open Router · second",
            },
        )

    def test_settings_save_refreshes_empty_selector_and_keeps_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "repository.user_config_repository.get_save_dir",
                return_value=Path(directory),
            ):
                config = UserConfigService.load()
                prompt = ChatPage(ui, config, Mock(messages=[]))
                prompt.render()
                self.assertIsNone(prompt.model_select.value)

                self.assertTrue(
                    prompt.save_settings("open_router", "key", ["first", "second"])
                )
                source = AvailableSource.OPEN_ROUTER
                self.assertEqual(prompt.model_select.value, (source.value, "first"))
                prompt.model_select.value = (source.value, "second")

                self.assertTrue(prompt.save_settings("open_router", "new-key", ["third"]))
                self.assertEqual(prompt.model_select.value, (source.value, "second"))
                self.assertIn((source.value, "third"), prompt.model_select.options)
                self.assertEqual(config.get_api_key("open_router"), "new-key")


if __name__ == "__main__":
    unittest.main()
