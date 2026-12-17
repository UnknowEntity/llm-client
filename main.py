from nicegui import app, ui

from service.chat_service import ChatService
from service.llm_api_service import LLMApiService
from service.user_config_service import UserConfigService
from ui.pages.chat import ChatPage
from utils.config import APP_CONFIG


def main():
    user_config = UserConfigService.load()
    llm_api = LLMApiService(user_config=user_config, api_config=APP_CONFIG.api)
    chat = ChatService(llm_api)
    ChatPage(ui, user_config, chat).render()

    app.native.window_args["maximized"] = True
    ui.run(native=True)


if __name__ in {"__main__", "__mp_main__"}:
    main()
