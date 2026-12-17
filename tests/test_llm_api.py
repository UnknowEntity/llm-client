import asyncio
import json
import unittest
from unittest.mock import patch

import httpx

from interface.app_config import APIConfig, SourceConfig
from interface.llm_api import AssistantMessage, CompletionError, LLMApi, UserMessage
from interface.user_config import AvailableSource, ModelConfig, SourceModelConfig, UserConfig


class LLMApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.api = LLMApi(
            user_config=UserConfig(
                model={
                    AvailableSource.OPEN_ROUTER: SourceModelConfig(
                        api_key="secret-key",
                        models=[ModelConfig(model_name="test-model")],
                    )
                }
            ),
            api_config=APIConfig(
                open_router=SourceConfig(
                    src_url="https://example.test", completions_api="/chat/completions"
                )
            ),
        )

    async def request(self, handler):
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("interface.llm_api.httpx.AsyncClient", return_value=client):
            return await self.api.completion("open_router", "test-model", "question")

    async def test_extracts_answer_and_appends_messages(self):
        self.api.messages.append(UserMessage(content="earlier"))

        def handler(request):
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "test-model")
            self.assertEqual([msg["content"] for msg in payload["messages"]], ["earlier", "question"])
            return httpx.Response(
                200,
                json={
                    "id": "request-id",
                    "choices": [{
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "# Answer\n\nHere it is.",
                            "reasoning": "private reasoning",
                        },
                    }],
                },
            )

        with self.assertLogs("utils.logger", level="INFO") as logs:
            answer = await self.request(handler)
        self.assertEqual(answer, "# Answer\n\nHere it is.")
        self.assertEqual(self.api.messages[-2:], [
            UserMessage(content="question"),
            AssistantMessage(content=answer),
        ])
        self.assertNotIn("private reasoning", "\n".join(logs.output))
        self.assertNotIn("secret-key", "\n".join(logs.output))
        self.assertNotIn(answer, "\n".join(logs.output))

    async def test_invalid_responses_and_http_failure_leave_history_unchanged(self):
        responses = [
            httpx.Response(200, content=b"not json"),
            httpx.Response(200, json={"choices": []}),
            httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": None}}]}),
            httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": " "}}]}),
            httpx.Response(429, text="sensitive provider details"),
        ]
        for response in responses:
            with self.subTest(status=response.status_code, body=response.content):
                with self.assertLogs("utils.logger", level="WARNING") as logs:
                    with self.assertRaises(CompletionError):
                        await self.request(lambda request: response)
                self.assertEqual(self.api.messages, [])
                self.assertNotIn("sensitive provider details", "\n".join(logs.output))

    async def test_network_failure_leaves_history_unchanged(self):
        def handler(request):
            raise httpx.ConnectError("network failure", request=request)

        with self.assertRaises(CompletionError):
            await self.request(handler)
        self.assertEqual(self.api.messages, [])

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
        self.assertEqual(self.api.messages, [])

    async def test_unknown_source_and_model_are_reported(self):
        for source, model in (("bad-source", "test-model"), ("open_router", "missing")):
            with self.subTest(source=source, model=model):
                with self.assertRaises(CompletionError):
                    await self.api.completion(source, model, "question")
                self.assertEqual(self.api.messages, [])


if __name__ == "__main__":
    unittest.main()
