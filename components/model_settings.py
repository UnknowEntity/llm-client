from collections.abc import Callable

from pydantic import ValidationError

from components.base import Base
from interface.user_config import (
    AvailableSource,
    ModelConfig,
    SourceModelConfig,
    UserConfig,
)
from utils.logger import logger


class ModelSettings(Base):
    def __init__(
        self,
        ui,
        user_config: UserConfig | type[UserConfig],
        on_save: Callable[[], None] | None = None,
    ):
        super().__init__()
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
            api_key = self.ui.input(
                "API key", password=True, password_toggle_button=True
            ).classes("w-full")
            models = (
                self.ui.select(
                    [],
                    label="Models",
                    multiple=True,
                    new_value_mode="add-unique",
                )
                .props("use-chips")
                .classes("w-full")
            )
            self.ui.label("Type a model ID and press Enter to add it.").classes("muted")
            self.ui.label(
                "Saving updates the API key for all models from this source."
            ).classes("muted")

            def save():
                if self.save(source.value, api_key.value, models.value):
                    api_key.value = ""
                    models.value = []
                    dialog.close()

            with self.ui.row().classes("w-full justify-end"):
                self.ui.button("Cancel", on_click=dialog.close).props("flat no-caps")
                self.ui.button("Save", on_click=save).props("unelevated no-caps")

        return dialog

    def save(self, source_value, api_key, model_names):
        try:
            source = AvailableSource(source_value)
        except ValueError:
            self.ui.notify("Select a valid source.", type="negative")
            return False

        api_key = api_key.strip()
        names = list(
            dict.fromkeys(name.strip() for name in model_names if name.strip())
        )
        if not api_key or not names:
            self.ui.notify(
                "Enter an API key and at least one model ID.", type="negative"
            )
            return False

        try:
            config = self.user_config.load()
            source_config = config.model.get(source)
            existing_models = source_config.models if source_config else []
            existing_names = {model.model_name for model in existing_models}
            new_models = [
                ModelConfig(model_name=name, source=source)
                for name in names
                if name not in existing_names
            ]
            config.model[source] = SourceModelConfig(
                api_key=api_key,
                models=[*existing_models, *new_models],
            )
            config.save()
        except (OSError, ValidationError) as error:
            logger.error("Could not save model settings (%s)", type(error).__name__)
            self.ui.notify(
                "Could not save model settings. Check the application logs.",
                type="negative",
            )
            return False

        if isinstance(self.user_config, UserConfig):
            self.user_config.model = config.model
        if self.on_save is not None:
            self.on_save()
        self.ui.notify("Model settings saved.", type="positive")
        return True
