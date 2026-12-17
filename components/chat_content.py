from nicegui import ui as niceui

from components.base import Base
from interface.llm_api import BaseMessage


class ChatContent(Base):
    def __init__(self, ui: niceui, messages: list[BaseMessage]):
        super().__init__()
        self.ui = ui
        self.raw_messages = messages
        self.messages: niceui.column | None = None
        self.chat_scroll: niceui.scroll_area | None = None

    def add_message(self, text: str, *, sent: bool) -> None:
        with self.messages:
            self.ui.chat_message(text, name="You" if sent else "Assistant", sent=sent)
            self.scroll_to_bottom()

    def add_user_prompt(self, text: str) -> None:
        if text.strip() == "":
            return
        self.add_message(text, sent=True)
        self.scroll_to_bottom()

    def render(self) -> None:
        with (
            self.ui.scroll_area().classes("chat-scroll") as self.chat_scroll,
            self.ui.column().classes("chat-content"),
        ):
            self.ui.label("Conversation").classes("conversation-title")
            self.ui.label("A sample conversation to get you started.").classes(
                "conversation-subtitle"
            )
            self.messages = self.ui.column().classes("messages")
            for message in self.raw_messages:
                self.add_message(message.content, sent=message.role == "user")

    def scroll_to_bottom(self) -> None:
        if self.chat_scroll:
            self.chat_scroll.scroll_to(percent=1.0)
