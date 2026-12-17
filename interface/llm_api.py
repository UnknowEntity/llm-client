from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from interface.app_config import APIConfig
from interface.user_config import AvailableSource, UserConfig
from utils.logger import logger


class BaseMessage(BaseModel):
    role: str
    content: str
    name: str | None = None


class UserMessage(BaseMessage):
    role: str = "user"


class AssistantMessage(BaseMessage):
    role: str = "assistant"


class ToolMessage(BaseMessage):
    role: str = "tool"
    tool_call_id: str


class CompletionError(Exception):
    pass


class CompletionMessage(BaseModel):
    role: Literal["assistant"]
    content: str


class CompletionChoice(BaseModel):
    message: CompletionMessage
    finish_reason: str | None = None


class CompletionResponse(BaseModel):
    choices: list[CompletionChoice]


class LLMApi(BaseModel):
    user_config: UserConfig
    api_config: APIConfig

    messages: list[BaseMessage] = []

    @classmethod
    def from_config(cls, user_config: UserConfig, api_config: APIConfig) -> "LLMApi":
        return cls(user_config=user_config, api_config=api_config)

    async def completion(self, source: str, model_name: str, prompt: str) -> str:
        try:
            source_enum = AvailableSource(source)
        except ValueError as error:
            logger.warning("Completion rejected: invalid source")
            raise CompletionError("The selected source is invalid.") from error

        if source_enum not in self.user_config.model:
            logger.warning("Completion rejected: source %s is not configured", source)
            raise CompletionError("The selected source is not configured.")

        model = self.user_config.get_model_config(source, model_name)
        api_key = self.user_config.get_api_key(source)

        if not model:
            logger.warning("Completion rejected: model %s not found for %s", model_name, source)
            raise CompletionError("The selected model is not configured.")

        if not api_key:
            logger.warning("Completion rejected: API key missing for %s", source)
            raise CompletionError("The selected source has no API key.")

        try:
            source_config = self.api_config.get_source_config(source)
        except AttributeError as error:
            logger.warning("Completion rejected: endpoint missing for %s", source)
            raise CompletionError("The selected source has no configured endpoint.") from error

        user_message = UserMessage(content=prompt)
        logger.info("Sending completion request: source=%s model=%s", source, model.model_name)
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url=f"{source_config.src_url}{source_config.completions_api}",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model.model_name,
                        "messages": [
                            msg.model_dump() for msg in [*self.messages, user_message]
                        ],
                    },
                )
        except httpx.RequestError as error:
            logger.warning(
                "Completion request failed: source=%s model=%s error=%s",
                source, model.model_name, type(error).__name__,
            )
            raise CompletionError("Could not reach the model provider. Please try again.") from error
        except httpx.InvalidURL as error:
            logger.warning("Completion rejected: invalid endpoint for %s", source)
            raise CompletionError("The selected source has an invalid endpoint.") from error

        if response.status_code != 200:
            logger.warning(
                "Completion request failed: source=%s model=%s status=%s",
                source, model.model_name, response.status_code,
            )
            raise CompletionError(
                f"The model provider returned HTTP {response.status_code}."
            )

        try:
            result = CompletionResponse.model_validate_json(response.content)
        except ValidationError as error:
            logger.warning("Invalid completion response: source=%s model=%s", source, model.model_name)
            raise CompletionError("The model provider returned an invalid response.") from error

        if not result.choices or not result.choices[0].message.content.strip():
            logger.warning("Empty completion response: source=%s model=%s", source, model.model_name)
            raise CompletionError("The model provider returned no answer.")

        choice = result.choices[0]
        answer = choice.message.content
        self.messages.extend([user_message, AssistantMessage(content=answer)])
        logger.info(
            "Completion received: source=%s model=%s status=%s finish_reason=%s",
            source, model.model_name, response.status_code, choice.finish_reason,
        )
        return answer
