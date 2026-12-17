from collections.abc import Callable

from nicegui import ui as niceui

from components.base import Base
from components.model_settings import ModelSettings
from service.user_config_service import UserConfigService


class ChatWindow(Base):
    def __init__(
        self,
        ui: niceui,
        label: str,
        user_config: UserConfigService,
        children: list[Base],
        on_settings_saved: Callable[[], None] | None = None,
    ):
        super().__init__()
        self.ui = ui
        self.children = children
        self.messages: niceui.column | None = None
        self.label = label
        self.user_config = user_config
        self.on_settings_saved = on_settings_saved

    def render(self):
        settings_dialog = ModelSettings(
            self.ui, self.user_config, on_save=self.on_settings_saved
        ).render()
        with self.ui.column().classes("app-shell"):
            with self.ui.row().classes(
                "app-header items-center justify-between no-wrap"
            ):
                with self.ui.row().classes("items-center no-wrap gap-3"):
                    with self.ui.element("div").classes("brand-icon"):
                        self.ui.icon("forum", size="22px")
                    with self.ui.column().classes("gap-0"):
                        self.ui.label("LLM Client").classes("brand-title")
                        self.ui.label("Your conversation space").classes("muted")
                with self.ui.row().classes("items-center no-wrap"):
                    self.ui.label(self.label).classes("demo-badge")
                    self.ui.button(
                        icon="settings", on_click=settings_dialog.open
                    ).props("flat round").tooltip("Model settings")

            for child in self.children:
                child.render()

            self.ui.label("Demo only · No AI model connected").classes("composer-note")
