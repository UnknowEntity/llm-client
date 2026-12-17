import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from nicegui import ui

from interface.user_config import (
    AvailableSource,
    ModelConfig,
    SourceModelConfig,
    UserConfig,
)
from service.user_config_service import UserConfigService
from ui.components.header import render_header
from ui.pages.chat import ChatPage


class PromptInputTests(unittest.TestCase):
    def test_header_accepts_page_label_and_settings_action(self):
        ui_mock = MagicMock()
        on_settings_click = Mock()

        render_header(ui_mock, "Another page", on_settings_click)

        ui_mock.label.assert_any_call("Another page")
        ui_mock.button.call_args.kwargs["on_click"]()
        on_settings_click.assert_called_once_with()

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
                    prompt.settings.save("open_router", "key", ["first", "second"])
                )
                source = AvailableSource.OPEN_ROUTER
                self.assertEqual(prompt.model_select.value, (source.value, "first"))
                prompt.model_select.value = (source.value, "second")

                self.assertTrue(
                    prompt.settings.save(
                        "open_router", "new-key", ["third"], overwrite=True
                    )
                )
                self.assertEqual(prompt.model_select.value, (source.value, "second"))
                self.assertIn((source.value, "third"), prompt.model_select.options)
                self.assertEqual(config.get_api_key("open_router"), "new-key")


if __name__ == "__main__":
    unittest.main()
