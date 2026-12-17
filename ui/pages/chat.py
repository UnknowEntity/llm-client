import asyncio
import json

from nicegui import ui as niceui
from nicegui.events import GenericEventArguments
from interface.llm_api import CompletionError
from service.chat_service import ChatService
from service.mcp_servce_service import McpServiceService
from service.user_config_service import UserConfigService
from ui.components.header import render_header
from ui.components.model_settings import ModelSettings


class ChatPage:
    def __init__(
        self, ui, user_config: UserConfigService, chat: ChatService,
        mcp_service: McpServiceService | None = None,
    ):
        self.ui = ui
        self.user_config = user_config
        self.chat = chat
        self.settings = ModelSettings(
            ui, user_config, on_save=self.refresh_models, mcp_service=mcp_service
        )
        self.messages: niceui.column | None = None
        self.chat_scroll: niceui.scroll_area | None = None
        self.prompt: niceui.textarea | None = None
        self.model_select: niceui.select | None = None
        self.send_button: niceui.button | None = None
        self.is_sending = False
        self._send_task: asyncio.Task | None = None
        self._abort_requested = False

    def render(self):
        self._apply_styles()
        settings_dialog = self.settings.render()
        with self.ui.column().classes("app-shell"):
            render_header(self.ui, "Sample chat", settings_dialog.open)
            self._render_conversation()
            self._render_prompt()
            self.ui.label("Demo only · No AI model connected").classes("composer-note")

    def _render_conversation(self):
        with (
            self.ui.scroll_area().classes("chat-scroll") as self.chat_scroll,
            self.ui.column().classes("chat-content"),
        ):
            self.ui.label("Conversation").classes("conversation-title")
            self.ui.label("A sample conversation to get you started.").classes(
                "conversation-subtitle"
            )
            self.messages = self.ui.column().classes("messages")
            for message in self.chat.messages:
                if message.role in ("user", "assistant") and message.content:
                    self._add_message(message.content, sent=message.role == "user")

    def _add_message(self, text: str, *, sent: bool) -> None:
        if self.messages is None:
            raise RuntimeError("The conversation has not been rendered.")
        with self.messages:
            self.ui.chat_message(text, name="You" if sent else "Assistant", sent=sent)
            if self.chat_scroll:
                self.chat_scroll.scroll_to(percent=1.0)

    async def on_send(self, source: str, model: str, text: str) -> None:
        self._add_message(text, sent=True)
        try:
            response = await self.chat.completion(
                source, model, text, confirm_tool=self._confirm_tool
            )
        except CompletionError as error:
            self.ui.notify(str(error), type="negative")
            return
        self._add_message(response, sent=False)

    async def _confirm_tool(self, server_name: str, tool_name: str, arguments: dict) -> bool:
        with self.ui.dialog() as dialog, self.ui.card().classes("w-full max-w-lg"):
            self.ui.label("Approve MCP tool call?").classes("text-h6")
            self.ui.label("This tool may access or change external data.")
            self.ui.label(f"Server: {server_name}")
            self.ui.label(f"Tool: {tool_name}")
            self.ui.label("Arguments:")
            with self.ui.scroll_area().classes("w-full max-h-64"):
                self.ui.label(
                    json.dumps(arguments, ensure_ascii=False, indent=2)
                ).classes("whitespace-pre-wrap break-all")
            with self.ui.row().classes("w-full justify-end"):
                self.ui.button("Deny", on_click=lambda: dialog.submit(False))
                self.ui.button("Approve", on_click=lambda: dialog.submit(True))
        try:
            return await dialog is True
        finally:
            if not dialog.is_deleted:
                dialog.delete()

    def _render_prompt(self):
        with (
            self.ui.column().classes("composer-area"),
            self.ui.column().classes("composer-inner"),
        ):
            options = self._model_options()
            self.model_select = (
                self.ui.select(options, label="Model", value=next(iter(options), None))
                .props('dense outlined options-dense placeholder="No models configured"')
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
                        "Send", icon="arrow_upward", on_click=self._on_button_click
                    )
                    .props("unelevated no-caps")
                    .classes("send-button")
                )

    def _model_options(self):
        return {
            (source.value, model_name): f"{source.name.replace('_', ' ').title()} · {model_name}"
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
            self.prompt.value = ""
            await self.on_send(source, model, prompt_value)
        except asyncio.CancelledError:
            if not self._abort_requested:
                raise
            self.ui.notify(
                "Response aborted. A tool already started may still run.", type="info"
            )
        finally:
            self.is_sending = False
            self._send_task = None
            self._abort_requested = False
            if self.send_button is not None:
                self.send_button.set_text("Send")
                self.send_button.set_icon("arrow_upward")
                self.send_button.enable()

    def _apply_styles(self):
        self.ui.colors(primary="#5854d6")
        self.ui.add_css("""
            body { margin: 0; background: #f7f8fc; color: #24283b; }
            .nicegui-content { padding: 0; gap: 0; width: 100%; }
            .app-shell { height: 100vh; height: 100dvh; width: 100%; gap: 0; }
            .chat-scroll { flex: 1 1 0; min-height: 0; width: 100%; }
            .chat-content { width: min(100%, 800px); margin: 0 auto; padding: 32px 24px; gap: 0; }
            .conversation-title { font-size: 22px; font-weight: 700; letter-spacing: -0.02em; }
            .conversation-subtitle { color: #858b9f; font-size: 13px; margin: 4px 0 28px; }
            .messages { width: 100%; gap: 4px; }
            .messages .q-message { width: 100%; margin-bottom: 18px; }
            .messages .q-message-name { color: #787f94; font-size: 12px; font-weight: 600; margin-bottom: 6px; }
            .messages .q-message-text {
                max-width: min(100%, 580px); padding: 12px 16px;
                border-radius: 16px; box-shadow: none; line-height: 1.55;
                overflow-wrap: anywhere;
            }
            .messages .q-message-text--received { background: white !important; color: #34394b !important; border: 1px solid #e9ebf3; }
            .messages .q-message-text--sent { margin-left: auto; background: #eae9ff !important; color: #343064 !important; }
            .messages .q-message-text:before { display: none; }
            .composer-area { flex: none; width: 100%; padding: 12px 24px 20px; background: #f7f8fc; }
            .composer-inner { width: min(100%, 752px); margin: 0 auto; gap: 8px; }
            .composer {
                width: 100%; background: white; border: 1px solid #e2e5ef;
                border-radius: 16px; padding: 10px 12px 10px 16px;
                box-shadow: 0 8px 24px rgba(37, 43, 76, 0.06);
            }
            .composer:focus-within { border-color: #9c99ed; }
            .prompt-input { flex: 1; min-width: 0; }
            .prompt-input .q-field__control { min-height: 60px; }
            .prompt-input textarea { line-height: 1.5; }
            .send-button { border-radius: 11px; }
            .composer-note { text-align: center; width: 100%; font-size: 11px; color: #969caf; }
            @media (max-width: 600px) {
                .chat-content { padding: 24px 16px; }
                .composer-area { padding: 8px 16px 16px; }
            }
        """)
