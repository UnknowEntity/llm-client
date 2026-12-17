from nicegui import app, ui

from components.base import Base
from components.chat_content import ChatContent
from components.chat_window import ChatWindow
from components.main_window import MainWindow
from components.prompt_input import PromptInput
from interface.llm_api import CompletionError
from service.chat_service import ChatService
from service.llm_api_service import LLMApiService
from service.user_config_service import UserConfigService
from utils.config import APP_CONFIG


def main():
    user_config = UserConfigService.load()
    llm_api = LLMApiService(user_config=user_config, api_config=APP_CONFIG.api)
    chat = ChatService(llm_api)
    components: list[Base] = []
    main_window = MainWindow(ui)
    components.append(main_window)

    chat_content = ChatContent(ui, chat.messages)

    async def on_send(source: str, model: str, text: str) -> None:
        chat_content.add_user_prompt(text)
        try:
            response = await chat.completion(source, model, text)
        except CompletionError as error:
            ui.notify(str(error), type="negative")
            return

        chat_content.add_message(response, sent=False)

    prompt_input = PromptInput(ui, user_config, on_send=on_send)

    chat_window = ChatWindow(
        ui,
        "Sample chat",
        user_config,
        [chat_content, prompt_input],
        on_settings_saved=prompt_input.refresh_models,
    )
    components.append(chat_window)

    for component in components:
        component.render()

    app.native.window_args["maximized"] = True
    ui.run(native=True)


if __name__ in {"__main__", "__mp_main__"}:
    main()
