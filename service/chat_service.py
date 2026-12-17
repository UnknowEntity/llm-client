import asyncio
import hashlib
import json
import re
from collections.abc import Awaitable, Callable

from interface.llm_api import (
    AssistantMessage,
    BaseMessage,
    CompletionError,
    ToolMessage,
    UserMessage,
)
from interface.tool import Tool
from service.llm_api_service import LLMApiService
from service.mcp_servce_service import McpServiceService
from utils.logger import logger

ToolConfirmation = Callable[[str, str, dict], Awaitable[bool]]
MAX_TOOL_CALLS = 10


class ChatService:
    def __init__(self, llm_api: LLMApiService, mcp_service: McpServiceService | None = None):
        self.llm_api = llm_api
        self.mcp_service = mcp_service
        self.messages: list[BaseMessage] = []

    def _available_tools(self) -> tuple[list[Tool], dict[str, tuple[str, str]]]:
        tools: list[Tool] = []
        routes: dict[str, tuple[str, str]] = {}
        if self.mcp_service is None:
            return tools, routes
        for server_name, server_tools in self.mcp_service.tools.items():
            for tool in server_tools:
                tool_name = tool.function.name
                identity = (server_name, tool_name)
                digest = hashlib.sha256(
                    json.dumps(identity, ensure_ascii=True).encode("utf-8")
                ).hexdigest()[:12]
                server_part = re.sub(r"[^a-zA-Z0-9_-]", "_", server_name) or "server"
                tool_part = re.sub(r"[^a-zA-Z0-9_-]", "_", tool_name) or "tool"
                alias = f"{server_part[:20]}__{tool_part[:28]}__{digest}"
                if alias in routes:
                    raise CompletionError("MCP tools have conflicting names.")
                routes[alias] = identity
                renamed = tool.model_copy(deep=True)
                renamed.function.name = alias
                tools.append(renamed)
        return tools, routes

    async def completion(
        self,
        source: str,
        model_name: str,
        prompt: str,
        confirm_tool: ToolConfirmation | None = None,
    ) -> str:
        user_message = UserMessage(content=prompt)
        pending: list[BaseMessage] = [user_message]
        tools, routes = self._available_tools()
        if not tools:
            answer = await self.llm_api.completion(
                source, model_name, [*self.messages, *pending]
            )
            self.messages.extend([user_message, AssistantMessage(content=answer)])
            return answer

        execution_started = [False]
        try:
            answer = await self._complete_with_tools(
                source, model_name, pending, tools, routes, confirm_tool, execution_started
            )
        except (CompletionError, asyncio.CancelledError) as error:
            if execution_started[0]:
                self._finish_interrupted_calls(pending)
                self.messages.extend(pending)
                if isinstance(error, CompletionError):
                    raise CompletionError(
                        f"{error} An approved tool may have already run."
                    ) from error
            raise
        self.messages.extend(pending)
        return answer

    @staticmethod
    def _finish_interrupted_calls(pending: list[BaseMessage]) -> None:
        for index in range(len(pending) - 1, -1, -1):
            message = pending[index]
            if isinstance(message, AssistantMessage) and message.tool_calls:
                finished = {
                    item.tool_call_id for item in pending[index + 1:]
                    if isinstance(item, ToolMessage)
                }
                first_missing = True
                for call in message.tool_calls:
                    if call.id not in finished:
                        content = (
                            "Tool call interrupted; it may have run."
                            if first_missing else "Tool call was not executed."
                        )
                        pending.append(ToolMessage(content=content, tool_call_id=call.id))
                        first_missing = False
                return

    async def _complete_with_tools(
        self,
        source: str,
        model_name: str,
        pending: list[BaseMessage],
        tools: list[Tool],
        routes: dict[str, tuple[str, str]],
        confirm_tool: ToolConfirmation | None,
        execution_started: list[bool],
    ) -> str:
        mcp_service = self.mcp_service
        if mcp_service is None:
            raise CompletionError("The MCP service is unavailable.")
        calls_used = 0
        while True:
            message = await self.llm_api.completion_with_tools(
                source, model_name, [*self.messages, *pending], tools
            )
            if not message.tool_calls:
                if not message.content or not message.content.strip():
                    raise CompletionError("The model provider returned no answer.")
                pending.append(AssistantMessage(content=message.content))
                return message.content

            calls_used += len(message.tool_calls)
            if calls_used > MAX_TOOL_CALLS:
                raise CompletionError("The model exceeded the tool call limit.")

            requests = []
            seen_ids = set()
            for call in message.tool_calls:
                if not call.id or call.id in seen_ids or call.function.name not in routes:
                    raise CompletionError("The model requested an invalid or unknown tool.")
                seen_ids.add(call.id)
                try:
                    arguments = json.loads(call.function.arguments, parse_constant=_invalid_json_constant)
                except (ValueError, TypeError) as error:
                    raise CompletionError("The model supplied invalid tool arguments.") from error
                if not isinstance(arguments, dict):
                    raise CompletionError("The model supplied invalid tool arguments.")
                server_name, tool_name = routes[call.function.name]
                requests.append((call, server_name, tool_name, arguments))

            pending.append(AssistantMessage(
                content=message.content,
                tool_calls=message.tool_calls,
                reasoning_details=message.reasoning_details,
            ))
            for call, server_name, tool_name, arguments in requests:
                if confirm_tool is None:
                    raise CompletionError("Tool execution requires user confirmation.")
                approved = await confirm_tool(server_name, tool_name, arguments)
                if not approved:
                    result = "Tool execution denied by the user."
                else:
                    execution_started[0] = True
                    try:
                        tool_result = await mcp_service.run_tool(
                            server_name, tool_name, arguments
                        )
                    except Exception as error:
                        logger.error("MCP tool execution failed (%s)", type(error).__name__)
                        raise CompletionError(
                            f"Tool {tool_name} on {server_name} failed; it may have already run."
                        ) from error
                    if tool_result.is_error or tool_result.result_type != "complete":
                        pending.append(ToolMessage(
                            content=tool_result.model_dump_json(by_alias=True, exclude_none=True),
                            tool_call_id=call.id,
                        ))
                        raise CompletionError(
                            f"Tool {tool_name} on {server_name} failed or requires additional input."
                        )
                    result = tool_result.model_dump_json(by_alias=True, exclude_none=True)
                pending.append(ToolMessage(content=result, tool_call_id=call.id))


def _invalid_json_constant(value: str):
    raise ValueError(f"Invalid JSON constant: {value}")
