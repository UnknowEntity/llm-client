from interface.llm_api import AssistantMessage, BaseMessage, UserMessage
from service.llm_api_service import LLMApiService


class ChatService:
    def __init__(self, llm_api: LLMApiService):
        self.llm_api = llm_api
        self.messages: list[BaseMessage] = []

    async def completion(self, source: str, model_name: str, prompt: str) -> str:
        user_message = UserMessage(content=prompt)
        answer = await self.llm_api.completion(
            source, model_name, [*self.messages, user_message]
        )
        self.messages.extend([user_message, AssistantMessage(content=answer)])
        return answer
