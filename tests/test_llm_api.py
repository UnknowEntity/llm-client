import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from mcp.types import CallToolResult, TextContent

from interface.app_config import APIConfig, SourceConfig
from interface.llm_api import AssistantMessage, CompletionError, UserMessage
from interface.tool import FunctionDescription, Tool
from interface.user_config import (
    AvailableSource,
    ModelConfig,
    SourceModelConfig,
    UserConfig,
)
from service.chat_service import ChatService
from service.llm_api_service import LLMApiService
from service.mcp_servce_service import McpServiceService
from service.user_config_service import UserConfigService


class LLMApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.api = LLMApiService(
            user_config=UserConfigService(
                UserConfig(
                    model={
                        AvailableSource.OPEN_ROUTER: SourceModelConfig(
                            api_key="secret-key",
                            models=[ModelConfig(model_name="test-model")],
                        )
                    }
                )
            ),
            api_config=APIConfig(
                open_router=SourceConfig(
                    src_url="https://example.test", completions_api="/chat/completions"
                )
            ),
        )
        self.chat = ChatService(self.api)

    async def request(self, handler):
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("service.llm_api_service.httpx.AsyncClient", return_value=client):
            return await self.chat.completion("open_router", "test-model", "question")

    async def test_extracts_answer_and_appends_messages(self):
        self.chat.messages.append(UserMessage(content="earlier"))

        def handler(request):
            payload = json.loads(request.content)
            self.assertEqual(str(request.url), "https://example.test/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer secret-key")
            self.assertEqual(payload["model"], "test-model")
            self.assertEqual(
                [msg["content"] for msg in payload["messages"]], ["earlier", "question"]
            )
            return httpx.Response(
                200,
                json={
                    "id": "request-id",
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "role": "assistant",
                                "content": "# Answer\n\nHere it is.",
                                "reasoning": "private reasoning",
                            },
                        }
                    ],
                },
            )

        with self.assertLogs("utils.logger", level="INFO") as logs:
            answer = await self.request(handler)
        self.assertEqual(answer, "# Answer\n\nHere it is.")
        self.assertEqual(
            self.chat.messages[-2:],
            [
                UserMessage(content="question"),
                AssistantMessage(content=answer),
            ],
        )
        self.assertNotIn("private reasoning", "\n".join(logs.output))
        self.assertNotIn("secret-key", "\n".join(logs.output))
        self.assertNotIn(answer, "\n".join(logs.output))

    async def test_invalid_responses_and_http_failure_leave_history_unchanged(self):
        responses = [
            httpx.Response(200, content=b"not json"),
            httpx.Response(200, json={"choices": []}),
            httpx.Response(
                200,
                json={"choices": [{"message": {"role": "assistant", "content": None}}]},
            ),
            httpx.Response(
                200,
                json={"choices": [{"message": {"role": "assistant", "content": " "}}]},
            ),
            httpx.Response(429, text="sensitive provider details"),
        ]
        for response in responses:
            with self.subTest(status=response.status_code, body=response.content):
                with self.assertLogs("utils.logger", level="WARNING") as logs:
                    with self.assertRaises(CompletionError):
                        await self.request(lambda request: response)
                self.assertEqual(self.chat.messages, [])
                self.assertNotIn("sensitive provider details", "\n".join(logs.output))

    async def test_network_failure_leaves_history_unchanged(self):
        def handler(request):
            raise httpx.ConnectError("network failure", request=request)

        with self.assertRaises(CompletionError):
            await self.request(handler)
        self.assertEqual(self.chat.messages, [])

    async def test_cancelled_request_does_not_append_history(self):
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def handler(request):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        task = asyncio.create_task(self.request(handler))
        await asyncio.wait_for(started.wait(), timeout=1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(cancelled.is_set())
        self.assertEqual(self.chat.messages, [])

    async def test_unknown_source_and_model_are_reported(self):
        for source, model in (("bad-source", "test-model"), ("open_router", "missing")):
            with self.subTest(source=source, model=model):
                with self.assertRaises(CompletionError):
                    await self.chat.completion(source, model, "question")
                self.assertEqual(self.chat.messages, [])

    async def test_api_uses_only_explicit_messages_without_mutating_them(self):
        requests = []

        def handler(request):
            requests.append(json.loads(request.content)["messages"])
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"role": "assistant", "content": "answer"}}]
                },
            )

        first = [UserMessage(content="first")]
        second = [UserMessage(content="second")]
        for messages in (first, second):
            client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            with patch(
                "service.llm_api_service.httpx.AsyncClient", return_value=client
            ):
                self.assertEqual(
                    await self.api.completion("open_router", "test-model", messages),
                    "answer",
                )
        self.assertEqual(
            [[message["content"] for message in request] for request in requests],
            [["first"], ["second"]],
        )
        self.assertEqual(first, [UserMessage(content="first")])
        self.assertEqual(second, [UserMessage(content="second")])

    async def test_chats_sharing_api_keep_separate_histories(self):
        other_chat = ChatService(self.api)
        requests = []

        def handler(request):
            requests.append(json.loads(request.content)["messages"])
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"role": "assistant", "content": "answer"}}]
                },
            )

        for chat, prompt in (
            (self.chat, "first"),
            (other_chat, "second"),
            (self.chat, "third"),
        ):
            client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            with patch(
                "service.llm_api_service.httpx.AsyncClient", return_value=client
            ):
                await chat.completion("open_router", "test-model", prompt)
        self.assertEqual(
            [[message["content"] for message in request] for request in requests],
            [["first"], ["second"], ["first", "answer", "third"]],
        )
        self.assertEqual(
            other_chat.messages,
            [UserMessage(content="second"), AssistantMessage(content="answer")],
        )

    def enable_tools(self):
        mcp = McpServiceService()
        mcp.tools = {
            "server one": [Tool(function=FunctionDescription(name="search", parameters={"type": "object"}))],
            "server_one": [Tool(function=FunctionDescription(name="search", parameters={"type": "object"}))],
        }
        mcp.run_tool = AsyncMock(return_value=CallToolResult(
            content=[TextContent(type="text", text="found")]
        ))
        self.chat = ChatService(self.api, mcp)
        return mcp

    async def test_tool_calls_are_routed_approved_and_returned_to_model(self):
        mcp = self.enable_tools()
        requests = []
        confirm = AsyncMock(side_effect=[True, False])

        def handler(request):
            payload = json.loads(request.content)
            requests.append(payload)
            if len(requests) == 1:
                tools = payload["tools"]
                names = [tool["function"]["name"] for tool in tools]
                self.assertEqual(len(set(names)), 2)
                for name in names:
                    self.assertRegex(name, r"^[A-Za-z0-9_-]{1,64}$")
                return httpx.Response(200, json={"choices": [{
                    "message": {
                        "role": "assistant", "content": None,
                        "reasoning_details": [{"type": "reasoning.text", "text": "reason"}],
                        "tool_calls": [
                            {"id": "call-1", "type": "function",
                             "function": {"name": names[0], "arguments": '{"query":"first"}'}},
                            {"id": "call-2", "type": "function",
                             "function": {"name": names[1], "arguments": '{"query":"second"}'}},
                        ],
                    }
                }]})
            messages = payload["messages"]
            self.assertEqual([msg["role"] for msg in messages], ["user", "assistant", "tool", "tool"])
            self.assertEqual(messages[1]["reasoning_details"][0]["text"], "reason")
            self.assertEqual(messages[2]["tool_call_id"], "call-1")
            self.assertEqual(json.loads(messages[2]["content"])["content"][0]["text"], "found")
            self.assertEqual(messages[3]["tool_call_id"], "call-2")
            self.assertIn("denied", messages[3]["content"])
            return httpx.Response(200, json={"choices": [{"message": {
                "role": "assistant", "content": "done"
            }}]})

        client_class = httpx.AsyncClient

        def make_client():
            return client_class(transport=httpx.MockTransport(handler))

        with patch("service.llm_api_service.httpx.AsyncClient", side_effect=make_client):
            answer = await self.chat.completion("open_router", "test-model", "question", confirm)
        self.assertEqual(answer, "done")
        self.assertEqual(confirm.await_count, 2)
        confirm.assert_any_await("server one", "search", {"query": "first"})
        confirm.assert_any_await("server_one", "search", {"query": "second"})
        mcp.run_tool.assert_awaited_once_with("server one", "search", {"query": "first"})
        self.assertEqual([message.role for message in self.chat.messages],
                         ["user", "assistant", "tool", "tool", "assistant"])

    async def test_tool_requests_fail_closed_for_invalid_calls_and_without_confirmation(self):
        mcp = self.enable_tools()
        alias = self.chat._available_tools()[0][0].function.name
        cases = [
            ("unknown", "{}", AsyncMock(return_value=True)),
            (alias, "[]", AsyncMock(return_value=True)),
            (alias, '{"x": NaN}', AsyncMock(return_value=True)),
            (alias, "{}", None),
        ]
        for name, arguments, confirm in cases:
            with self.subTest(name=name, arguments=arguments, confirmation=confirm is not None):
                def handler(request):
                    return httpx.Response(200, json={"choices": [{"message": {
                        "role": "assistant", "content": None,
                        "tool_calls": [{"id": "id", "type": "function",
                                        "function": {"name": name, "arguments": arguments}}],
                    }}]})
                client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
                with patch("service.llm_api_service.httpx.AsyncClient", return_value=client):
                    with self.assertRaises(CompletionError):
                        await self.chat.completion("open_router", "test-model", "question", confirm)
                if confirm is not None:
                    confirm.assert_not_awaited()
                mcp.run_tool.assert_not_awaited()
                self.assertEqual(self.chat.messages, [])

    async def test_tool_call_limit_and_execution_errors_are_reported(self):
        mcp = self.enable_tools()
        confirm = AsyncMock(return_value=True)

        def handler(request):
            name = json.loads(request.content)["tools"][0]["function"]["name"]
            return httpx.Response(200, json={"choices": [{"message": {
                "role": "assistant", "content": None,
                "tool_calls": [{"id": str(i), "type": "function",
                                "function": {"name": name, "arguments": "{}"}}
                               for i in range(11)],
            }}]})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("service.llm_api_service.httpx.AsyncClient", return_value=client):
            with self.assertRaisesRegex(CompletionError, "limit"):
                await self.chat.completion("open_router", "test-model", "question", confirm)
        confirm.assert_not_awaited()
        mcp.run_tool.assert_not_awaited()

        mcp.run_tool.side_effect = ConnectionError("offline")
        def single_call(request):
            name = json.loads(request.content)["tools"][0]["function"]["name"]
            return httpx.Response(200, json={"choices": [{"message": {
                "role": "assistant", "content": None,
                "tool_calls": [{"id": "1", "type": "function",
                                "function": {"name": name, "arguments": "{}"}}],
            }}]})
        client = httpx.AsyncClient(transport=httpx.MockTransport(single_call))
        with patch("service.llm_api_service.httpx.AsyncClient", return_value=client):
            with self.assertLogs("utils.logger", level="ERROR"):
                with self.assertRaisesRegex(CompletionError, "may have already run"):
                    await self.chat.completion("open_router", "test-model", "question", confirm)
        self.assertEqual([message.role for message in self.chat.messages], ["user", "assistant", "tool"])
        self.assertIn("may have run", self.chat.messages[-1].content)

    async def test_abort_during_execution_records_uncertain_and_unstarted_calls(self):
        mcp = self.enable_tools()
        started = asyncio.Event()

        async def running_tool(*args):
            started.set()
            await asyncio.Event().wait()

        mcp.run_tool.side_effect = running_tool

        def handler(request):
            name = json.loads(request.content)["tools"][0]["function"]["name"]
            return httpx.Response(200, json={"choices": [{"message": {
                "role": "assistant", "content": None,
                "tool_calls": [
                    {"id": str(i), "type": "function",
                     "function": {"name": name, "arguments": "{}"}}
                    for i in range(2)
                ],
            }}]})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("service.llm_api_service.httpx.AsyncClient", return_value=client):
            task = asyncio.create_task(self.chat.completion(
                "open_router", "test-model", "question", AsyncMock(return_value=True)
            ))
            await asyncio.wait_for(started.wait(), 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual([message.role for message in self.chat.messages],
                         ["user", "assistant", "tool", "tool"])
        self.assertIn("may have run", self.chat.messages[-2].content)
        self.assertIn("not executed", self.chat.messages[-1].content)
        mcp.run_tool.assert_awaited_once()

    async def test_incomplete_provider_tool_request_is_not_run(self):
        mcp = self.enable_tools()
        confirm = AsyncMock(return_value=True)

        def handler(request):
            name = json.loads(request.content)["tools"][0]["function"]["name"]
            return httpx.Response(200, json={"choices": [{
                "finish_reason": "length",
                "message": {"role": "assistant", "content": None,
                            "tool_calls": [{"id": "1", "type": "function",
                                            "function": {"name": name, "arguments": "{}"}}]},
            }]})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("service.llm_api_service.httpx.AsyncClient", return_value=client):
            with self.assertRaisesRegex(CompletionError, "incomplete"):
                await self.chat.completion("open_router", "test-model", "question", confirm)
        confirm.assert_not_awaited()
        mcp.run_tool.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
