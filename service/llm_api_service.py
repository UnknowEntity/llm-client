from collections.abc import Sequence

import httpx
from pydantic import ValidationError

from interface.app_config import APIConfig
from interface.llm_api import (
    BaseMessage,
    CompletionError,
    CompletionMessage,
    CompletionResponse,
)
from interface.tool import Tool
from interface.user_config import AvailableSource
from service.user_config_service import UserConfigService
from utils.logger import logger


class LLMApiService:
    def __init__(
        self,
        user_config: UserConfigService,
        api_config: APIConfig,
    ):
        self.user_config = user_config
        self.api_config = api_config

    async def completion(
        self, source: str, model_name: str, messages: Sequence[BaseMessage]
    ) -> str:
        message = await self.completion_with_tools(source, model_name, messages, [])
        if message.tool_calls:
            raise CompletionError("The model requested an unavailable tool.")
        if not message.content or not message.content.strip():
            raise CompletionError("The model provider returned no answer.")
        return message.content

    async def completion_with_tools(
        self,
        source: str,
        model_name: str,
        messages: Sequence[BaseMessage],
        tools: Sequence[Tool],
    ) -> CompletionMessage:
        try:
            source_enum = AvailableSource(source)
        except ValueError as error:
            logger.warning("Completion rejected: invalid source")
            raise CompletionError("The selected source is invalid.") from error

        if source_enum not in self.user_config.config.model:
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

        logger.info("Sending completion request: source=%s model=%s", source, model.model_name)
        payload = {
            "model": model.model_name,
            "messages": [message.model_dump(exclude_none=True) for message in messages],
        }
        if tools:
            payload["tools"] = [tool.model_dump(exclude_none=True) for tool in tools]
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url=f"{source_config.src_url}{source_config.completions_api}",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=payload,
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
            raise CompletionError(f"The model provider returned HTTP {response.status_code}.")

        try:
            result = CompletionResponse.model_validate_json(response.content)
        except ValidationError as error:
            logger.warning("Invalid completion response: source=%s model=%s", source, model.model_name)
            raise CompletionError("The model provider returned an invalid response.") from error

        if not result.choices or (
            not result.choices[0].message.tool_calls
            and not (result.choices[0].message.content or "").strip()
        ):
            logger.warning("Empty completion response: source=%s model=%s", source, model.model_name)
            raise CompletionError("The model provider returned no answer.")

        choice = result.choices[0]
        if choice.message.tool_calls and choice.finish_reason in ("length", "content_filter"):
            raise CompletionError("The model returned an incomplete tool request.")
        logger.info(
            "Completion received: source=%s model=%s status=%s finish_reason=%s",
            source, model.model_name, response.status_code, choice.finish_reason,
        )
        return choice.message
