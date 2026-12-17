import asyncio
from collections.abc import Awaitable, Callable

from nicegui import ui as niceui
from nicegui.events import GenericEventArguments

from ui.base import Base
from service.user_config_service import UserConfigService


class PromptInput(Base):
    def __init__(
        self,
        ui: niceui,
        user_config: UserConfigService,
        on_send: Callable[[str, str, str], Awaitable[None]],
    ):
        super().__init__()
        self.ui = ui
        self.user_config = user_config
        self.on_send = on_send
        self.prompt: niceui.textarea | None = None
        self.model_select: niceui.select | None = None
        self.send_button: niceui.button | None = None
        self.is_sending: bool = False
        self._send_task: asyncio.Task | None = None
        self._abort_requested = False

    def render(self):
        with (
            self.ui.column().classes("composer-area"),
            self.ui.column().classes("composer-inner"),
        ):
            options = self._model_options()
            self.model_select = (
                self.ui.select(
                    options,
                    label="Model",
                    value=next(iter(options), None),
                )
                .props(
                    'dense outlined options-dense placeholder="No models configured"'
                )
                .classes("w-full")
            )
            with self.ui.row().classes("composer items-end no-wrap"):
                self.prompt = (
                    self.ui.textarea(placeholder="Write a message...")
                    .props('borderless dense rows=2 input-style="resize: none"')
                    .classes("prompt-input")
                    .on(
                        "keydown",
                        self._on_prompt_keydown,
                        js_handler="""(event) => {
                            if (event.key === 'Enter' && !event.shiftKey &&
                                !event.ctrlKey && !event.altKey && !event.metaKey &&
                                !event.isComposing && event.keyCode !== 229) {
                                event.preventDefault();
                                if (!event.repeat) emit(event.target.value);
                            }
                        }""",
                    )
                )
                self.send_button = (
                    self.ui.button(
                        "Send",
                        icon="arrow_upward",
                        on_click=self._on_button_click,
                    )
                    .props("unelevated no-caps")
                    .classes("send-button")
                )

    def _model_options(self):
        return {
            (
                source.value,
                model_name,
            ): f"{source.name.replace('_', ' ').title()} · {model_name}"
            for source, model_name in self.user_config.get_list_models_with_source()
        }

    def refresh_models(self):
        if self.model_select is not None:
            options = self._model_options()
            selected = self.model_select.value
            self.model_select.set_options(
                options,
                value=selected if selected in options else next(iter(options), None),
            )

    async def _on_prompt_keydown(self, event: GenericEventArguments):
        await self._send(event.args)

    async def _on_button_click(self):
        if self.is_sending:
            if self._send_task is not None and not self._abort_requested:
                self._abort_requested = True
                if self.send_button is not None:
                    self.send_button.set_text("Aborting...")
                    self.send_button.disable()
                self._send_task.cancel()
            return
        await self._send()

    async def _send(self, prompt_value: str | None = None):
        if self.is_sending:
            return
        if self.model_select is None or self.model_select.value is None:
            self.ui.notify("Select a model before sending.", type="negative")
            return
        if self.prompt is None:
            return
        if prompt_value is None:
            prompt_value = self.prompt.value
        if not prompt_value.strip():
            return
        source, model = self.model_select.value
        self.is_sending = True
        self._send_task = asyncio.current_task()
        try:
            if self.send_button is not None:
                self.send_button.set_text("Abort")
                self.send_button.set_icon("stop")
            self.reset_value()
            await self.on_send(source, model, prompt_value)
        except asyncio.CancelledError:
            if not self._abort_requested:
                raise
            self.ui.notify("Response aborted.", type="info")
        finally:
            self.is_sending = False
            self._send_task = None
            self._abort_requested = False
            if self.send_button is not None:
                self.send_button.set_text("Send")
                self.send_button.set_icon("arrow_upward")
                self.send_button.enable()

    def reset_value(self):
        if self.prompt:
            self.prompt.value = ""
