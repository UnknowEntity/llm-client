from collections.abc import Callable

from pydantic import ValidationError

from interface.user_config import AvailableSource
from service.user_config_service import UserConfigService
from utils.logger import logger


class ModelSettings:
    def __init__(
        self,
        ui,
        user_config: UserConfigService,
        on_save: Callable[[], None] | None = None,
    ):
        self.ui = ui
        self.user_config = user_config
        self.on_save = on_save

    def render(self):
        with self.ui.dialog() as dialog, self.ui.card().classes("w-full max-w-lg"):
            self.ui.label("Model settings").classes("text-h6")
            source = self.ui.select(
                {
                    item.value: item.name.replace("_", " ").title()
                    for item in AvailableSource
                },
                label="Source",
                value=next(iter(AvailableSource)).value,
            ).classes("w-full")
            overwrite = self.ui.checkbox("Overwrite existing API key")
            warning = self.ui.label(
                "Warning: overwriting the API key will permanently replace the old key. "
                "The old key will be lost forever."
            ).style("color: #c62828; font-size: 12px")
            api_key = self.ui.input(
                "API key", password=True, password_toggle_button=True
            ).classes("w-full")
            models = (
                self.ui.select([], label="Models", multiple=True, new_value_mode="add-unique")
                .props("use-chips")
                .classes("w-full")
            )
            self.ui.label("Type a model ID and press Enter to add it.").style(
                "color: #858b9f; font-size: 12px"
            )
            self.ui.label(
                "Saving adds models; existing models cannot be removed here. "
                "The API key is shared by all models from this source."
            ).style("color: #858b9f; font-size: 12px")

            def update_key_fields():
                source_config = self.user_config.config.model.get(
                    AvailableSource(source.value)
                )
                has_key = bool(source_config and source_config.api_key)
                overwrite.visible = has_key
                warning.visible = has_key
                api_key.visible = not has_key or bool(overwrite.value)
                if not api_key.visible:
                    api_key.value = ""

            def load_source():
                source_config = self.user_config.config.model.get(
                    AvailableSource(source.value)
                )
                names = (
                    [model.model_name for model in source_config.models]
                    if source_config
                    else []
                )
                models.set_options(names, value=names)
                api_key.value = ""
                overwrite.value = False
                update_key_fields()

            source.on_value_change(load_source)
            overwrite.on_value_change(update_key_fields)
            dialog.on_value_change(lambda event: load_source() if event.value else None)
            load_source()

            def save():
                if self.save(
                    source.value, api_key.value, models.value, bool(overwrite.value)
                ):
                    api_key.value = ""
                    dialog.close()

            with self.ui.row().classes("w-full justify-end"):
                self.ui.button("Cancel", on_click=dialog.close).props("flat no-caps")
                self.ui.button("Save", on_click=save).props("unelevated no-caps")
        return dialog

    def save(self, source_value, api_key, model_names, overwrite=False):
        try:
            source = AvailableSource(source_value)
        except ValueError:
            self.ui.notify("Select a valid source.", type="negative")
            return False

        api_key = api_key.strip()
        source_config = self.user_config.config.model.get(source)
        if source_config and source_config.api_key and not overwrite:
            api_key = source_config.api_key
        names = list(dict.fromkeys(name.strip() for name in model_names if name.strip()))
        if not api_key or not names:
            self.ui.notify(
                "Enter an API key and at least one model ID.", type="negative"
            )
            return False

        try:
            self.user_config.save_models(source, api_key, names)
        except (OSError, ValidationError) as error:
            logger.error("Could not save model settings (%s)", type(error).__name__)
            self.ui.notify(
                "Could not save model settings. Check the application logs.",
                type="negative",
            )
            return False

        if self.on_save is not None:
            self.on_save()
        self.ui.notify("Model settings saved.", type="positive")
        return True
